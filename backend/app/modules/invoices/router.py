import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import or_

from app.core.api import BusinessDate, Data, Page, Paging, apply_sort, like, paginate
from app.core.tenancy import Ctx, require
from app.models import Customer, Invoice
from app.modules.activity import service as activity
from app.modules.invoices import schemas, service
from app.modules.ledger import service as ledger
from app.modules.ledger.queries import invoice_query, invoice_view

router = APIRouter(prefix="/invoices", tags=["invoices"])

Status = Literal["draft", "unpaid", "partially_paid", "paid", "overdue", "disputed", "cancelled"]


def filtered(
    ctx: Ctx,
    view,
    status: str | None = None,
    customer_id: uuid.UUID | None = None,
    overdue: bool | None = None,
    open_only: bool = False,
    disputed: bool = False,
    search: str | None = None,
    due_from=None,
    due_to=None,
):
    query = invoice_query(ctx, view)
    if status:
        query = query.where(view.status == status)
    if customer_id:
        query = query.where(Invoice.customer_id == customer_id)
    if overdue is not None:
        query = query.where(view.is_overdue if overdue else ~view.is_overdue)
    if open_only:
        query = query.where(view.outstanding > 0)
    if disputed:
        query = query.where(view.disputed > 0)
    if due_from:
        query = query.where(Invoice.due_date >= due_from)
    if due_to:
        query = query.where(Invoice.due_date <= due_to)
    if search:
        term = like(search)
        query = query.where(
            or_(Invoice.invoice_number.ilike(term, escape="\\"), Customer.name.ilike(term, escape="\\"))
        )
    return query


@router.get("", response_model=Page[schemas.InvoiceOut])
def list_invoices(
    status: Status | None = None,
    customer_id: uuid.UUID | None = None,
    overdue: bool | None = None,
    open_only: bool = False,
    due_from: BusinessDate | None = None,
    due_to: BusinessDate | None = None,
    paging: Paging = Depends(),
    ctx: Ctx = Depends(require("invoices:read")),
):
    view = invoice_view(ctx)
    query = filtered(
        ctx, view, status=status, customer_id=customer_id, overdue=overdue, open_only=open_only,
        search=paging.search, due_from=due_from, due_to=due_to,
    )
    sortable = {
        "due_date": Invoice.due_date,
        "invoice_date": Invoice.invoice_date,
        "invoice_number": Invoice.invoice_number,
        "total_amount": Invoice.total_amount,
        "balance": view.outstanding,
        "customer": Customer.name,
    }
    query = apply_sort(query, paging.sort, sortable, "due_date").order_by(Invoice.id)
    rows, meta = paginate(ctx.db, query, paging)
    return {"data": [service.serialise(r) for r in rows], "meta": meta}


@router.post("", status_code=201, response_model=Data[schemas.InvoiceDetailOut])
def create(body: schemas.InvoiceIn, ctx: Ctx = Depends(require("invoices:write"))):
    invoice = service.create(ctx, body)
    ctx.db.commit()
    return {"data": service.detail(ctx, invoice.id)}


@router.get("/{invoice_id}", response_model=Data[schemas.InvoiceDetailOut])
def read(invoice_id: uuid.UUID, ctx: Ctx = Depends(require("invoices:read"))):
    return {"data": service.detail(ctx, invoice_id)}


@router.patch("/{invoice_id}", response_model=Data[schemas.InvoiceDetailOut])
def update(invoice_id: uuid.UUID, body: schemas.InvoiceUpdate, ctx: Ctx = Depends(require("invoices:write"))):
    service.update(ctx, invoice_id, body)
    ctx.db.commit()
    return {"data": service.detail(ctx, invoice_id)}


@router.post("/{invoice_id}/issue", response_model=Data[schemas.InvoiceDetailOut])
def issue(invoice_id: uuid.UUID, ctx: Ctx = Depends(require("invoices:write"))):
    service.issue(ctx, invoice_id)
    ctx.db.commit()
    return {"data": service.detail(ctx, invoice_id)}


@router.post("/{invoice_id}/cancel", response_model=Data[schemas.InvoiceDetailOut])
def cancel(invoice_id: uuid.UUID, ctx: Ctx = Depends(require("invoices:write"))):
    service.cancel(ctx, invoice_id)
    ctx.db.commit()
    return {"data": service.detail(ctx, invoice_id)}


@router.post("/{invoice_id}/adjustments", status_code=201, response_model=Data[schemas.InvoiceDetailOut])
def add_adjustment(
    invoice_id: uuid.UUID, body: schemas.AdjustmentIn, ctx: Ctx = Depends(require("adjustments:write"))
):
    ledger.add_adjustment(ctx, invoice_id, **body.model_dump())
    activity.record(ctx, "adjusted", "invoice", invoice_id, f"Recorded {body.kind} of {body.amount:.2f}")
    ctx.db.commit()
    return {"data": service.detail(ctx, invoice_id)}


@router.post("/{invoice_id}/adjustments/{adjustment_id}/reverse",
             response_model=Data[schemas.InvoiceDetailOut])
def reverse_adjustment(
    invoice_id: uuid.UUID,
    adjustment_id: uuid.UUID,
    body: schemas.ReasonIn,
    ctx: Ctx = Depends(require("adjustments:write")),
):
    adjustment = ledger.reverse_adjustment(ctx, invoice_id, adjustment_id, body.reason)
    activity.record(
        ctx, "adjustment_reversed", "invoice", invoice_id,
        f"Reversed {adjustment.kind} of {adjustment.amount}: {body.reason}",
    )
    ctx.db.commit()
    return {"data": service.detail(ctx, invoice_id)}
