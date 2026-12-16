import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.core.api import BusinessDate, Money, Schema
from app.models import DISPUTE_CATEGORIES


class Classification(BaseModel):
    """What the model must return. Anything else is rejected."""

    category: Literal["payment_promise", "dispute", "payment_claim", "query", "other"]
    dispute_category: Literal[DISPUTE_CATEGORIES] | None = None
    claimed_received_quantity: Decimal | None = Field(None, ge=0)
    claimed_invoice_quantity: Decimal | None = Field(None, ge=0)
    promised_amount: Decimal | None = Field(None, gt=0)
    promised_date: date | None = None
    payment_status: Literal["blocked_by_dispute", "promised", "claimed_paid", "unclear"]
    summary: str = Field(max_length=600)
    suggested_action: str = Field(max_length=600)
    confidence: float = Field(ge=0, le=1)


class Draft(BaseModel):
    message: str = Field(min_length=10, max_length=1500)


class Summary(BaseModel):
    summary: str = Field(min_length=10, max_length=1500)
    suggested_next_step: str = Field(min_length=3, max_length=400)


class ClassifyIn(Schema):
    customer_id: uuid.UUID
    invoice_id: uuid.UUID | None = None
    message: str = Field(min_length=3, max_length=4000)


class DisputeValues(Schema):
    category: Literal[DISPUTE_CATEGORIES]
    disputed_amount: Money
    explanation: str = Field(min_length=1, max_length=4000)
    assigned_to: uuid.UUID | None = None


class PromiseValues(Schema):
    amount: Money
    promised_date: BusinessDate


class ConfirmIn(Schema):
    dispute: DisputeValues | None = None
    promise: PromiseValues | None = None


class ClassificationOut(Schema):
    id: uuid.UUID
    customer_id: uuid.UUID
    invoice_id: uuid.UUID | None
    input_text: str
    output: Classification
    status: str
    low_confidence: bool
    warnings: list[str]
    created_at: datetime


class DraftIn(Schema):
    customer_id: uuid.UUID
    invoice_id: uuid.UUID | None = None
    tone: Literal["polite", "firm", "final"] = "polite"


class DraftOut(Schema):
    message: str
    source: Literal["ai", "template"]


class SummaryOut(Schema):
    summary: str
    suggested_next_step: str
    source: Literal["ai", "rules"]


class StatusOut(Schema):
    enabled: bool
