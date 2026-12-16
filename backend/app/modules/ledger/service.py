"""The only code that changes invoice balances."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import and_, func, or_, select

from app.core.errors import Conflict, Unprocessable
from app.core.tenancy import Ctx, get_owned, tenant_select
from app.models import Invoice, InvoiceAdjustment, Payment, PaymentAllocation, PaymentPromise


def balance_of(invoice: Invoice) -> Decimal:
    return invoice.total_amount - invoice.amount_paid - invoice.amount_adjusted


def lock_invoices(ctx: Ctx, ids: list[uuid.UUID]) -> dict[uuid.UUID, Invoice]:
    """Row-lock in id order so concurrent writers cannot deadlock or both see the old balance."""
    rows = ctx.db.scalars(
        tenant_select(ctx, Invoice)
        .where(Invoice.id.in_(ids))
        .order_by(Invoice.id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).all()
    return {row.id: row for row in rows}


def allocate(ctx: Ctx, payment: Payment, requested: list[tuple[uuid.UUID, Decimal]]) -> None:
    """Apply parts of `payment` to invoices. Caller holds a lock on the payment (or has just created it)."""
    if not requested:
        return
    ids = [invoice_id for invoice_id, _ in requested]
    if len(set(ids)) != len(ids):
        raise Unprocessable("Each invoice can appear only once in a payment.")
    invoices = lock_invoices(ctx, ids)
    existing = {
        a.invoice_id: a
        for a in ctx.db.scalars(
            tenant_select(ctx, PaymentAllocation).where(PaymentAllocation.payment_id == payment.id)
        )
    }
    already = sum((a.amount for a in existing.values()), Decimal("0"))
    if already + sum(amount for _, amount in requested) > payment.amount:
        raise Unprocessable("Allocations add up to more than the payment amount.", code="over_allocated")
    for invoice_id, amount in requested:
        invoice = invoices.get(invoice_id)
        if invoice is None or invoice.customer_id != payment.customer_id:
            raise Unprocessable("A selected invoice does not belong to this customer.", code="wrong_invoice")
        if invoice.lifecycle != "issued":
            raise Conflict(f"Invoice {invoice.invoice_number} is {invoice.lifecycle} and cannot take payments.")
        if amount > balance_of(invoice):
            raise Unprocessable(
                f"Amount for invoice {invoice.invoice_number} exceeds its balance of {balance_of(invoice)}.",
                code="exceeds_balance",
            )
        invoice.amount_paid += amount
        if invoice_id in existing:
            existing[invoice_id].amount += amount
        else:
            ctx.db.add(
                PaymentAllocation(
                    organization_id=ctx.org_id, payment_id=payment.id, invoice_id=invoice_id, amount=amount
                )
            )
    ctx.db.flush()


def reverse_payment(ctx: Ctx, payment_id: uuid.UUID, reason: str) -> Payment:
    payment = get_owned(ctx, Payment, payment_id, for_update=True)
    if payment.reversed_at:
        raise Conflict("This payment has already been reversed.")
    allocations = ctx.db.scalars(
        tenant_select(ctx, PaymentAllocation).where(PaymentAllocation.payment_id == payment.id)
    ).all()
    invoices = lock_invoices(ctx, [a.invoice_id for a in allocations])
    for allocation in allocations:
        invoices[allocation.invoice_id].amount_paid -= allocation.amount
    payment.reversed_at, payment.reversed_by, payment.reversal_reason = datetime.now(UTC), ctx.user.id, reason
    return payment


def add_adjustment(
    ctx: Ctx,
    invoice_id: uuid.UUID,
    kind: str,
    amount: Decimal,
    reference: str | None = None,
    note: str | None = None,
    dispute_id: uuid.UUID | None = None,
) -> InvoiceAdjustment:
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    if invoice.lifecycle != "issued":
        raise Conflict("Only issued invoices can be adjusted.")
    if amount > balance_of(invoice):
        raise Unprocessable(f"Adjustment exceeds the balance of {balance_of(invoice)}.", code="exceeds_balance")
    invoice.amount_adjusted += amount
    adjustment = InvoiceAdjustment(
        organization_id=ctx.org_id, invoice_id=invoice.id, kind=kind, amount=amount, reference=reference,
        note=note, dispute_id=dispute_id, created_by=ctx.user.id,
    )
    ctx.db.add(adjustment)
    ctx.db.flush()
    return adjustment


def reverse_adjustment(
    ctx: Ctx, invoice_id: uuid.UUID, adjustment_id: uuid.UUID, reason: str
) -> InvoiceAdjustment:
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    adjustment = get_owned(ctx, InvoiceAdjustment, adjustment_id, for_update=True)
    if adjustment.invoice_id != invoice.id or adjustment.reversed_at:
        raise Conflict("This adjustment cannot be reversed.")
    invoice.amount_adjusted -= adjustment.amount
    adjustment.reversed_at, adjustment.reversal_reason = datetime.now(UTC), reason
    return adjustment


def received_since(ctx: Ctx):
    """Correlated column: live money applied to a promise's invoice since the promise was made."""
    promised_on = func.date(func.timezone(ctx.org.timezone, PaymentPromise.created_at))
    return (
        select(func.coalesce(func.sum(PaymentAllocation.amount), Decimal("0.00")))
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .where(
            PaymentAllocation.organization_id == PaymentPromise.organization_id,
            PaymentAllocation.invoice_id == PaymentPromise.invoice_id,
            Payment.reversed_at.is_(None),
            Payment.method != "opening_balance",
            or_(
                Payment.received_on >= promised_on,
                # An advance already on file, applied to the invoice after the promise.
                and_(
                    PaymentAllocation.created_at > PaymentPromise.created_at,
                    Payment.created_at <= PaymentPromise.created_at,
                ),
            ),
        )
        .correlate(PaymentPromise)
        .scalar_subquery()
    )
