import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends

from app.core import ratelimit
from app.core.api import Data
from app.core.errors import Conflict, Unprocessable
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import AIClassification, Customer, Invoice
from app.modules.activity import service as activity
from app.modules.ai import provider, schemas, service
from app.modules.disputes import service as disputes
from app.modules.promises import service as promises

router = APIRouter(prefix="/ai", tags=["ai"])


def _limit(ctx: Ctx) -> None:
    ratelimit.hit(f"ai:{ctx.org_id}", 200, 3600)


def _out(ctx: Ctx, record: AIClassification) -> dict:
    output = schemas.Classification.model_validate(record.output)
    return {
        "data": {
            "id": record.id,
            "customer_id": record.customer_id,
            "invoice_id": record.invoice_id,
            "input_text": record.input_text,
            "output": output,
            "status": record.status,
            "low_confidence": output.confidence < service.LOW_CONFIDENCE,
            "warnings": service.warnings_for(ctx, output, record.customer_id, record.invoice_id),
            "created_at": record.created_at,
        }
    }


@router.get("/status", response_model=Data[schemas.StatusOut])
def status(ctx: Ctx = Depends(require("ai:use"))):
    return {"data": {"enabled": provider.is_enabled()}}


@router.post("/classify-reply", status_code=201, response_model=Data[schemas.ClassificationOut])
def classify(body: schemas.ClassifyIn, ctx: Ctx = Depends(require("ai:use"))):
    _limit(ctx)
    get_owned(ctx, Customer, body.customer_id)
    if body.invoice_id:
        invoice = get_owned(ctx, Invoice, body.invoice_id)
        if invoice.customer_id != body.customer_id:
            raise Unprocessable("That invoice does not belong to this customer.")
    output, model = service.classify(ctx, body.customer_id, body.invoice_id, body.message)
    record = AIClassification(
        organization_id=ctx.org_id, customer_id=body.customer_id, invoice_id=body.invoice_id,
        input_text=body.message, output=output.model_dump(mode="json"),
        confidence=Decimal(str(round(output.confidence, 3))), model=model, created_by=ctx.user.id,
    )
    ctx.db.add(record)
    ctx.db.commit()
    return _out(ctx, record)


def _pending(ctx: Ctx, classification_id: uuid.UUID) -> AIClassification:
    record = get_owned(ctx, AIClassification, classification_id, for_update=True)
    if record.status != "pending":
        raise Conflict(f"This suggestion was already {record.status}.")
    return record


@router.get("/classifications", response_model=Data[list[schemas.ClassificationOut]])
def list_classifications(customer_id: uuid.UUID, ctx: Ctx = Depends(require("ai:use"))):
    records = ctx.db.scalars(
        tenant_select(ctx, AIClassification)
        .where(AIClassification.customer_id == customer_id)
        .order_by(AIClassification.created_at.desc())
        .limit(20)
    )
    return {"data": [_out(ctx, r)["data"] for r in records]}


@router.post("/classifications/{classification_id}/confirm",
             response_model=Data[schemas.ClassificationOut])
def confirm(
    classification_id: uuid.UUID, body: schemas.ConfirmIn, ctx: Ctx = Depends(require("ai:use"))
):
    """Saves the values the person reviewed, not the model's."""
    record = _pending(ctx, classification_id)
    if (body.dispute or body.promise) and not record.invoice_id:
        raise Unprocessable("Choose an invoice before recording a dispute or promise.")
    if body.dispute:
        ctx.ensure("disputes:write")
        disputes.create(ctx, invoice_id=record.invoice_id, **body.dispute.model_dump())
    if body.promise:
        ctx.ensure("followups:write")
        promises.create(ctx, record.invoice_id, body.promise.amount, body.promise.promised_date)
    record.status, record.decided_by = "confirmed", ctx.user.id
    activity.record(ctx, "ai_confirmed", "customer", record.customer_id, "Confirmed an AI suggestion")
    ctx.db.commit()
    return _out(ctx, record)


@router.post("/classifications/{classification_id}/reject", response_model=Data[schemas.ClassificationOut])
def reject(classification_id: uuid.UUID, ctx: Ctx = Depends(require("ai:use"))):
    record = _pending(ctx, classification_id)
    record.status, record.decided_by = "rejected", ctx.user.id
    ctx.db.commit()
    return _out(ctx, record)


@router.post("/draft-message", response_model=Data[schemas.DraftOut])
def draft(body: schemas.DraftIn, ctx: Ctx = Depends(require("ai:use"))):
    _limit(ctx)
    return {"data": service.draft_message(ctx, body.customer_id, body.invoice_id, body.tone)}


@router.post("/customers/{customer_id}/summary", response_model=Data[schemas.SummaryOut])
def summary(customer_id: uuid.UUID, ctx: Ctx = Depends(require("ai:use"))):
    _limit(ctx)
    return {"data": service.customer_summary(ctx, customer_id)}
