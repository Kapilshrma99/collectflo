import uuid
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import func

from app.core.api import Data, Schema
from app.core.config import get_settings
from app.core.csv import csv_response
from app.core.errors import Conflict, Unprocessable
from app.core.tenancy import Ctx, get_owned, require, tenant_select
from app.models import Customer, ImportJob, Invoice, Payment
from app.modules.activity import service as activity
from app.modules.imports import parsing
from app.modules.invoices.service import financial_year
from app.modules.ledger import service as ledger

router = APIRouter(prefix="/invoices/import", tags=["imports"])


class RowError(Schema):
    row: int
    field: str
    message: str


class PreviewRow(Schema):
    row: int
    customer_name: str
    invoice_number: str
    invoice_date: str
    due_date: str
    total_amount: str
    outstanding_amount: str


class PreviewOut(Schema):
    job_id: uuid.UUID
    total_rows: int
    valid_rows: int
    errors: list[RowError]
    preview: list[PreviewRow]
    new_customers: list[str]


class CommitOut(Schema):
    created_invoices: int
    created_customers: int
    opening_balances: int


def _customers(ctx: Ctx) -> dict[str, Customer]:
    rows = ctx.db.scalars(tenant_select(ctx, Customer).where(Customer.archived_at.is_(None)))
    return {c.name.lower(): c for c in rows}


def _existing_numbers(ctx: Ctx, numbers: list[str]) -> set[tuple[int, str]]:
    rows = ctx.db.execute(
        tenant_select(ctx, Invoice)
        .with_only_columns(Invoice.financial_year, func.lower(Invoice.invoice_number))
        .where(func.lower(Invoice.invoice_number).in_(numbers))
    )
    return {tuple(r) for r in rows}


def _validate_row(record: dict, customers: dict, taken: set, seen: set, create_customers: bool):
    """Returns (clean_row, problems); exactly one of them is empty."""
    problems: list[tuple[str, str]] = []

    def parse(field, parser, **kwargs):
        try:
            return parser(record.get(field, ""), **kwargs)
        except ValueError as exc:
            problems.append((field, str(exc)))
            return None

    name, number = record.get("customer_name", ""), record.get("invoice_number", "")
    if not name or len(name) > 200:
        problems.append(("customer_name", "Customer name is required (up to 200 characters)."))
    elif name.lower() not in customers and not create_customers:
        problems.append(("customer_name", "No customer with this name exists."))
    if not number or len(number) > 64:
        problems.append(("invoice_number", "Invoice number is required (up to 64 characters)."))
    invoiced = parse("invoice_date", parsing.parse_date)
    total = parse("total_amount", parsing.parse_amount)
    due = parse("due_date", parsing.parse_date) if record.get("due_date") else None
    outstanding = total
    if record.get("outstanding_amount"):
        outstanding = parse("outstanding_amount", parsing.parse_amount, allow_zero=True)
    if total is not None and outstanding is not None and outstanding > total:
        problems.append(("outstanding_amount", "Cannot be more than the total amount."))
    if invoiced:
        if not record.get("due_date"):
            existing = customers.get(name.lower())
            due = invoiced + timedelta(days=existing.payment_terms_days if existing else 30)
        elif due and due < invoiced:
            problems.append(("due_date", "Due date is before the invoice date."))
        key = (financial_year(invoiced), number.lower())
        if number and key in taken:
            problems.append(("invoice_number", "This invoice already exists."))
        elif number and key in seen:
            problems.append(("invoice_number", "Repeated within this file."))
        seen.add(key)
    if problems:
        return None, problems
    return {
        "row": record["row"],
        "customer_name": name,
        "invoice_number": number,
        "invoice_date": invoiced.isoformat(),
        "due_date": due.isoformat(),
        "total_amount": str(total),
        "outstanding_amount": str(outstanding),
        "customer_gstin": record.get("customer_gstin", "")[:15],
        "customer_phone": record.get("customer_phone", "")[:32],
        "customer_email": record.get("customer_email", "")[:254],
        "notes": record.get("notes", "")[:4000],
    }, problems


def _validate(ctx: Ctx, raw: list[dict], create_customers: bool) -> tuple[list[dict], list[dict]]:
    customers = _customers(ctx)
    taken = _existing_numbers(ctx, [r.get("invoice_number", "").lower() for r in raw])
    seen: set[tuple[int, str]] = set()
    valid, errors = [], []
    for record in raw:
        row, problems = _validate_row(record, customers, taken, seen, create_customers)
        if row:
            valid.append(row)
        errors.extend({"row": record["row"], "field": f, "message": m} for f, m in problems)
    return valid, errors


@router.get("/template")
def template(ctx: Ctx = Depends(require("invoices:write"))):
    example = [
        "Example Traders", "INV-001", "01-04-2026", "01-05-2026", "11800.00", "5000.00", "", "9800000000",
        "", "Delete this example row",
    ]
    return csv_response("collectflow-invoices.csv", parsing.COLUMNS, [example])


@router.post("/preview", status_code=201, response_model=Data[PreviewOut])
def preview(
    file: UploadFile = File(...),
    create_customers: bool = Form(True),
    ctx: Ctx = Depends(require("invoices:write")),
):
    content = file.file.read(get_settings().max_upload_bytes + 1)
    if len(content) > get_settings().max_upload_bytes:
        raise Unprocessable("The file is too large.")
    if create_customers:
        ctx.ensure("customers:write")
    raw = parsing.read_rows(content, get_settings().import_max_rows)
    valid, errors = _validate(ctx, raw, create_customers)
    job = ImportJob(
        organization_id=ctx.org_id, filename=(file.filename or "import.csv")[:200], total_rows=len(raw),
        valid_rows=len(valid), create_customers=create_customers, rows=valid, errors=errors,
        created_by=ctx.user.id,
    )
    ctx.db.add(job)
    ctx.db.commit()
    known = _customers(ctx)
    new = {
        r["customer_name"].lower(): r["customer_name"]
        for r in valid
        if r["customer_name"].lower() not in known
    }
    return {
        "data": {
            "job_id": job.id, "total_rows": job.total_rows, "valid_rows": job.valid_rows,
            "errors": errors[:500], "preview": valid[:50], "new_customers": sorted(new.values()),
        }
    }


@router.post("/{job_id}/commit", response_model=Data[CommitOut])
def commit(job_id: uuid.UUID, ctx: Ctx = Depends(require("invoices:write"))):
    job = get_owned(ctx, ImportJob, job_id, for_update=True)
    if job.status != "previewed":
        raise Conflict("This file has already been imported.")
    if not job.rows:
        raise Unprocessable("There are no valid rows to import.")
    if job.create_customers:
        ctx.ensure("customers:write")
    if any(Decimal(r["outstanding_amount"]) < Decimal(r["total_amount"]) for r in job.rows):
        ctx.ensure("payments:write")

    taken = _existing_numbers(ctx, [r["invoice_number"].lower() for r in job.rows])
    customers = _customers(ctx)
    created_customers = opening = 0
    for row in job.rows:
        invoiced = parsing.parse_date(row["invoice_date"])
        if (financial_year(invoiced), row["invoice_number"].lower()) in taken:
            raise Conflict(
                f"Invoice {row['invoice_number']} was added since the preview. Upload the file again."
            )
        customer = customers.get(row["customer_name"].lower())
        if customer is None:
            if not job.create_customers:
                raise Conflict("A customer in this file no longer exists. Upload the file again.")
            customer = Customer(
                organization_id=ctx.org_id, name=row["customer_name"],
                gstin=row["customer_gstin"] or None, phone=row["customer_phone"] or None,
                email=row["customer_email"] or None,
            )
            ctx.db.add(customer)
            ctx.db.flush()
            customers[customer.name.lower()] = customer
            created_customers += 1
        total = Decimal(row["total_amount"])
        invoice = Invoice(
            organization_id=ctx.org_id, customer_id=customer.id, invoice_number=row["invoice_number"],
            financial_year=financial_year(invoiced), invoice_date=invoiced,
            due_date=parsing.parse_date(row["due_date"]), total_amount=total, notes=row["notes"] or None,
            created_by=ctx.user.id,
        )
        ctx.db.add(invoice)
        ctx.db.flush()
        already_paid = total - Decimal(row["outstanding_amount"])
        if already_paid > 0:
            payment = Payment(
                organization_id=ctx.org_id, customer_id=customer.id, amount=already_paid,
                received_on=min(invoiced, ctx.today()), method="opening_balance",
                notes=f"Received before import (invoice {invoice.invoice_number})", created_by=ctx.user.id,
            )
            ctx.db.add(payment)
            ctx.db.flush()
            ledger.allocate(ctx, payment, [(invoice.id, already_paid)])
            opening += 1
    job.status = "committed"
    activity.record(
        ctx, "imported", "organization", ctx.org_id, f"Imported {len(job.rows)} invoices from {job.filename}"
    )
    ctx.db.commit()
    return {
        "data": {
            "created_invoices": len(job.rows),
            "created_customers": created_customers,
            "opening_balances": opening,
        }
    }
