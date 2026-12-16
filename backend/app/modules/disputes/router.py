import re
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import aliased

from app.core import storage
from app.core.api import Data, Money, MoneyOut, Page, Paging, Schema, apply_sort, like, paginate
from app.core.config import get_settings
from app.core.errors import Conflict, NotFound, Unprocessable
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import (
    ACTIVE_DISPUTE_STATUSES,
    DISPUTE_CATEGORIES,
    DISPUTE_STATUSES,
    Customer,
    Dispute,
    DisputeAttachment,
    DisputeComment,
    Invoice,
    InvoiceAdjustment,
    User,
)
from app.modules.activity import service as activity
from app.modules.disputes import service
from app.modules.ledger import service as ledger
from app.modules.workflow import ensure_assignable, notify_assignee

router = APIRouter(prefix="/disputes", tags=["disputes"])

Category = Literal[DISPUTE_CATEGORIES]
Status = Literal[DISPUTE_STATUSES]
CLOSED = ("resolved", "rejected")


class DisputeIn(Schema):
    invoice_id: uuid.UUID
    category: Category
    disputed_amount: Money
    explanation: str = Field(min_length=1, max_length=4000)
    assigned_to: uuid.UUID | None = None


class DisputeUpdate(Schema):
    category: Category | None = None
    disputed_amount: Money | None = None
    explanation: str | None = Field(None, min_length=1, max_length=4000)
    assigned_to: uuid.UUID | None = None


class StatusIn(Schema):
    status: Status
    resolution_notes: str | None = Field(None, max_length=4000)
    credit_note_amount: Money | None = None
    credit_note_reference: str | None = Field(None, max_length=64)


class CommentIn(Schema):
    body: str = Field(min_length=1, max_length=4000)


class CommentOut(Schema):
    id: uuid.UUID
    author_name: str
    body: str
    created_at: datetime


class AttachmentOut(Schema):
    id: uuid.UUID
    filename: str
    content_type: str
    size: int
    created_at: datetime


class DisputeOut(Schema):
    id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    invoice_id: uuid.UUID
    invoice_number: str
    invoice_balance: MoneyOut
    category: str
    disputed_amount: MoneyOut
    explanation: str
    status: str
    assigned_to: uuid.UUID | None
    assigned_name: str | None
    resolution_notes: str | None
    resolved_at: datetime | None
    created_at: datetime


class DisputeDetailOut(DisputeOut):
    comments: list[CommentOut]
    attachments: list[AttachmentOut]


def _query(ctx: Ctx):
    assignee = aliased(User)
    return (
        tenant_select(ctx, Dispute)
        .add_columns(
            Customer.name.label("customer_name"),
            Invoice.invoice_number,
            (Invoice.total_amount - Invoice.amount_paid - Invoice.amount_adjusted).label("invoice_balance"),
            assignee.full_name.label("assigned_name"),
        )
        .join(Customer, and_(Customer.id == Dispute.customer_id, Customer.organization_id == ctx.org_id))
        .join(Invoice, and_(Invoice.id == Dispute.invoice_id, Invoice.organization_id == ctx.org_id))
        .outerjoin(assignee, assignee.id == Dispute.assigned_to)
    )


def _out(row) -> dict:
    dispute = row[0]
    stored = (
        "id", "customer_id", "invoice_id", "category", "disputed_amount", "explanation", "status",
        "assigned_to", "resolution_notes", "resolved_at", "created_at",
    )
    joined = ("customer_name", "invoice_number", "invoice_balance", "assigned_name")
    return {
        **{name: getattr(dispute, name) for name in stored},
        **{name: getattr(row, name) for name in joined},
    }


def _detail(ctx: Ctx, dispute_id: uuid.UUID) -> dict:
    row = ctx.db.execute(
        _query(ctx).where(Dispute.id == dispute_id).execution_options(populate_existing=True)
    ).first()
    if not row:
        raise NotFound("Record not found.")
    comments = ctx.db.execute(
        select(DisputeComment.id, User.full_name.label("author_name"), DisputeComment.body,
               DisputeComment.created_at)
        .join(User, User.id == DisputeComment.author_id)
        .where(DisputeComment.organization_id == ctx.org_id, DisputeComment.dispute_id == dispute_id)
        .order_by(DisputeComment.created_at)
    ).all()
    attachments = ctx.db.scalars(
        tenant_select(ctx, DisputeAttachment)
        .where(DisputeAttachment.dispute_id == dispute_id)
        .order_by(DisputeAttachment.created_at)
    ).all()
    return {"data": {**_out(row), "comments": comments, "attachments": attachments}}


@router.get("", response_model=Page[DisputeOut])
def list_disputes(
    status: Status | None = None,
    active: bool | None = None,
    category: Category | None = None,
    assigned_to: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    invoice_id: uuid.UUID | None = None,
    paging: Paging = Depends(),
    ctx: Ctx = Depends(require("disputes:read")),
):
    query = _query(ctx)
    for column, value in (
        (Dispute.status, status), (Dispute.category, category), (Dispute.assigned_to, assigned_to),
        (Dispute.customer_id, customer_id), (Dispute.invoice_id, invoice_id),
    ):
        if value:
            query = query.where(column == value)
    if active is not None:
        is_active = Dispute.status.in_(ACTIVE_DISPUTE_STATUSES)
        query = query.where(is_active if active else ~is_active)
    if paging.search:
        term = like(paging.search)
        query = query.where(
            or_(Invoice.invoice_number.ilike(term, escape="\\"), Customer.name.ilike(term, escape="\\"))
        )
    sortable = {"created_at": Dispute.created_at, "disputed_amount": Dispute.disputed_amount}
    query = apply_sort(query, paging.sort, sortable, "-created_at").order_by(Dispute.id)
    rows, meta = paginate(ctx.db, query, paging)
    return {"data": [_out(r) for r in rows], "meta": meta}


@router.post("", status_code=201, response_model=Data[DisputeDetailOut])
def open_dispute(body: DisputeIn, ctx: Ctx = Depends(require("disputes:write"))):
    dispute = service.create(ctx, **body.model_dump())
    ctx.db.commit()
    return _detail(ctx, dispute.id)


@router.get("/{dispute_id}", response_model=Data[DisputeDetailOut])
def read(dispute_id: uuid.UUID, ctx: Ctx = Depends(require("disputes:read"))):
    return _detail(ctx, dispute_id)


def _lock(ctx: Ctx, dispute_id: uuid.UUID) -> tuple[Dispute, Invoice]:
    # Always invoice first, then dispute: the same order as opening one.
    invoice_id = get_owned(ctx, Dispute, dispute_id).invoice_id
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    return get_owned(ctx, Dispute, dispute_id, for_update=True), invoice


@router.patch("/{dispute_id}", response_model=Data[DisputeDetailOut])
def update(dispute_id: uuid.UUID, body: DisputeUpdate, ctx: Ctx = Depends(require("disputes:write"))):
    dispute, invoice = _lock(ctx, dispute_id)
    if dispute.status in CLOSED:
        raise Unprocessable("Reopen the dispute before changing it.")
    updates = {
        k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k == "assigned_to"
    }
    changes = activity.diff(dispute, updates)
    if "disputed_amount" in changes:
        service.ensure_within_balance(ctx, invoice, updates["disputed_amount"], excluding=dispute.id)
    if "assigned_to" in changes and updates["assigned_to"]:
        ensure_assignable(ctx, updates["assigned_to"])
    for key, value in updates.items():
        setattr(dispute, key, value)
    if "assigned_to" in changes and dispute.assigned_to:
        service.notify_assigned(ctx, dispute, invoice.invoice_number)
    if changes:
        activity.record(ctx, "updated", "dispute", dispute.id, "Updated dispute", changes)
    ctx.db.commit()
    return _detail(ctx, dispute.id)


@router.post("/{dispute_id}/status", response_model=Data[DisputeDetailOut])
def change_status(dispute_id: uuid.UUID, body: StatusIn, ctx: Ctx = Depends(require("disputes:write"))):
    dispute, invoice = _lock(ctx, dispute_id)
    previous = dispute.status
    closing = body.status in CLOSED
    if closing and not body.resolution_notes:
        raise Unprocessable("Add resolution notes to close a dispute.")
    if body.credit_note_amount and body.status != "resolved":
        raise Unprocessable("A credit note applies only when resolving a dispute.")
    if previous in CLOSED and closing:
        raise Conflict("This dispute is already closed. Reopen it first.")
    if body.credit_note_amount:
        if body.credit_note_amount > dispute.disputed_amount:
            raise Unprocessable("A credit note cannot be more than the disputed amount.")
        issued = ctx.db.scalars(
            tenant_select(ctx, InvoiceAdjustment).where(
                InvoiceAdjustment.dispute_id == dispute.id, InvoiceAdjustment.reversed_at.is_(None)
            )
        ).first()
        if issued:
            raise Conflict("A credit note was already recorded for this dispute.")
    if previous in CLOSED and not closing:
        if invoice.lifecycle != "issued":
            raise Unprocessable("The invoice is no longer open, so the dispute cannot be reopened.")
        service.ensure_within_balance(ctx, invoice, dispute.disputed_amount, excluding=dispute.id)

    dispute.status = body.status
    dispute.resolution_notes = body.resolution_notes if closing else None
    dispute.resolved_at = datetime.now(UTC) if closing else None
    if body.credit_note_amount:
        ctx.ensure("adjustments:write")
        ledger.add_adjustment(
            ctx, invoice.id, "credit_note", body.credit_note_amount,
            reference=body.credit_note_reference, note=body.resolution_notes, dispute_id=dispute.id,
        )
        activity.record(
            ctx, "adjusted", "invoice", invoice.id,
            f"Recorded credit_note of {body.credit_note_amount:.2f} from dispute",
        )
    activity.record(
        ctx, "status_changed", "dispute", dispute.id, f"Status {previous} to {body.status}",
        {"status": [previous, body.status]},
    )
    if closing:
        for person in {dispute.created_by, dispute.assigned_to} - {None}:
            notify_assignee(
                ctx, person, "dispute_resolved",
                f"Dispute on invoice {invoice.invoice_number} {body.status}", f"/disputes/{dispute.id}",
                f"dispute-closed:{dispute.id}:{dispute.resolved_at.isoformat()}",
            )
    ctx.db.commit()
    return _detail(ctx, dispute.id)


@router.post("/{dispute_id}/comments", status_code=201, response_model=Data[DisputeDetailOut])
def add_comment(dispute_id: uuid.UUID, body: CommentIn, ctx: Ctx = Depends(require("disputes:write"))):
    dispute = get_owned(ctx, Dispute, dispute_id)
    ctx.db.add(
        DisputeComment(
            organization_id=ctx.org_id, dispute_id=dispute.id, author_id=ctx.user.id, body=body.body
        )
    )
    activity.record(ctx, "commented", "dispute", dispute.id, "Added a comment")
    ctx.db.commit()
    return _detail(ctx, dispute.id)


@router.post("/{dispute_id}/attachments", status_code=201, response_model=Data[AttachmentOut])
def upload(
    dispute_id: uuid.UUID, file: UploadFile = File(...), ctx: Ctx = Depends(require("disputes:write"))
):
    dispute = get_owned(ctx, Dispute, dispute_id)
    limit = get_settings().max_upload_bytes
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise Unprocessable(f"Files can be up to {limit // (1024 * 1024)} MB.")
    content_type, extension = storage.detect(content)
    stem = re.split(r"[\\/]", file.filename or "evidence")[-1].rsplit(".", 1)[0]
    stem = re.sub(r"[^\w .()-]", "_", stem).strip(" .")[:150] or "evidence"
    attachment = DisputeAttachment(
        organization_id=ctx.org_id, dispute_id=dispute.id, filename=stem + extension,
        content_type=content_type, size=len(content), uploaded_by=ctx.user.id,
        storage_key=storage.save(ctx.org_id, content),
    )
    ctx.db.add(attachment)
    activity.record(ctx, "attached", "dispute", dispute.id, f"Attached {attachment.filename}")
    ctx.db.commit()
    return {"data": attachment}


@router.get("/{dispute_id}/attachments/{attachment_id}")
def download(
    dispute_id: uuid.UUID, attachment_id: uuid.UUID, ctx: Ctx = Depends(require("disputes:read"))
):
    attachment = get_owned(ctx, DisputeAttachment, attachment_id)
    if attachment.dispute_id != dispute_id:
        raise NotFound("Record not found.")
    return FileResponse(
        storage.path_of(attachment.storage_key),
        media_type=attachment.content_type,
        filename=attachment.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )
