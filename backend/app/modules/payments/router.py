import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Header
from pydantic import Field
from sqlalchemy import and_, func, or_, select

from app.core.api import BusinessDate, Data, Money, MoneyOut, Page, Paging, Schema, apply_sort, like, paginate
from app.core.errors import Conflict, NotFound, Unprocessable
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import Customer, Invoice, Payment, PaymentAllocation
from app.modules.activity import service as activity
from app.modules.ledger import service as ledger

router = APIRouter(prefix="/payments", tags=["payments"])

Method = Literal["bank_transfer", "upi", "cheque", "cash", "other"]


class AllocationIn(Schema):
    invoice_id: uuid.UUID
    amount: Money


class PaymentIn(Schema):
    customer_id: uuid.UUID
    amount: Money
    received_on: BusinessDate
    method: Method
    reference: str | None = Field(None, max_length=64)
    notes: str | None = Field(None, max_length=2000)
    allocations: list[AllocationIn] = Field(default_factory=list, max_length=200)
    confirm_duplicate: bool = False


class AllocateIn(Schema):
    allocations: list[AllocationIn] = Field(min_length=1, max_length=200)


class ReverseIn(Schema):
    reason: str = Field(min_length=1, max_length=300)


class AllocationOut(Schema):
    invoice_id: uuid.UUID
    invoice_number: str
    amount: MoneyOut


class PaymentOut(Schema):
    id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    amount: MoneyOut
    received_on: date
    method: str
    reference: str | None
    notes: str | None
    allocated_amount: MoneyOut
    unallocated_amount: MoneyOut
    allocations: list[AllocationOut]
    created_at: datetime
    reversed_at: datetime | None
    reversal_reason: str | None


def _serialise(ctx: Ctx, rows) -> list[dict]:
    """rows: (Payment, customer_name). Loads all allocations in one query."""
    ids = [r[0].id for r in rows]
    by_payment: dict[uuid.UUID, list] = {}
    for allocation in ctx.db.execute(
        select(
            PaymentAllocation.payment_id, PaymentAllocation.invoice_id, Invoice.invoice_number,
            PaymentAllocation.amount,
        )
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(PaymentAllocation.organization_id == ctx.org_id, PaymentAllocation.payment_id.in_(ids))
        .order_by(Invoice.due_date)
    ):
        by_payment.setdefault(allocation.payment_id, []).append(allocation)
    stored = (
        "id", "customer_id", "amount", "received_on", "method", "reference", "notes", "created_at",
        "reversed_at", "reversal_reason",
    )
    result = []
    for payment, customer_name in rows:
        allocations = by_payment.get(payment.id, [])
        allocated = sum((a.amount for a in allocations), Decimal("0.00"))
        live = payment.reversed_at is None
        result.append(
            {
                **{name: getattr(payment, name) for name in stored},
                "customer_name": customer_name,
                "allocations": allocations,
                "allocated_amount": allocated,
                "unallocated_amount": payment.amount - allocated if live else Decimal("0.00"),
            }
        )
    return result


def _query(ctx: Ctx):
    return (
        tenant_select(ctx, Payment)
        .add_columns(Customer.name)
        .join(Customer, and_(Customer.id == Payment.customer_id, Customer.organization_id == ctx.org_id))
    )


def _one(ctx: Ctx, payment_id: uuid.UUID) -> dict:
    row = ctx.db.execute(_query(ctx).where(Payment.id == payment_id)).first()
    if not row:
        raise NotFound("Record not found.")
    return {"data": _serialise(ctx, [row])[0]}


@router.get("", response_model=Page[PaymentOut])
def list_payments(
    customer_id: uuid.UUID | None = None,
    method: str | None = None,
    received_from: BusinessDate | None = None,
    received_to: BusinessDate | None = None,
    paging: Paging = Depends(),
    ctx: Ctx = Depends(require("payments:read")),
):
    query = _query(ctx)
    if customer_id:
        query = query.where(Payment.customer_id == customer_id)
    if method:
        query = query.where(Payment.method == method)
    if received_from:
        query = query.where(Payment.received_on >= received_from)
    if received_to:
        query = query.where(Payment.received_on <= received_to)
    if paging.search:
        term = like(paging.search)
        query = query.where(
            or_(Payment.reference.ilike(term, escape="\\"), Customer.name.ilike(term, escape="\\"))
        )
    sortable = {"received_on": Payment.received_on, "amount": Payment.amount}
    query = apply_sort(query, paging.sort, sortable, "-received_on").order_by(
        Payment.created_at.desc(), Payment.id
    )
    rows, meta = paginate(ctx.db, query, paging)
    return {"data": _serialise(ctx, rows), "meta": meta}


def _refuse_duplicates(ctx: Ctx, body: PaymentIn, reference: str | None) -> None:
    live = tenant_select(ctx, Payment).where(Payment.reversed_at.is_(None))
    if reference:
        clash = live.where(
            Payment.method == body.method, func.lower(Payment.reference) == reference.lower()
        )
        if ctx.db.scalars(clash).first():
            raise Conflict(
                f"A payment with reference {reference} is already recorded.", code="duplicate_reference"
            )
    elif not body.confirm_duplicate:
        clash = live.where(
            Payment.customer_id == body.customer_id,
            Payment.amount == body.amount,
            Payment.received_on == body.received_on,
        )
        if ctx.db.scalars(clash).first():
            raise Conflict(
                "A payment of the same amount from this customer on this date already exists.",
                code="possible_duplicate",
            )


@router.post("", status_code=201, response_model=Data[PaymentOut])
def record_payment(
    body: PaymentIn,
    idempotency_key: str | None = Header(None, max_length=80),
    ctx: Ctx = Depends(require("payments:write")),
):
    idempotency_key = idempotency_key or None
    if body.received_on > ctx.today():
        raise Unprocessable("The received date cannot be in the future.")
    # Serialises payments per customer, so the duplicate checks below cannot race.
    customer = get_owned(ctx, Customer, body.customer_id, for_update=True)

    if idempotency_key:
        previous = ctx.db.scalars(
            tenant_select(ctx, Payment).where(Payment.idempotency_key == idempotency_key)
        ).first()
        if previous:
            if (previous.customer_id, previous.amount) != (customer.id, body.amount):
                raise Conflict("This request key was already used for a different payment.")
            return _one(ctx, previous.id)

    reference = body.reference or None
    _refuse_duplicates(ctx, body, reference)
    payment = Payment(
        organization_id=ctx.org_id, customer_id=customer.id, amount=body.amount,
        received_on=body.received_on, method=body.method, reference=reference, notes=body.notes or None,
        idempotency_key=idempotency_key, created_by=ctx.user.id,
    )
    ctx.db.add(payment)
    ctx.db.flush()
    ledger.allocate(ctx, payment, [(a.invoice_id, a.amount) for a in body.allocations])
    activity.record(ctx, "recorded", "payment", payment.id, f"Recorded {body.amount:.2f} from {customer.name}")
    ctx.db.commit()
    return _one(ctx, payment.id)


@router.get("/{payment_id}", response_model=Data[PaymentOut])
def read(payment_id: uuid.UUID, ctx: Ctx = Depends(require("payments:read"))):
    return _one(ctx, payment_id)


@router.post("/{payment_id}/allocations", response_model=Data[PaymentOut])
def allocate(payment_id: uuid.UUID, body: AllocateIn, ctx: Ctx = Depends(require("payments:write"))):
    payment = get_owned(ctx, Payment, payment_id, for_update=True)
    if payment.reversed_at:
        raise Conflict("A reversed payment cannot be allocated.")
    ledger.allocate(ctx, payment, [(a.invoice_id, a.amount) for a in body.allocations])
    total = sum(a.amount for a in body.allocations)
    activity.record(ctx, "allocated", "payment", payment.id, f"Allocated {total:.2f}")
    ctx.db.commit()
    return _one(ctx, payment.id)


@router.post("/{payment_id}/reverse", response_model=Data[PaymentOut])
def reverse(payment_id: uuid.UUID, body: ReverseIn, ctx: Ctx = Depends(require("payments:reverse"))):
    payment = ledger.reverse_payment(ctx, payment_id, body.reason)
    activity.record(ctx, "reversed", "payment", payment.id, f"Reversed {payment.amount}: {body.reason}")
    ctx.db.commit()
    return _one(ctx, payment.id)
