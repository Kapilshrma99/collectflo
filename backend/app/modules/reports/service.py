"""Report and dashboard queries. All figures derive from the ledger expressions."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, distinct, func, select

from app.core.api import CENT
from app.core.tenancy import Ctx, tenant_select
from app.models import (
    ACTIVE_DISPUTE_STATUSES,
    Customer,
    Dispute,
    Followup,
    Invoice,
    OrganizationMember,
    Payment,
    PaymentPromise,
    User,
)
from app.modules.ledger import service as ledger
from app.modules.ledger.queries import invoice_query, invoice_view

ZERO = Decimal("0.00")
BUCKETS = ["not_due", "1_30", "31_60", "61_90", "90_plus"]
BUCKET_LABELS = {
    "not_due": "Not due", "1_30": "1–30 days", "31_60": "31–60 days", "61_90": "61–90 days",
    "90_plus": "Over 90 days",
}
MAX_ROWS = 5000


def month_start(today: date) -> date:
    return today.replace(day=1)


def _received(ctx: Ctx, start: date, end: date, customer_id: uuid.UUID | None = None) -> list:
    """Filters for money actually collected: live payments, excluding imported opening balances."""
    filters = [
        Payment.organization_id == ctx.org_id,
        Payment.reversed_at.is_(None),
        Payment.method != "opening_balance",
        Payment.received_on >= start,
        Payment.received_on <= end,
    ]
    if customer_id:
        filters.append(Payment.customer_id == customer_id)
    return filters


def _open_invoices(ctx: Ctx, customer_id: uuid.UUID | None = None):
    view = invoice_view(ctx)
    query = invoice_query(ctx, view).where(view.outstanding > 0)
    if customer_id:
        query = query.where(Invoice.customer_id == customer_id)
    return view, query


def summary(ctx: Ctx, start: date, end: date, customer_id: uuid.UUID | None = None) -> dict:
    view, query = _open_invoices(ctx, customer_id)
    totals = ctx.db.execute(
        query.with_only_columns(
            func.coalesce(func.sum(view.outstanding), ZERO),
            func.coalesce(func.sum(view.overdue_amount), ZERO),
            func.coalesce(func.sum(view.disputed), ZERO),
            func.count().filter(view.is_overdue),
        )
    ).one()
    promises = [PaymentPromise.organization_id == ctx.org_id]
    followups = [
        Followup.organization_id == ctx.org_id, Followup.status == "open", Followup.due_on < ctx.today()
    ]
    if customer_id:
        promises.append(PaymentPromise.customer_id == customer_id)
        followups.append(Followup.customer_id == customer_id)
    # Never count more than an invoice still owes, however many promises it has.
    owed = Invoice.total_amount - Invoice.amount_paid - Invoice.amount_adjusted
    per_invoice = (
        select(func.least(func.sum(PaymentPromise.amount), owed).label("amount"))
        .select_from(PaymentPromise)
        .join(Invoice, Invoice.id == PaymentPromise.invoice_id)
        .where(*promises, PaymentPromise.status == "pending", Invoice.lifecycle == "issued")
        .group_by(Invoice.id)
        .subquery()
    )
    promised = ctx.db.scalar(select(func.coalesce(func.sum(per_invoice.c.amount), ZERO)))
    missed_customers = ctx.db.scalar(
        select(func.count(distinct(PaymentPromise.customer_id)))
        .join(Invoice, Invoice.id == PaymentPromise.invoice_id)
        .where(
            *promises,
            PaymentPromise.status == "missed",
            Invoice.lifecycle == "issued",
            Invoice.total_amount - Invoice.amount_paid - Invoice.amount_adjusted > 0,
        )
    )
    collected = ctx.db.scalar(
        select(func.coalesce(func.sum(Payment.amount), ZERO)).where(*_received(ctx, start, end, customer_id))
    )
    overdue_followups = ctx.db.scalar(select(func.count()).select_from(Followup).where(*followups))
    return {
        "outstanding": totals[0],
        "overdue": totals[1],
        "disputed": totals[2],
        "overdue_invoices": totals[3],
        "promised": promised,
        "collected": collected,
        "customers_with_missed_promises": missed_customers,
        "overdue_followups": overdue_followups,
        "period_from": start,
        "period_to": end,
    }


def ageing(ctx: Ctx, customer_id: uuid.UUID | None = None) -> list[dict]:
    view, query = _open_invoices(ctx, customer_id)
    rows = ctx.db.execute(
        query.with_only_columns(
            view.bucket.label("bucket"), func.sum(view.outstanding), func.count()
        ).group_by("bucket")
    ).all()
    found = {bucket: (amount, count) for bucket, amount, count in rows}
    return [
        {"bucket": b, "amount": found.get(b, (ZERO, 0))[0], "count": found.get(b, (ZERO, 0))[1]}
        for b in BUCKETS
    ]


def monthly_collections(ctx: Ctx, months: int, customer_id: uuid.UUID | None = None) -> list[dict]:
    today = ctx.today()
    starts = []
    cursor = month_start(today)
    for _ in range(months):
        starts.append(cursor)
        cursor = month_start(cursor - timedelta(days=1))
    starts.reverse()
    month = func.to_char(Payment.received_on, "YYYY-MM")
    rows = dict(
        ctx.db.execute(
            select(month.label("month"), func.sum(Payment.amount))
            .where(*_received(ctx, starts[0], today, customer_id))
            .group_by("month")
        ).all()
    )
    return [{"month": f"{s:%Y-%m}", "amount": rows.get(f"{s:%Y-%m}", ZERO)} for s in starts]


def dispute_breakdown(ctx: Ctx, customer_id: uuid.UUID | None = None) -> list[dict]:
    """Disputed money by category, clamped per invoice to what is still owed (as the ledger does)."""
    balance = Invoice.total_amount - Invoice.amount_paid - Invoice.amount_adjusted
    query = (
        select(Dispute.category, Dispute.invoice_id, Dispute.disputed_amount, balance.label("balance"))
        .join(Invoice, Invoice.id == Dispute.invoice_id)
        .where(
            Dispute.organization_id == ctx.org_id, Dispute.status.in_(ACTIVE_DISPUTE_STATUSES),
            Invoice.lifecycle == "issued",
        )
        .order_by(Dispute.invoice_id, Dispute.created_at)
    )
    if customer_id:
        query = query.where(Dispute.customer_id == customer_id)
    by_invoice: dict[uuid.UUID, list] = {}
    for row in ctx.db.execute(query):
        by_invoice.setdefault(row.invoice_id, []).append(row)
    totals: dict[str, list] = {}
    for rows in by_invoice.values():
        claimed = sum(r.disputed_amount for r in rows)
        remaining = min(claimed, rows[0].balance)
        clamped = remaining
        for index, row in enumerate(rows):
            share = (row.disputed_amount * clamped / claimed).quantize(CENT)
            share = remaining if index == len(rows) - 1 else min(share, remaining)
            remaining -= share
            if share > 0:
                entry = totals.setdefault(row.category, [0, ZERO])
                entry[0] += 1
                entry[1] += share
    ordered = sorted(totals.items(), key=lambda item: item[1][1], reverse=True)
    return [{"category": c, "count": n, "amount": a} for c, (n, a) in ordered]


def _recovered(ctx: Ctx, in_period) -> dict[uuid.UUID, Decimal]:
    """Money received against kept promises, each rupee credited to one promise only (newest first)."""
    rows = ctx.db.execute(
        select(
            PaymentPromise.employee_id, PaymentPromise.invoice_id, PaymentPromise.amount,
            ledger.received_since(ctx).label("received"), in_period.label("in_period"),
        )
        .where(
            PaymentPromise.organization_id == ctx.org_id,
            PaymentPromise.status.in_(("fulfilled", "partially_fulfilled")),
        )
        # Newest first: a later promise can only see later money, so it must claim it before an
        # older promise (which sees everything) does.
        .order_by(PaymentPromise.created_at.desc())
    )
    used: dict[uuid.UUID, Decimal] = {}
    result: dict[uuid.UUID, Decimal] = {}
    for row in rows:
        available = max(row.received - used.get(row.invoice_id, ZERO), ZERO)
        take = min(row.amount, available)
        used[row.invoice_id] = used.get(row.invoice_id, ZERO) + take
        if row.in_period:
            result[row.employee_id] = result.get(row.employee_id, ZERO) + take
    return result


def performance(ctx: Ctx, start: date, end: date) -> list[dict]:
    """Per team member. `recovered` is money received against promises a person confirmed as kept."""
    members = ctx.db.execute(
        tenant_select(ctx, OrganizationMember)
        .with_only_columns(User.id, User.full_name)
        .select_from(OrganizationMember)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.is_active, OrganizationMember.accepted_at.is_not(None))
        .order_by(User.full_name)
    ).all()

    def made_on(column):
        local = func.date(func.timezone(ctx.org.timezone, column))
        return and_(local >= start, local <= end)

    recovered = _recovered(ctx, made_on(PaymentPromise.created_at))
    kept = PaymentPromise.status.in_(("fulfilled", "partially_fulfilled"))
    promises = {
        row.employee_id: row
        for row in ctx.db.execute(
            select(
                PaymentPromise.employee_id,
                func.count().label("made"),
                func.count().filter(kept).label("kept"),
                func.count().filter(PaymentPromise.status == "missed").label("missed"),
            )
            .where(PaymentPromise.organization_id == ctx.org_id, made_on(PaymentPromise.created_at))
            .group_by(PaymentPromise.employee_id)
        )
    }
    done = dict(
        ctx.db.execute(
            select(Followup.assigned_to, func.count())
            .where(
                Followup.organization_id == ctx.org_id, Followup.status == "done",
                made_on(Followup.completed_at),
            )
            .group_by(Followup.assigned_to)
        ).all()
    )
    open_followups = dict(
        ctx.db.execute(
            select(Followup.assigned_to, func.count())
            .where(Followup.organization_id == ctx.org_id, Followup.status == "open")
            .group_by(Followup.assigned_to)
        ).all()
    )
    open_disputes = dict(
        ctx.db.execute(
            select(Dispute.assigned_to, func.count())
            .where(Dispute.organization_id == ctx.org_id, Dispute.status.in_(ACTIVE_DISPUTE_STATUSES))
            .group_by(Dispute.assigned_to)
        ).all()
    )
    result = []
    for user_id, name in members:
        row = promises.get(user_id)
        result.append(
            {
                "user_id": user_id,
                "name": name,
                "recovered": recovered.get(user_id, ZERO),
                "promises_made": row.made if row else 0,
                "promises_kept": row.kept if row else 0,
                "promises_missed": row.missed if row else 0,
                "followups_done": done.get(user_id, 0),
                "followups_open": open_followups.get(user_id, 0),
                "open_disputes": open_disputes.get(user_id, 0),
            }
        )
    return result


# --- tabular reports ----------------------------------------------------------------------

TEXT, MONEY, DATE, NUMBER = "text", "money", "date", "number"


def _table(columns: list[tuple[str, str, str]], rows: list[dict], totals: tuple[str, ...] = ()) -> dict:
    return {
        "columns": [{"key": k, "label": label, "type": t} for k, label, t in columns],
        "rows": rows,
        "totals": {key: sum((r[key] for r in rows), ZERO) for key in totals},
    }


def _invoice_report(ctx: Ctx, customer_id, condition, extra_columns=(), totals=("balance",)) -> dict:
    view, query = _open_invoices(ctx, customer_id)
    if condition is not None:
        query = query.where(condition(view))
    rows = ctx.db.execute(query.order_by(Invoice.due_date, Invoice.id)).all()
    data = [
        {
            "customer": r.customer_name,
            "invoice_number": r[0].invoice_number,
            "invoice_date": r[0].invoice_date,
            "due_date": r[0].due_date,
            "total_amount": r[0].total_amount,
            "balance": r.balance,
            "disputed_amount": r.disputed_amount,
            "days_overdue": r.days_overdue,
            "status": r.status.replace("_", " "),
        }
        for r in rows
    ]
    columns = [
        ("customer", "Customer", TEXT), ("invoice_number", "Invoice", TEXT),
        ("invoice_date", "Invoice date", DATE), ("due_date", "Due date", DATE),
        ("total_amount", "Total", MONEY), ("balance", "Balance", MONEY), *extra_columns,
        ("days_overdue", "Days overdue", NUMBER), ("status", "Status", TEXT),
    ]
    return _table(columns, data, totals)


def report_outstanding(ctx: Ctx, start, end, customer_id) -> dict:
    return _invoice_report(ctx, customer_id, None)


def report_overdue(ctx: Ctx, start, end, customer_id) -> dict:
    return _invoice_report(ctx, customer_id, lambda v: v.is_overdue)


def report_disputed(ctx: Ctx, start, end, customer_id) -> dict:
    return _invoice_report(
        ctx, customer_id, lambda v: v.disputed > 0, [("disputed_amount", "Disputed", MONEY)],
        ("balance", "disputed_amount"),
    )


def report_ageing(ctx: Ctx, start, end, customer_id) -> dict:
    view, query = _open_invoices(ctx, customer_id)
    rows = ctx.db.execute(
        query.with_only_columns(
            Customer.name.label("customer"), view.bucket.label("bucket"), func.sum(view.outstanding)
        ).group_by(Customer.id, Customer.name, "bucket")
    ).all()
    by_customer: dict[str, dict] = {}
    for customer, bucket, amount in rows:
        entry = by_customer.setdefault(customer, {"customer": customer, **dict.fromkeys(BUCKETS, ZERO)})
        entry[bucket] += amount
    data = [{**e, "total": sum(e[b] for b in BUCKETS)} for e in by_customer.values()]
    data.sort(key=lambda r: r["total"], reverse=True)
    columns = [("customer", "Customer", TEXT)]
    columns += [(b, BUCKET_LABELS[b], MONEY) for b in BUCKETS]
    columns.append(("total", "Total", MONEY))
    return _table(columns, data, (*BUCKETS, "total"))


def report_missed_promises(ctx: Ctx, start, end, customer_id) -> dict:
    query = (
        select(
            Customer.name.label("customer"), Invoice.invoice_number, PaymentPromise.promised_date,
            PaymentPromise.invoice_id,
            PaymentPromise.amount, ledger.received_since(ctx).label("received"),
            User.full_name.label("employee"),
        )
        .join(Customer, Customer.id == PaymentPromise.customer_id)
        .join(Invoice, Invoice.id == PaymentPromise.invoice_id)
        .join(User, User.id == PaymentPromise.employee_id)
        .where(
            PaymentPromise.organization_id == ctx.org_id, PaymentPromise.status == "missed",
            PaymentPromise.promised_date >= start, PaymentPromise.promised_date <= end,
        )
        .order_by(PaymentPromise.promised_date)
    )
    if customer_id:
        query = query.where(PaymentPromise.customer_id == customer_id)
    data = [dict(r._mapping) for r in ctx.db.execute(query)]
    # Two promises on one invoice see the same money: total it once per invoice.
    received: dict = {}
    for row in data:
        invoice_id = row.pop("invoice_id")
        received[invoice_id] = max(received.get(invoice_id, ZERO), row["received"])
    columns = [
        ("customer", "Customer", TEXT), ("invoice_number", "Invoice", TEXT),
        ("promised_date", "Promised for", DATE), ("amount", "Promised", MONEY),
        ("received", "Received since", MONEY), ("employee", "Owner", TEXT),
    ]
    table = _table(columns, data, ("amount",))
    table["totals"]["received"] = sum(received.values(), ZERO)
    return table


def report_collections(ctx: Ctx, start, end, customer_id) -> dict:
    query = (
        select(
            Payment.received_on, Customer.name.label("customer"), Payment.method, Payment.reference,
            Payment.amount,
        )
        .join(Customer, Customer.id == Payment.customer_id)
        .where(*_received(ctx, start, end, customer_id))
        .order_by(Payment.received_on, Payment.created_at)
    )
    data = [
        {**r._mapping, "method": r.method.replace("_", " ")} for r in ctx.db.execute(query)
    ]
    columns = [
        ("received_on", "Received", DATE), ("customer", "Customer", TEXT), ("method", "Method", TEXT),
        ("reference", "Reference", TEXT), ("amount", "Amount", MONEY),
    ]
    return _table(columns, data, ("amount",))


def report_performance(ctx: Ctx, start, end, customer_id) -> dict:
    data = [{k: v for k, v in r.items() if k != "user_id"} for r in performance(ctx, start, end)]
    columns = [
        ("name", "Team member", TEXT), ("recovered", "Recovered on promises", MONEY),
        ("promises_made", "Promises", NUMBER), ("promises_kept", "Kept", NUMBER),
        ("promises_missed", "Missed", NUMBER), ("followups_done", "Follow-ups done", NUMBER),
        ("followups_open", "Follow-ups open", NUMBER), ("open_disputes", "Open disputes", NUMBER),
    ]
    return _table(columns, data, ("recovered",))


REPORTS = {
    "outstanding": report_outstanding,
    "ageing": report_ageing,
    "overdue": report_overdue,
    "disputed": report_disputed,
    "missed-promises": report_missed_promises,
    "performance": report_performance,
    "collections": report_collections,
}
