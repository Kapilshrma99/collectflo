"""Scheduled maintenance. Safe to run any number of times."""

import logging
from datetime import date, timedelta

from sqlalchemy import func, select

from app.core.permissions import ROLES
from app.core.tenancy import Ctx
from app.models import (
    ActivityLog,
    Followup,
    Invoice,
    Organization,
    OrganizationMember,
    PaymentPromise,
)
from app.modules.ledger import service as ledger
from app.modules.ledger.queries import invoice_query, invoice_view
from app.modules.notifications.service import notify

log = logging.getLogger("collectflow.jobs")


def _mark_missed(ctx: Ctx, today: date) -> None:
    rows = ctx.db.execute(
        select(
            PaymentPromise,
            ledger.received_since(ctx).label("received"),
            (Invoice.total_amount - Invoice.amount_paid - Invoice.amount_adjusted).label("balance"),
        )
        .join(Invoice, Invoice.id == PaymentPromise.invoice_id)
        .where(
            PaymentPromise.organization_id == ctx.org_id,
            PaymentPromise.status == "pending",
            PaymentPromise.promised_date < today,
        )
        .with_for_update(of=PaymentPromise, skip_locked=True)
    ).all()
    for promise, received, balance in rows:
        if received > 0:
            continue  # money arrived: a person decides
        if balance <= 0:
            # Closed by TDS, a credit note or another route: nothing was broken.
            promise.status = "cancelled"
            ctx.db.add(
                ActivityLog(
                    organization_id=ctx.org_id, actor_id=None, action="status_changed",
                    entity_type="promise", entity_id=promise.id,
                    summary="Withdrawn: the invoice was settled without this payment",
                )
            )
            continue
        promise.status = "missed"
        ctx.db.add(
            ActivityLog(
                organization_id=ctx.org_id, actor_id=None, action="status_changed", entity_type="promise",
                entity_id=promise.id, summary="Marked missed: date passed with no payment",
            )
        )
        notify(
            ctx.db, ctx.org_id, promise.employee_id, "promise_missed",
            f"Payment promise of {promise.amount:.2f} was missed", f"/invoices/{promise.invoice_id}",
            f"promise-missed:{promise.id}",
        )


def _followups_due(ctx: Ctx, today: date) -> None:
    due = ctx.db.scalars(
        select(Followup).where(
            Followup.organization_id == ctx.org_id,
            Followup.status == "open",
            Followup.due_on <= today + timedelta(days=1),
        )
    )
    for followup in due:
        notify(
            ctx.db, ctx.org_id, followup.assigned_to, "followup_due",
            f"Follow-up due {followup.due_on:%d %b}", "/followups",
            f"followup-due:{followup.id}:{followup.due_on.isoformat()}",
        )


def _overdue_digest(ctx: Ctx, today: date) -> None:
    view = invoice_view(ctx, today)
    count = ctx.db.scalar(
        select(func.count()).select_from(invoice_query(ctx, view).where(view.is_overdue).subquery())
    )
    if not count:
        return
    finance_roles = [code for code, (_, granted) in ROLES.items() if "payments:write" in granted]
    recipients = ctx.db.scalars(
        select(OrganizationMember.user_id).where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.is_active,
            OrganizationMember.accepted_at.is_not(None),
            OrganizationMember.role_code.in_(finance_roles),
        )
    )
    for user_id in recipients:
        notify(
            ctx.db, ctx.org_id, user_id, "invoices_overdue", f"{count} invoices are overdue",
            "/invoices?overdue=true", f"overdue:{today.isoformat()}",
        )


def run_all(db, today: date | None = None) -> None:
    for org in db.scalars(select(Organization)).all():
        ctx = Ctx(db=db, user=None, org=org, role="owner")
        day = today or ctx.today()
        try:
            _mark_missed(ctx, day)
            _followups_due(ctx, day)
            _overdue_digest(ctx, day)
            db.commit()
        except Exception:
            db.rollback()
            log.exception("scheduled job failed for organisation %s", org.id)
