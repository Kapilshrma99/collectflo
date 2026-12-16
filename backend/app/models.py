import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import DateTime

MONEY = Numeric(14, 2)

DISPUTE_CATEGORIES = (
    "quantity_mismatch", "delivery_not_received", "damaged_goods", "pricing_mismatch", "tax_gst",
    "missing_documentation", "quality", "invoice_incorrect", "other",
)
ACTIVE_DISPUTE_STATUSES = ("open", "under_investigation", "waiting_for_customer", "waiting_for_internal")
DISPUTE_STATUSES = ACTIVE_DISPUTE_STATUSES + ("resolved", "rejected")
PAYMENT_METHODS = ("bank_transfer", "upi", "cheque", "cash", "other", "opening_balance")
CHANNELS = ("phone", "whatsapp", "email", "in_person", "other")
PROMISE_STATUSES = ("pending", "fulfilled", "partially_fulfilled", "missed", "cancelled")
ADJUSTMENT_KINDS = ("credit_note", "tds", "write_off")


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    listed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({listed})", name=f"{column}_valid")


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


Base.metadata.naming_convention = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    "pk": "pk_%(table_name)s",
}


class Record:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Timestamped(Record):
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Tenant:
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)


def tenant_key() -> UniqueConstraint:
    return UniqueConstraint("organization_id", "id")


def tenant_fk(column: str, table: str, **kwargs) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["organization_id", column], [f"{table}.organization_id", f"{table}.id"], **kwargs
    )


def member_fk(column: str) -> ForeignKeyConstraint:
    """The referenced user must be a member of the same organisation."""
    return ForeignKeyConstraint(
        ["organization_id", column],
        ["organization_members.organization_id", "organization_members.user_id"],
    )


def invoice_of_customer_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["organization_id", "customer_id", "invoice_id"],
        ["invoices.organization_id", "invoices.customer_id", "invoices.id"],
    )


class Organization(Timestamped, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(160))
    gstin: Mapped[str | None] = mapped_column(String(15))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")


class User(Timestamped, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254))
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(32))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    # Bumped on password change so outstanding access tokens stop working.
    session_version: Mapped[int] = mapped_column(default=1)
    __table_args__ = (Index("uq_users_email_lower", text("lower(email)"), unique=True),)


class Role(Base):
    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))


class Permission(Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(48), primary_key=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"), primary_key=True)
    permission_code: Mapped[str] = mapped_column(ForeignKey("permissions.code"), primary_key=True)


class OrganizationMember(Timestamped, Tenant, Base):
    __tablename__ = "organization_members"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    is_active: Mapped[bool] = mapped_column(default=True)
    # Null until the person accepts the invitation; a pending membership grants nothing.
    accepted_at: Mapped[datetime | None]
    __table_args__ = (tenant_key(), UniqueConstraint("organization_id", "user_id"))


class RefreshToken(Record, Base):
    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class UserToken(Record, Base):
    __tablename__ = "user_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))
    membership_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organization_members.id", ondelete="CASCADE")
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    __table_args__ = (one_of("purpose", ("reset", "invite")),)


class Customer(Timestamped, Tenant, Base):
    __tablename__ = "customers"
    name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str | None] = mapped_column(String(120))
    gstin: Mapped[str | None] = mapped_column(String(15))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(254))
    billing_address: Mapped[str | None] = mapped_column(Text)
    payment_terms_days: Mapped[int] = mapped_column(default=30)
    credit_limit: Mapped[Decimal | None] = mapped_column(MONEY)
    notes: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None]
    __table_args__ = (
        tenant_key(),
        CheckConstraint("payment_terms_days BETWEEN 0 AND 365", name="terms_range"),
        Index(
            "uq_customers_org_name", "organization_id", text("lower(name)"),
            unique=True, postgresql_where=text("archived_at IS NULL"),
        ),
    )


class Invoice(Timestamped, Tenant, Base):
    __tablename__ = "invoices"
    customer_id: Mapped[uuid.UUID]
    invoice_number: Mapped[str] = mapped_column(String(64))
    financial_year: Mapped[int]
    invoice_date: Mapped[date]
    due_date: Mapped[date]
    total_amount: Mapped[Decimal] = mapped_column(MONEY)
    amount_paid: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    amount_adjusted: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    lifecycle: Mapped[str] = mapped_column(String(16), default="issued")
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        tenant_key(),
        UniqueConstraint("organization_id", "customer_id", "id"),
        tenant_fk("customer_id", "customers"),
        one_of("lifecycle", ("draft", "issued", "cancelled")),
        CheckConstraint("total_amount > 0", name="total_positive"),
        CheckConstraint("amount_paid >= 0 AND amount_adjusted >= 0", name="amounts_not_negative"),
        CheckConstraint("amount_paid + amount_adjusted <= total_amount", name="not_overpaid"),
        CheckConstraint("due_date >= invoice_date", name="due_after_invoice"),
        Index(
            "uq_invoices_org_fy_number", "organization_id", "financial_year",
            text("lower(invoice_number)"), unique=True,
        ),
        Index("ix_invoices_org_due", "organization_id", "due_date"),
        Index("ix_invoices_org_customer", "organization_id", "customer_id"),
    )


class InvoiceItem(Record, Tenant, Base):
    __tablename__ = "invoice_items"
    invoice_id: Mapped[uuid.UUID] = mapped_column(index=True)
    position: Mapped[int]
    description: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    line_total: Mapped[Decimal] = mapped_column(MONEY)
    __table_args__ = (tenant_fk("invoice_id", "invoices", ondelete="CASCADE"),)


class InvoiceAdjustment(Record, Tenant, Base):
    __tablename__ = "invoice_adjustments"
    invoice_id: Mapped[uuid.UUID] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(16))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    reference: Mapped[str | None] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(Text)
    dispute_id: Mapped[uuid.UUID | None]
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reversed_at: Mapped[datetime | None]
    reversal_reason: Mapped[str | None] = mapped_column(String(300))
    __table_args__ = (
        tenant_key(),
        tenant_fk("invoice_id", "invoices"),
        tenant_fk("dispute_id", "disputes"),
        one_of("kind", ADJUSTMENT_KINDS),
        CheckConstraint("amount > 0", name="amount_positive"),
    )


class Payment(Timestamped, Tenant, Base):
    __tablename__ = "payments"
    customer_id: Mapped[uuid.UUID]
    amount: Mapped[Decimal] = mapped_column(MONEY)
    received_on: Mapped[date]
    method: Mapped[str] = mapped_column(String(20))
    reference: Mapped[str | None] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reversed_at: Mapped[datetime | None]
    reversed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reversal_reason: Mapped[str | None] = mapped_column(String(300))
    __table_args__ = (
        tenant_key(),
        tenant_fk("customer_id", "customers"),
        one_of("method", PAYMENT_METHODS),
        CheckConstraint("amount > 0", name="amount_positive"),
        UniqueConstraint("organization_id", "idempotency_key"),
        Index(
            "uq_payments_org_method_reference", "organization_id", "method", text("lower(reference)"),
            unique=True, postgresql_where=text("reference IS NOT NULL AND reversed_at IS NULL"),
        ),
        Index("ix_payments_org_received", "organization_id", "received_on"),
        Index("ix_payments_org_customer", "organization_id", "customer_id"),
    )


class PaymentAllocation(Record, Tenant, Base):
    __tablename__ = "payment_allocations"
    payment_id: Mapped[uuid.UUID] = mapped_column(index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY)
    __table_args__ = (
        tenant_fk("payment_id", "payments"),
        tenant_fk("invoice_id", "invoices"),
        UniqueConstraint("payment_id", "invoice_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
    )


class Dispute(Timestamped, Tenant, Base):
    __tablename__ = "disputes"
    customer_id: Mapped[uuid.UUID]
    invoice_id: Mapped[uuid.UUID] = mapped_column(index=True)
    category: Mapped[str] = mapped_column(String(32))
    disputed_amount: Mapped[Decimal] = mapped_column(MONEY)
    explanation: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="open")
    assigned_to: Mapped[uuid.UUID | None]
    resolution_notes: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        tenant_key(),
        invoice_of_customer_fk(),
        member_fk("assigned_to"),
        one_of("category", DISPUTE_CATEGORIES),
        one_of("status", DISPUTE_STATUSES),
        CheckConstraint("disputed_amount > 0", name="amount_positive"),
        Index("ix_disputes_org_status", "organization_id", "status"),
    )


class DisputeComment(Record, Tenant, Base):
    __tablename__ = "dispute_comments"
    dispute_id: Mapped[uuid.UUID] = mapped_column(index=True)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    __table_args__ = (tenant_fk("dispute_id", "disputes"),)


class DisputeAttachment(Record, Tenant, Base):
    __tablename__ = "dispute_attachments"
    dispute_id: Mapped[uuid.UUID] = mapped_column(index=True)
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(80))
    size: Mapped[int]
    storage_key: Mapped[str] = mapped_column(String(200))
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (tenant_fk("dispute_id", "disputes"),)


class Followup(Timestamped, Tenant, Base):
    __tablename__ = "followups"
    customer_id: Mapped[uuid.UUID] = mapped_column(index=True)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    assigned_to: Mapped[uuid.UUID]
    due_on: Mapped[date]
    channel: Mapped[str] = mapped_column(String(16))
    notes: Mapped[str | None] = mapped_column(Text)
    customer_response: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="open")
    completed_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        tenant_key(),
        tenant_fk("customer_id", "customers"),
        invoice_of_customer_fk(),
        member_fk("assigned_to"),
        one_of("channel", CHANNELS),
        one_of("status", ("open", "done", "cancelled")),
        Index("ix_followups_org_assignee_due", "organization_id", "assigned_to", "due_on"),
    )


class PaymentPromise(Timestamped, Tenant, Base):
    __tablename__ = "payment_promises"
    customer_id: Mapped[uuid.UUID] = mapped_column(index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY)
    promised_date: Mapped[date]
    employee_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(24), default="pending")
    note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None]
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        tenant_key(),
        invoice_of_customer_fk(),
        member_fk("employee_id"),
        one_of("status", PROMISE_STATUSES),
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("ix_promises_org_status_date", "organization_id", "status", "promised_date"),
    )


class ActivityLog(Record, Tenant, Base):
    __tablename__ = "activity_logs"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(48))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[uuid.UUID]
    summary: Mapped[str] = mapped_column(String(300))
    changes: Mapped[dict | None] = mapped_column(JSONB)
    __table_args__ = (Index("ix_activity_org_entity", "organization_id", "entity_type", "entity_id"),)


class Notification(Record, Tenant, Base):
    __tablename__ = "notifications"
    user_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    link: Mapped[str] = mapped_column(String(200))
    dedupe_key: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[datetime | None]
    __table_args__ = (member_fk("user_id"), UniqueConstraint("organization_id", "user_id", "dedupe_key"))


class ImportJob(Timestamped, Tenant, Base):
    __tablename__ = "import_jobs"
    filename: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="previewed")
    total_rows: Mapped[int]
    valid_rows: Mapped[int]
    create_customers: Mapped[bool]
    rows: Mapped[list] = mapped_column(JSONB)
    errors: Mapped[list] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (tenant_key(), one_of("status", ("previewed", "committed")))


class AIClassification(Timestamped, Tenant, Base):
    __tablename__ = "ai_classifications"
    customer_id: Mapped[uuid.UUID]
    invoice_id: Mapped[uuid.UUID | None]
    input_text: Mapped[str] = mapped_column(Text)
    output: Mapped[dict] = mapped_column(JSONB)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    model: Mapped[str] = mapped_column(String(80))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (
        tenant_key(),
        tenant_fk("customer_id", "customers"),
        invoice_of_customer_fk(),
        one_of("status", ("pending", "confirmed", "rejected")),
    )
