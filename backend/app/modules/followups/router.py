import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import and_, or_

from app.core.api import BusinessDate, Data, Money, Page, Paging, Schema, apply_sort, like, paginate
from app.core.errors import Conflict, NotFound, Unprocessable
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import CHANNELS, Customer, Followup, Invoice, User
from app.modules.activity import service as activity
from app.modules.promises import service as promises
from app.modules.workflow import ensure_assignable, notify_assignee

router = APIRouter(prefix="/followups", tags=["followups"])

Channel = Literal[CHANNELS]


class FollowupIn(Schema):
    customer_id: uuid.UUID
    invoice_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None
    due_on: BusinessDate
    channel: Channel
    notes: str | None = Field(None, max_length=4000)


class FollowupUpdate(Schema):
    assigned_to: uuid.UUID | None = None
    due_on: BusinessDate | None = None
    channel: Channel | None = None
    notes: str | None = Field(None, max_length=4000)
    customer_response: str | None = Field(None, max_length=4000)


class PromiseWith(Schema):
    invoice_id: uuid.UUID
    amount: Money
    promised_date: BusinessDate


class CompleteIn(Schema):
    notes: str | None = Field(None, max_length=4000)
    customer_response: str | None = Field(None, max_length=4000)
    next_followup_on: BusinessDate | None = None
    next_channel: Channel | None = None
    promise: PromiseWith | None = None


class FollowupOut(Schema):
    id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    customer_phone: str | None
    invoice_id: uuid.UUID | None
    invoice_number: str | None
    assigned_to: uuid.UUID
    assigned_name: str
    due_on: date
    channel: str
    notes: str | None
    customer_response: str | None
    status: str
    is_overdue: bool
    completed_at: datetime | None


def _query(ctx: Ctx):
    return (
        tenant_select(ctx, Followup)
        .add_columns(
            Customer.name.label("customer_name"),
            Customer.phone.label("customer_phone"),
            Invoice.invoice_number,
            User.full_name.label("assigned_name"),
        )
        .join(Customer, and_(Customer.id == Followup.customer_id, Customer.organization_id == ctx.org_id))
        .outerjoin(Invoice, and_(Invoice.id == Followup.invoice_id, Invoice.organization_id == ctx.org_id))
        .join(User, User.id == Followup.assigned_to)
    )


def _out(row, today: date) -> dict:
    followup = row[0]
    stored = (
        "id", "customer_id", "invoice_id", "assigned_to", "due_on", "channel", "notes", "customer_response",
        "status", "completed_at",
    )
    joined = ("customer_name", "customer_phone", "invoice_number", "assigned_name")
    return {
        **{name: getattr(followup, name) for name in stored},
        **{name: getattr(row, name) for name in joined},
        "is_overdue": followup.status == "open" and followup.due_on < today,
    }


def _one(ctx: Ctx, followup_id: uuid.UUID) -> dict:
    row = ctx.db.execute(
        _query(ctx).where(Followup.id == followup_id).execution_options(populate_existing=True)
    ).first()
    if not row:
        raise NotFound("Record not found.")
    return {"data": _out(row, ctx.today())}


def _check_invoice(ctx: Ctx, invoice_id: uuid.UUID, customer_id: uuid.UUID) -> None:
    invoice = ctx.db.scalars(tenant_select(ctx, Invoice).where(Invoice.id == invoice_id)).first()
    if not invoice or invoice.customer_id != customer_id:
        raise Unprocessable("That invoice does not belong to this customer.")


def _add(ctx: Ctx, **fields) -> Followup:
    followup = Followup(organization_id=ctx.org_id, created_by=ctx.user.id, **fields)
    ctx.db.add(followup)
    ctx.db.flush()
    activity.record(ctx, "scheduled", "followup", followup.id, f"Follow-up due {followup.due_on.isoformat()}")
    notify_assignee(
        ctx, followup.assigned_to, "followup_assigned",
        f"Follow-up due {followup.due_on:%d %b} assigned to you", "/followups",
        f"followup-assigned:{followup.id}:{followup.assigned_to}",
    )
    return followup


@router.get("", response_model=Page[FollowupOut])
def list_followups(
    status: Literal["open", "done", "cancelled"] | None = None,
    mine: bool = False,
    assigned_to: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    overdue: bool | None = None,
    paging: Paging = Depends(),
    ctx: Ctx = Depends(require("followups:read")),
):
    query = _query(ctx)
    if status:
        query = query.where(Followup.status == status)
    if mine:
        assigned_to = ctx.user.id
    if assigned_to:
        query = query.where(Followup.assigned_to == assigned_to)
    if customer_id:
        query = query.where(Followup.customer_id == customer_id)
    if overdue is not None:
        late = and_(Followup.status == "open", Followup.due_on < ctx.today())
        query = query.where(late if overdue else ~late)
    if paging.search:
        term = like(paging.search)
        query = query.where(
            or_(Customer.name.ilike(term, escape="\\"), Invoice.invoice_number.ilike(term, escape="\\"))
        )
    sortable = {"due_on": Followup.due_on, "completed_at": Followup.completed_at}
    query = apply_sort(query, paging.sort, sortable, "due_on").order_by(Followup.id)
    rows, meta = paginate(ctx.db, query, paging)
    today = ctx.today()
    return {"data": [_out(r, today) for r in rows], "meta": meta}


@router.post("", status_code=201, response_model=Data[FollowupOut])
def create(body: FollowupIn, ctx: Ctx = Depends(require("followups:write"))):
    get_owned(ctx, Customer, body.customer_id)
    if body.invoice_id:
        _check_invoice(ctx, body.invoice_id, body.customer_id)
    assignee = body.assigned_to or ctx.user.id
    ensure_assignable(ctx, assignee)
    followup = _add(ctx, **{**body.model_dump(), "assigned_to": assignee})
    ctx.db.commit()
    return _one(ctx, followup.id)


@router.get("/{followup_id}", response_model=Data[FollowupOut])
def read(followup_id: uuid.UUID, ctx: Ctx = Depends(require("followups:read"))):
    return _one(ctx, followup_id)


def _lock_open(ctx: Ctx, followup_id: uuid.UUID) -> Followup:
    followup = get_owned(ctx, Followup, followup_id, for_update=True)
    if followup.status != "open":
        raise Conflict(f"This follow-up is already {followup.status}.")
    return followup


@router.patch("/{followup_id}", response_model=Data[FollowupOut])
def update(followup_id: uuid.UUID, body: FollowupUpdate, ctx: Ctx = Depends(require("followups:write"))):
    followup = _lock_open(ctx, followup_id)
    updates = {
        k: v
        for k, v in body.model_dump(exclude_unset=True).items()
        if v is not None or k in ("notes", "customer_response")
    }
    changes = activity.diff(followup, updates)
    if "assigned_to" in changes:
        ensure_assignable(ctx, updates["assigned_to"])
        notify_assignee(
            ctx, updates["assigned_to"], "followup_assigned", "A follow-up was assigned to you",
            "/followups", f"followup-assigned:{followup.id}:{updates['assigned_to']}",
        )
    for key, value in updates.items():
        setattr(followup, key, value)
    if changes:
        activity.record(ctx, "updated", "followup", followup.id, "Updated follow-up", changes)
    ctx.db.commit()
    return _one(ctx, followup.id)


@router.post("/{followup_id}/complete", response_model=Data[FollowupOut])
def complete(followup_id: uuid.UUID, body: CompleteIn, ctx: Ctx = Depends(require("followups:write"))):
    """Log the outcome and, in one step, the customer's promise and the next follow-up."""
    followup = _lock_open(ctx, followup_id)
    followup.status, followup.completed_at = "done", datetime.now(UTC)
    if body.notes:
        followup.notes = body.notes
    if body.customer_response:
        followup.customer_response = body.customer_response
    activity.record(ctx, "completed", "followup", followup.id, "Follow-up completed")
    if body.promise:
        _check_invoice(ctx, body.promise.invoice_id, followup.customer_id)
        amount: Decimal = body.promise.amount
        promises.create(
            ctx, body.promise.invoice_id, amount, body.promise.promised_date, followup.assigned_to,
            body.customer_response,
        )
    if body.next_followup_on:
        if body.next_followup_on < ctx.today():
            raise Unprocessable("The next follow-up cannot be in the past.")
        _add(
            ctx, customer_id=followup.customer_id, invoice_id=followup.invoice_id,
            assigned_to=followup.assigned_to, due_on=body.next_followup_on,
            channel=body.next_channel or followup.channel,
        )
    ctx.db.commit()
    return _one(ctx, followup.id)


@router.post("/{followup_id}/cancel", response_model=Data[FollowupOut])
def cancel(followup_id: uuid.UUID, ctx: Ctx = Depends(require("followups:write"))):
    followup = _lock_open(ctx, followup_id)
    followup.status = "cancelled"
    activity.record(ctx, "cancelled", "followup", followup.id, "Follow-up cancelled")
    ctx.db.commit()
    return _one(ctx, followup.id)
