import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query

from app.core.api import BusinessDate, Data, MoneyOut, Schema
from app.core.csv import csv_response
from app.core.errors import NotFound, Unprocessable
from app.core.tenancy import Ctx, require
from app.modules.reports import service

dashboard = APIRouter(prefix="/dashboard", tags=["dashboard"])
reports = APIRouter(prefix="/reports", tags=["reports"])


class SummaryOut(Schema):
    outstanding: MoneyOut
    overdue: MoneyOut
    disputed: MoneyOut
    promised: MoneyOut
    collected: MoneyOut
    overdue_invoices: int
    customers_with_missed_promises: int
    overdue_followups: int
    period_from: date
    period_to: date


class BucketOut(Schema):
    bucket: str
    amount: MoneyOut
    count: int


class MonthOut(Schema):
    month: str
    amount: MoneyOut


class CategoryOut(Schema):
    category: str
    count: int
    amount: MoneyOut


class PerformanceOut(Schema):
    user_id: uuid.UUID
    name: str
    recovered: MoneyOut
    promises_made: int
    promises_kept: int
    promises_missed: int
    followups_done: int
    followups_open: int
    open_disputes: int


class Period:
    """Defaults to the current calendar month in the organisation's timezone."""

    def __init__(
        self,
        date_from: BusinessDate | None = Query(None, alias="from"),
        date_to: BusinessDate | None = Query(None, alias="to"),
    ):
        self.date_from, self.date_to = date_from, date_to

    def resolve(self, ctx: Ctx, default_start: date | None = None) -> tuple[date, date]:
        end = self.date_to or ctx.today()
        start = self.date_from or default_start or service.month_start(end)
        if start > end:
            raise Unprocessable("The start date is after the end date.")
        return start, end


@dashboard.get("/summary", response_model=Data[SummaryOut])
def summary(
    customer_id: uuid.UUID | None = None,
    period: Period = Depends(),
    ctx: Ctx = Depends(require("reports:read")),
):
    return {"data": service.summary(ctx, *period.resolve(ctx), customer_id)}


@dashboard.get("/ageing", response_model=Data[list[BucketOut]])
def ageing(customer_id: uuid.UUID | None = None, ctx: Ctx = Depends(require("reports:read"))):
    return {"data": service.ageing(ctx, customer_id)}


@dashboard.get("/collections", response_model=Data[list[MonthOut]])
def collections(
    months: int = Query(6, ge=1, le=24),
    customer_id: uuid.UUID | None = None,
    ctx: Ctx = Depends(require("reports:read")),
):
    return {"data": service.monthly_collections(ctx, months, customer_id)}


@dashboard.get("/disputes", response_model=Data[list[CategoryOut]])
def disputes(customer_id: uuid.UUID | None = None, ctx: Ctx = Depends(require("reports:read"))):
    return {"data": service.dispute_breakdown(ctx, customer_id)}


@dashboard.get("/performance", response_model=Data[list[PerformanceOut]])
def performance(period: Period = Depends(), ctx: Ctx = Depends(require("reports:read"))):
    return {"data": service.performance(ctx, *period.resolve(ctx))}


def _run(ctx: Ctx, name: str, period: Period, customer_id: uuid.UUID | None) -> dict:
    builder = service.REPORTS.get(name)
    if not builder:
        raise NotFound("Unknown report.")
    # Reports with a date range default to the Indian financial year to date.
    today = ctx.today()
    year_start = date(today.year if today.month >= 4 else today.year - 1, 4, 1)
    start, end = period.resolve(ctx, default_start=year_start)
    return builder(ctx, start, end, customer_id)


def _text(value):
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    return value.isoformat() if isinstance(value, date) else value


@reports.get("/{name}.csv")
def export(
    name: str,
    customer_id: uuid.UUID | None = None,
    period: Period = Depends(),
    ctx: Ctx = Depends(require("reports:export")),
):
    table = _run(ctx, name, period, customer_id)
    keys = [c["key"] for c in table["columns"]]
    rows = [[_text(row[k]) for k in keys] for row in table["rows"]]
    return csv_response(f"collectflow-{name}.csv", [c["label"] for c in table["columns"]], rows)


@reports.get("/{name}")
def report(
    name: str,
    customer_id: uuid.UUID | None = None,
    period: Period = Depends(),
    ctx: Ctx = Depends(require("reports:read")),
):
    table = _run(ctx, name, period, customer_id)
    return {
        "data": {
            "columns": table["columns"],
            # Totals cover every row; only the on-screen list is cut short.
            "rows": [{k: _text(v) for k, v in row.items()} for row in table["rows"][: service.MAX_ROWS]],
            "truncated": len(table["rows"]) > service.MAX_ROWS,
            "totals": {k: _text(v) for k, v in table["totals"].items()},
        }
    }
