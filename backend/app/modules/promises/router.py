import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import and_, or_

from app.core.api import (
    BusinessDate,
    Data,
    Money,
    MoneyOut,
    Page,
    Paging,
    Schema,
    apply_sort,
    like,
    paginate,
)
from app.core.errors import Conflict, NotFound
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import PROMISE_STATUSES, Customer, Invoice, PaymentPromise, User
from app.modules.activity import service as activity
from app.modules.ledger import service as ledger
from app.modules.promises import service

router = APIRouter(prefix="/promises", tags=["promises"])

Status = Literal[PROMISE_STATUSES]

# Who may move where. A missed promise can still be settled late.
TRANSITIONS = {
    "pending": {"fulfilled", "partially_fulfilled", "missed", "cancelled"},
    "missed": {"fulfilled", "partially_fulfilled", "cancelled"},
    "partially_fulfilled": {"fulfilled"},
}


class PromiseIn(Schema):
    invoice_id: uuid.UUID
    amount: Money
    promised_date: BusinessDate
    employee_id: uuid.UUID | None = None
    note: str | None = Field(None, max_length=2000)


class StatusIn(Schema):
    status: Literal["fulfilled", "partially_fulfilled", "missed", "cancelled"]
    note: str | None = Field(None, max_length=2000)


class PromiseOut(Schema):
    id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    invoice_id: uuid.UUID
    invoice_number: str
    amount: MoneyOut
    promised_date: date
    employee_id: uuid.UUID
    employee_name: str
    status: str
    note: str | None
    received_since_promise: MoneyOut
    is_past_due: bool
    needs_review: bool
    created_at: datetime


def query_promises(ctx: Ctx):
    return (
        tenant_select(ctx, PaymentPromise)
        .add_columns(
            Customer.name.label("customer_name"),
            Invoice.invoice_number,
            User.full_name.label("employee_name"),
            ledger.received_since(ctx).label("received"),
        )
        .join(Customer, and_(Customer.id == PaymentPromise.customer_id,
                             Customer.organization_id == ctx.org_id))
        .join(Invoice, and_(Invoice.id == PaymentPromise.invoice_id, Invoice.organization_id == ctx.org_id))
        .join(User, User.id == PaymentPromise.employee_id)
    )


def serialise(row, today: date) -> dict:
    promise = row[0]
    stored = (
        "id", "customer_id", "invoice_id", "amount", "promised_date", "employee_id", "status", "note",
        "created_at",
    )
    past_due = promise.status == "pending" and promise.promised_date < today
    return {
        **{name: getattr(promise, name) for name in stored},
        "customer_name": row.customer_name,
        "invoice_number": row.invoice_number,
        "employee_name": row.employee_name,
        "received_since_promise": row.received,
        "is_past_due": past_due,
        # Money arrived but nobody has said whether it settles the promise.
        "needs_review": promise.status in ("pending", "missed") and row.received > 0,
    }


def _one(ctx: Ctx, promise_id: uuid.UUID) -> dict:
    row = ctx.db.execute(
        query_promises(ctx).where(PaymentPromise.id == promise_id).execution_options(populate_existing=True)
    ).first()
    if not row:
        raise NotFound("Record not found.")
    return {"data": serialise(row, ctx.today())}


@router.get("", response_model=Page[PromiseOut])
def list_promises(
    status: Status | None = None,
    customer_id: uuid.UUID | None = None,
    invoice_id: uuid.UUID | None = None,
    employee_id: uuid.UUID | None = None,
    needs_review: bool | None = None,
    paging: Paging = Depends(),
    ctx: Ctx = Depends(require("followups:read")),
):
    query = query_promises(ctx)
    for column, value in (
        (PaymentPromise.status, status), (PaymentPromise.customer_id, customer_id),
        (PaymentPromise.invoice_id, invoice_id), (PaymentPromise.employee_id, employee_id),
    ):
        if value:
            query = query.where(column == value)
    if needs_review is not None:
        flagged = and_(PaymentPromise.status.in_(("pending", "missed")), ledger.received_since(ctx) > 0)
        query = query.where(flagged if needs_review else ~flagged)
    if paging.search:
        term = like(paging.search)
        query = query.where(
            or_(Invoice.invoice_number.ilike(term, escape="\\"), Customer.name.ilike(term, escape="\\"))
        )
    sortable = {"promised_date": PaymentPromise.promised_date, "amount": PaymentPromise.amount}
    query = apply_sort(query, paging.sort, sortable, "promised_date").order_by(PaymentPromise.id)
    rows, meta = paginate(ctx.db, query, paging)
    today = ctx.today()
    return {"data": [serialise(r, today) for r in rows], "meta": meta}


@router.post("", status_code=201, response_model=Data[PromiseOut])
def create(body: PromiseIn, ctx: Ctx = Depends(require("followups:write"))):
    promise = service.create(ctx, **body.model_dump())
    ctx.db.commit()
    return _one(ctx, promise.id)


@router.post("/{promise_id}/status", response_model=Data[PromiseOut])
def change_status(promise_id: uuid.UUID, body: StatusIn, ctx: Ctx = Depends(require("followups:write"))):
    promise = get_owned(ctx, PaymentPromise, promise_id, for_update=True)
    previous = promise.status
    if body.status not in TRANSITIONS.get(previous, set()):
        raise Conflict(f"A {previous.replace('_', ' ')} promise cannot become {body.status.replace('_', ' ')}.")
    if body.status in ("fulfilled", "partially_fulfilled"):
        row = ctx.db.execute(query_promises(ctx).where(PaymentPromise.id == promise.id)).one()
        if row.received <= 0:
            raise Conflict("Record the payment first: no money has been received since this promise.")
    if body.status == "missed" and promise.promised_date >= ctx.today():
        raise Conflict("The promised date has not passed yet.")
    promise.status = body.status
    promise.decided_at, promise.decided_by = datetime.now(UTC), ctx.user.id
    if body.note:
        promise.note = body.note
    activity.record(
        ctx, "status_changed", "promise", promise.id, f"Status {previous} to {body.status}",
        {"status": [previous, body.status]},
    )
    ctx.db.commit()
    return _one(ctx, promise.id)
