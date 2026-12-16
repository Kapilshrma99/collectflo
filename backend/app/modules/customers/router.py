import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import EmailStr, Field, field_validator
from sqlalchemy import exists, func, or_, select

from app.core.api import Data, MoneyOrZero, MoneyOut, Page, Paging, Schema, apply_sort, like, paginate
from app.core.errors import Conflict
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import AIClassification, Customer, Followup, Invoice, Payment
from app.modules.activity import service as activity
from app.modules.ledger.queries import customer_totals

router = APIRouter(prefix="/customers", tags=["customers"])


class CustomerIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    contact_name: str | None = Field(None, max_length=120)
    gstin: str | None = Field(None, pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$")
    phone: str | None = Field(None, max_length=32)
    email: EmailStr | None = None
    billing_address: str | None = Field(None, max_length=1000)
    payment_terms_days: int = Field(30, ge=0, le=365)
    credit_limit: MoneyOrZero | None = None
    notes: str | None = Field(None, max_length=4000)

    @field_validator(
        "contact_name", "gstin", "phone", "email", "billing_address", "notes", "credit_limit", mode="before"
    )
    @classmethod
    def blank_is_none(cls, value):
        return None if value == "" else value


class CustomerOut(Schema):
    id: uuid.UUID
    name: str
    contact_name: str | None
    gstin: str | None
    phone: str | None
    email: str | None
    billing_address: str | None
    payment_terms_days: int
    credit_limit: MoneyOut | None
    notes: str | None
    archived: bool
    outstanding: MoneyOut
    overdue: MoneyOut
    disputed: MoneyOut


class DeleteOut(Schema):
    archived: bool
    deleted: bool


def _query(ctx: Ctx):
    totals = customer_totals(ctx)
    columns = {
        k: func.coalesce(totals.c[k], Decimal("0.00")).label(k) for k in ("outstanding", "overdue", "disputed")
    }
    query = (
        tenant_select(ctx, Customer)
        .add_columns(*columns.values())
        .outerjoin(totals, totals.c.customer_id == Customer.id)
    )
    return query, columns


def _out(row) -> dict:
    customer = row[0]
    data = {name: getattr(customer, name) for name in CustomerIn.model_fields}
    return {
        **data,
        "id": customer.id,
        "archived": customer.archived_at is not None,
        "outstanding": row.outstanding,
        "overdue": row.overdue,
        "disputed": row.disputed,
    }


def _one(ctx: Ctx, customer_id: uuid.UUID) -> dict:
    get_owned(ctx, Customer, customer_id)
    query, _ = _query(ctx)
    return {"data": _out(ctx.db.execute(query.where(Customer.id == customer_id)).one())}


def _ensure_name_free(ctx: Ctx, name: str, excluding: uuid.UUID | None = None) -> None:
    query = tenant_select(ctx, Customer).where(
        func.lower(Customer.name) == name.lower(), Customer.archived_at.is_(None)
    )
    if excluding:
        query = query.where(Customer.id != excluding)
    if ctx.db.scalars(query).first():
        raise Conflict("A customer with this name already exists.")


@router.get("", response_model=Page[CustomerOut])
def list_customers(
    archived: bool = False, paging: Paging = Depends(), ctx: Ctx = Depends(require("customers:read"))
):
    query, columns = _query(ctx)
    query = query.where(Customer.archived_at.is_not(None) if archived else Customer.archived_at.is_(None))
    if paging.search:
        term = like(paging.search)
        searched = (Customer.name, Customer.contact_name, Customer.phone, Customer.gstin)
        query = query.where(or_(*(c.ilike(term, escape="\\") for c in searched)))
    sortable = {
        "name": func.lower(Customer.name),
        "created_at": Customer.created_at,
        "outstanding": columns["outstanding"],
        "overdue": columns["overdue"],
    }
    query = apply_sort(query, paging.sort, sortable, "name").order_by(Customer.id)
    rows, meta = paginate(ctx.db, query, paging)
    return {"data": [_out(r) for r in rows], "meta": meta}


@router.post("", status_code=201, response_model=Data[CustomerOut])
def create(body: CustomerIn, ctx: Ctx = Depends(require("customers:write"))):
    _ensure_name_free(ctx, body.name)
    customer = Customer(organization_id=ctx.org_id, **body.model_dump())
    ctx.db.add(customer)
    ctx.db.flush()
    activity.record(ctx, "created", "customer", customer.id, f"Added customer {customer.name}")
    ctx.db.commit()
    return _one(ctx, customer.id)


@router.get("/{customer_id}", response_model=Data[CustomerOut])
def read(customer_id: uuid.UUID, ctx: Ctx = Depends(require("customers:read"))):
    return _one(ctx, customer_id)


@router.patch("/{customer_id}", response_model=Data[CustomerOut])
def update(customer_id: uuid.UUID, body: CustomerIn, ctx: Ctx = Depends(require("customers:write"))):
    customer = get_owned(ctx, Customer, customer_id, for_update=True)
    updates = body.model_dump(exclude_unset=True)
    if "name" in updates and customer.archived_at is None:
        _ensure_name_free(ctx, updates["name"], customer.id)
    changes = activity.diff(customer, updates)
    for key, value in updates.items():
        setattr(customer, key, value)
    if changes:
        activity.record(ctx, "updated", "customer", customer.id, f"Updated {customer.name}", changes)
    ctx.db.commit()
    return _one(ctx, customer.id)


@router.delete("/{customer_id}", response_model=Data[DeleteOut])
def delete(customer_id: uuid.UUID, ctx: Ctx = Depends(require("customers:write"))):
    """Delete a customer with no history; archive one whose history must be kept."""
    customer = get_owned(ctx, Customer, customer_id, for_update=True)
    has_history = any(
        ctx.db.scalar(
            select(exists().where(model.organization_id == ctx.org_id, model.customer_id == customer.id))
        )
        for model in (Invoice, Payment, Followup, AIClassification)
    )
    if not has_history:
        activity.record(ctx, "deleted", "customer", customer.id, f"Deleted {customer.name}")
        ctx.db.delete(customer)
        ctx.db.commit()
        return {"data": {"archived": False, "deleted": True}}
    totals = customer_totals(ctx)
    owed = ctx.db.scalar(select(totals.c.outstanding).where(totals.c.customer_id == customer.id))
    if owed:
        raise Conflict(f"{customer.name} still owes {owed}. Collect or adjust it before archiving.")
    customer.archived_at = datetime.now(UTC)
    activity.record(ctx, "archived", "customer", customer.id, f"Archived {customer.name}")
    ctx.db.commit()
    return {"data": {"archived": True, "deleted": False}}


@router.post("/{customer_id}/restore", response_model=Data[CustomerOut])
def restore(customer_id: uuid.UUID, ctx: Ctx = Depends(require("customers:write"))):
    customer = get_owned(ctx, Customer, customer_id, for_update=True)
    _ensure_name_free(ctx, customer.name, customer.id)
    customer.archived_at = None
    activity.record(ctx, "restored", "customer", customer.id, f"Restored {customer.name}")
    ctx.db.commit()
    return _one(ctx, customer.id)
