"""Derived invoice figures. Every screen, filter and report uses these expressions and no others."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import Date, Integer, and_, case, cast, func, literal, select

from app.core.tenancy import Ctx
from app.models import ACTIVE_DISPUTE_STATUSES, Customer, Dispute, Invoice

ZERO = literal(Decimal("0.00"))


@dataclass
class InvoiceView:
    balance: object
    outstanding: object
    disputed: object
    collectible: object
    overdue_amount: object
    is_overdue: object
    days_overdue: object
    status: object
    bucket: object
    disputes: object

    def columns(self) -> list:
        return [
            self.balance.label("balance"),
            self.disputed.label("disputed_amount"),
            self.collectible.label("collectible_amount"),
            self.is_overdue.label("is_overdue"),
            self.days_overdue.label("days_overdue"),
            self.status.label("status"),
            self.bucket.label("ageing_bucket"),
        ]


def invoice_view(ctx: Ctx, today: date | None = None) -> InvoiceView:
    today = today or ctx.today()
    disputes = (
        select(Dispute.invoice_id, func.sum(Dispute.disputed_amount).label("amount"))
        .where(Dispute.organization_id == ctx.org_id, Dispute.status.in_(ACTIVE_DISPUTE_STATUSES))
        .group_by(Dispute.invoice_id)
        .subquery()
    )
    issued = Invoice.lifecycle == "issued"
    balance = Invoice.total_amount - Invoice.amount_paid - Invoice.amount_adjusted
    outstanding = case((issued, balance), else_=ZERO)
    disputed = case((issued, func.least(func.coalesce(disputes.c.amount, ZERO), balance)), else_=ZERO)
    is_overdue = and_(issued, balance > 0, Invoice.due_date < today)
    days = case((is_overdue, cast(literal(today, Date) - Invoice.due_date, Integer)), else_=0)
    status = case(
        (Invoice.lifecycle == "cancelled", "cancelled"),
        (Invoice.lifecycle == "draft", "draft"),
        (balance == 0, "paid"),
        (disputed > 0, "disputed"),
        (Invoice.due_date < today, "overdue"),
        (Invoice.amount_paid + Invoice.amount_adjusted > 0, "partially_paid"),
        else_="unpaid",
    )
    bucket = case(
        (Invoice.due_date >= today, "not_due"),
        (Invoice.due_date >= today - timedelta(days=30), "1_30"),
        (Invoice.due_date >= today - timedelta(days=60), "31_60"),
        (Invoice.due_date >= today - timedelta(days=90), "61_90"),
        else_="90_plus",
    )
    return InvoiceView(
        balance=balance,
        outstanding=outstanding,
        disputed=disputed,
        collectible=outstanding - disputed,
        overdue_amount=case((is_overdue, balance), else_=ZERO),
        is_overdue=is_overdue,
        days_overdue=days,
        status=status,
        bucket=bucket,
        disputes=disputes,
    )


def invoice_query(ctx: Ctx, view: InvoiceView):
    """Rows of (Invoice, customer_name, *derived columns), scoped to the organisation."""
    return (
        select(Invoice, Customer.name.label("customer_name"), *view.columns())
        .join(Customer, and_(Customer.id == Invoice.customer_id, Customer.organization_id == ctx.org_id))
        .outerjoin(view.disputes, view.disputes.c.invoice_id == Invoice.id)
        .where(Invoice.organization_id == ctx.org_id)
    )


def customer_totals(ctx: Ctx):
    """Subquery: outstanding, overdue and disputed per customer."""
    view = invoice_view(ctx)
    return (
        select(
            Invoice.customer_id,
            func.sum(view.outstanding).label("outstanding"),
            func.sum(view.overdue_amount).label("overdue"),
            func.sum(view.disputed).label("disputed"),
        )
        .outerjoin(view.disputes, view.disputes.c.invoice_id == Invoice.id)
        .where(Invoice.organization_id == ctx.org_id)
        .group_by(Invoice.customer_id)
        .subquery()
    )
