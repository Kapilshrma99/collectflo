import uuid
from decimal import Decimal

from sqlalchemy import func, select

from app.core.errors import Unprocessable
from app.core.tenancy import Ctx, get_owned
from app.models import ACTIVE_DISPUTE_STATUSES, Dispute, Invoice
from app.modules.activity import service as activity
from app.modules.ledger import service as ledger
from app.modules.workflow import ensure_assignable, notify_assignee


def ensure_within_balance(ctx: Ctx, invoice: Invoice, amount: Decimal, excluding=None) -> None:
    """Caller holds the invoice row lock, so concurrent disputes cannot both pass."""
    query = select(func.coalesce(func.sum(Dispute.disputed_amount), Decimal("0.00"))).where(
        Dispute.organization_id == ctx.org_id,
        Dispute.invoice_id == invoice.id,
        Dispute.status.in_(ACTIVE_DISPUTE_STATUSES),
    )
    if excluding:
        query = query.where(Dispute.id != excluding)
    available = ledger.balance_of(invoice) - ctx.db.scalar(query)
    if amount > available:
        raise Unprocessable(
            f"Only {max(available, Decimal('0.00')):.2f} of this invoice is left to dispute.",
            code="exceeds_balance",
        )


def notify_assigned(ctx: Ctx, dispute: Dispute, invoice_number: str) -> None:
    notify_assignee(
        ctx, dispute.assigned_to, "dispute_assigned",
        f"Dispute on invoice {invoice_number} assigned to you", f"/disputes/{dispute.id}",
        f"dispute:{dispute.id}:{dispute.assigned_to}",
    )


def create(
    ctx: Ctx, invoice_id: uuid.UUID, category: str, disputed_amount: Decimal, explanation: str,
    assigned_to: uuid.UUID | None = None,
) -> Dispute:
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    if invoice.lifecycle != "issued":
        raise Unprocessable("Only issued invoices can be disputed.")
    ensure_within_balance(ctx, invoice, disputed_amount)
    if assigned_to:
        ensure_assignable(ctx, assigned_to)
    dispute = Dispute(
        organization_id=ctx.org_id, customer_id=invoice.customer_id, invoice_id=invoice.id,
        category=category, disputed_amount=disputed_amount, explanation=explanation,
        assigned_to=assigned_to, created_by=ctx.user.id,
    )
    ctx.db.add(dispute)
    ctx.db.flush()
    activity.record(
        ctx, "opened", "dispute", dispute.id,
        f"Opened dispute of {disputed_amount:.2f} on invoice {invoice.invoice_number}",
    )
    if assigned_to:
        notify_assigned(ctx, dispute, invoice.invoice_number)
    return dispute
