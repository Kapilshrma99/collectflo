import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.api import BusinessDate, Money, MoneyOut, Schema


class ItemIn(Schema):
    description: str = Field(min_length=1, max_length=300)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit_price: Money


class InvoiceIn(Schema):
    customer_id: uuid.UUID
    invoice_number: str = Field(min_length=1, max_length=64)
    invoice_date: BusinessDate
    due_date: BusinessDate | None = None
    total_amount: Money | None = None
    items: list[ItemIn] = Field(default_factory=list, max_length=200)
    notes: str | None = Field(None, max_length=4000)
    draft: bool = False


class InvoiceUpdate(Schema):
    invoice_number: str | None = Field(None, min_length=1, max_length=64)
    invoice_date: BusinessDate | None = None
    due_date: BusinessDate | None = None
    total_amount: Money | None = None
    notes: str | None = Field(None, max_length=4000)


class AdjustmentIn(Schema):
    kind: Literal["credit_note", "tds", "write_off"]
    amount: Money
    reference: str | None = Field(None, max_length=64)
    note: str | None = Field(None, max_length=1000)


class ReasonIn(Schema):
    reason: str = Field(min_length=1, max_length=300)


class InvoiceOut(Schema):
    id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    invoice_number: str
    invoice_date: date
    due_date: date
    total_amount: MoneyOut
    amount_paid: MoneyOut
    amount_adjusted: MoneyOut
    balance: MoneyOut
    disputed_amount: MoneyOut
    collectible_amount: MoneyOut
    status: str
    is_overdue: bool
    days_overdue: int
    has_open_dispute: bool
    ageing_bucket: str
    lifecycle: str
    notes: str | None


class ItemOut(Schema):
    description: str
    quantity: Decimal
    unit_price: MoneyOut
    line_total: MoneyOut


class InvoicePaymentOut(Schema):
    payment_id: uuid.UUID
    amount: MoneyOut
    received_on: date
    method: str
    reference: str | None
    reversed_at: datetime | None


class AdjustmentOut(Schema):
    id: uuid.UUID
    kind: str
    amount: MoneyOut
    reference: str | None
    note: str | None
    created_at: datetime
    reversed_at: datetime | None
    reversal_reason: str | None


class InvoiceDetailOut(InvoiceOut):
    items: list[ItemOut]
    payments: list[InvoicePaymentOut]
    adjustments: list[AdjustmentOut]
