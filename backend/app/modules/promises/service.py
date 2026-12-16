import uuid
from datetime import date
from decimal import Decimal

from app.core.errors import Unprocessable
from app.core.tenancy import Ctx, get_owned
from app.models import Invoice, PaymentPromise
from app.modules.activity import service as activity
from app.modules.ledger import service as ledger
from app.modules.workflow import ensure_assignable


def create(
    ctx: Ctx, invoice_id: uuid.UUID, amount: Decimal, promised_date: date,
    employee_id: uuid.UUID | None = None, note: str | None = None,
) -> PaymentPromise:
    invoice = get_owned(ctx, Invoice, invoice_id, for_update=True)
    if invoice.lifecycle != "issued":
        raise Unprocessable("Promises can only be recorded against issued invoices.")
    if promised_date < ctx.today():
        raise Unprocessable("The promised date cannot be in the past.")
    if amount > ledger.balance_of(invoice):
        raise Unprocessable(f"The promise exceeds the invoice balance of {ledger.balance_of(invoice)}.")
    employee_id = employee_id or ctx.user.id
    ensure_assignable(ctx, employee_id)
    promise = PaymentPromise(
        organization_id=ctx.org_id, customer_id=invoice.customer_id, invoice_id=invoice.id, amount=amount,
        promised_date=promised_date, employee_id=employee_id, note=note, created_by=ctx.user.id,
    )
    ctx.db.add(promise)
    ctx.db.flush()
    activity.record(
        ctx, "recorded", "promise", promise.id,
        f"Promise of {amount:.2f} by {promised_date.isoformat()} on invoice {invoice.invoice_number}",
    )
    return promise
