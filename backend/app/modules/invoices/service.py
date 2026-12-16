import uuid
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import exists, func, select

from app.core.api import CENT
from app.core.errors import Conflict, NotFound, Unprocessable
from app.core.tenancy import Ctx, get_owned, tenant_select
from app.models import (
    ACTIVE_DISPUTE_STATUSES,
    Customer,
    Dispute,
    Invoice,
    InvoiceAdjustment,
    InvoiceItem,
    Payment,
    PaymentAllocation,
    PaymentPromise,
)
from app.modules.activity import service as activity
from app.modules.invoices import schemas
from app.modules.ledger.queries import invoice_query, invoice_view

MAX_AMOUNT = Decimal("999999999999.99")


def financial_year(day: date) -> int:
    """Starting year of the Indian financial year (April to March)."""
    return day.year if day.month >= 4 else day.year - 1


def ensure_number_free(ctx: Ctx, number: str, on: date, excluding: uuid.UUID | None = None) -> None:
    query = tenant_select(ctx, Invoice).where(
        Invoice.financial_year == financial_year(on), func.lower(Invoice.invoice_number) == number.lower()
    )
    if excluding:
        query = query.where(Invoice.id != excluding)
    if ctx.db.scalars(query).first():
        raise Conflict(f"Invoice {number} already exists for this financial year.", code="duplicate_invoice")


def create(ctx: Ctx, body: schemas.InvoiceIn) -> Invoice:
    customer = get_owned(ctx, Customer, body.customer_id)
    if customer.archived_at:
        raise Conflict("Restore this customer before invoicing them.")
    lines = [(item, (item.quantity * item.unit_price).quantize(CENT, ROUND_HALF_UP)) for item in body.items]
    total = body.total_amount
    if lines:
        items_total = sum(line for _, line in lines)
        if total is not None and total != items_total:
            raise Unprocessable(f"Total {total} does not match the line items ({items_total}).")
        total = items_total
    if total is None or not 0 < total <= MAX_AMOUNT:
        raise Unprocessable("Enter a total amount or at least one line item.")
    due = body.due_date or body.invoice_date + timedelta(days=customer.payment_terms_days)
    if due < body.invoice_date:
        raise Unprocessable("Due date cannot be before the invoice date.")
    ensure_number_free(ctx, body.invoice_number, body.invoice_date)

    invoice = Invoice(
        organization_id=ctx.org_id, customer_id=customer.id, invoice_number=body.invoice_number,
        financial_year=financial_year(body.invoice_date), invoice_date=body.invoice_date, due_date=due,
        total_amount=total, lifecycle="draft" if body.draft else "issued", notes=body.notes or None,
        created_by=ctx.user.id,
    )
    ctx.db.add(invoice)
    ctx.db.flush()
    for position, (item, line_total) in enumerate(lines):
        ctx.db.add(
            InvoiceItem(
                organization_id=ctx.org_id, invoice_id=invoice.id, position=position,
                line_total=line_total, **item.model_dump(),
            )
        )
    activity.record(
        ctx, "created", "invoice", invoice.id, f"Created invoice {invoice.invoice_number} for {total:.2f}"
    )
    return invoice


def _has_movements(ctx: Ctx, invoice: Invoice) -> bool:
    disputed = ctx.db.scalar(
        select(exists().where(Dispute.organization_id == ctx.org_id, Dispute.invoice_id == invoice.id))
    )
    return bool(disputed or invoice.amount_paid or invoice.amount_adjusted)


def update(ctx: Ctx, invoice_id: uuid.UUID, body: schemas.InvoiceUpdate) -> Invoice:
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    if invoice.lifecycle == "cancelled":
        raise Conflict("Cancelled invoices cannot be changed.")
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k == "notes"}
    changes = activity.diff(invoice, updates)
    if {"total_amount", "invoice_number", "invoice_date"} & set(changes):
        if _has_movements(ctx, invoice):
            raise Conflict(
                "This invoice has payments, adjustments or disputes, so it can no longer be rewritten."
            )
        if "total_amount" in changes and ctx.db.scalar(
            select(exists().where(InvoiceItem.invoice_id == invoice.id))
        ):
            raise Conflict("The total comes from the line items.")
    number = updates.get("invoice_number", invoice.invoice_number)
    invoiced = updates.get("invoice_date", invoice.invoice_date)
    if updates.get("due_date", invoice.due_date) < invoiced:
        raise Unprocessable("Due date cannot be before the invoice date.")
    if {"invoice_number", "invoice_date"} & set(changes):
        ensure_number_free(ctx, number, invoiced, invoice.id)
        invoice.financial_year = financial_year(invoiced)
    for key, value in updates.items():
        setattr(invoice, key, value)
    if changes:
        activity.record(ctx, "updated", "invoice", invoice.id, f"Updated invoice {number}", changes)
    return invoice


def issue(ctx: Ctx, invoice_id: uuid.UUID) -> None:
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    if invoice.lifecycle != "draft":
        raise Conflict("Only drafts can be issued.")
    invoice.lifecycle = "issued"
    activity.record(ctx, "issued", "invoice", invoice.id, f"Issued invoice {invoice.invoice_number}")


def cancel(ctx: Ctx, invoice_id: uuid.UUID) -> None:
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    if invoice.lifecycle == "cancelled":
        raise Conflict("Already cancelled.")
    active_dispute = ctx.db.scalar(
        select(
            exists().where(
                Dispute.organization_id == ctx.org_id,
                Dispute.invoice_id == invoice.id,
                Dispute.status.in_(ACTIVE_DISPUTE_STATUSES),
            )
        )
    )
    if invoice.amount_paid or invoice.amount_adjusted or active_dispute:
        raise Conflict("Reverse payments and adjustments and close disputes before cancelling.")
    invoice.lifecycle = "cancelled"
    for promise in ctx.db.scalars(
        tenant_select(ctx, PaymentPromise).where(
            PaymentPromise.invoice_id == invoice.id, PaymentPromise.status == "pending"
        )
    ):
        promise.status = "cancelled"
        activity.record(ctx, "status_changed", "promise", promise.id, "Cancelled with its invoice")
    activity.record(ctx, "cancelled", "invoice", invoice.id, f"Cancelled invoice {invoice.invoice_number}")


def serialise(row) -> dict:
    invoice = row[0]
    stored = (
        "id", "customer_id", "invoice_number", "invoice_date", "due_date", "total_amount",
        "amount_paid", "amount_adjusted", "lifecycle", "notes",
    )
    derived = (
        "customer_name", "balance", "disputed_amount", "collectible_amount", "status", "is_overdue",
        "days_overdue", "ageing_bucket",
    )
    data = {name: getattr(invoice, name) for name in stored}
    data.update({name: getattr(row, name) for name in derived})
    data["has_open_dispute"] = row.disputed_amount > 0
    return data


def detail(ctx: Ctx, invoice_id: uuid.UUID) -> dict:
    view = invoice_view(ctx)
    row = ctx.db.execute(
        invoice_query(ctx, view).where(Invoice.id == invoice_id).execution_options(populate_existing=True)
    ).first()
    if not row:
        raise NotFound("Record not found.")
    items = ctx.db.scalars(
        tenant_select(ctx, InvoiceItem)
        .where(InvoiceItem.invoice_id == invoice_id)
        .order_by(InvoiceItem.position)
    ).all()
    payments = ctx.db.execute(
        select(
            Payment.id.label("payment_id"), PaymentAllocation.amount, Payment.received_on, Payment.method,
            Payment.reference, Payment.reversed_at,
        )
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .where(PaymentAllocation.organization_id == ctx.org_id, PaymentAllocation.invoice_id == invoice_id)
        .order_by(Payment.received_on, Payment.created_at)
    ).all()
    adjustments = ctx.db.scalars(
        tenant_select(ctx, InvoiceAdjustment)
        .where(InvoiceAdjustment.invoice_id == invoice_id)
        .order_by(InvoiceAdjustment.created_at)
    ).all()
    return {**serialise(row), "items": items, "payments": payments, "adjustments": adjustments}
