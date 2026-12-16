"""Turns an uploaded CSV into rows and parses values. No database access."""

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.core.errors import Unprocessable

COLUMNS = [
    "customer_name", "invoice_number", "invoice_date", "due_date", "total_amount", "outstanding_amount",
    "customer_gstin", "customer_phone", "customer_email", "notes",
]
REQUIRED = {"customer_name", "invoice_number", "invoice_date", "total_amount"}
# Day-first, as used in India and in Tally exports.
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d-%b-%y")
MAX_AMOUNT = Decimal("999999999999.99")


def read_rows(content: bytes, max_rows: int) -> list[dict]:
    if b"\x00" in content:
        raise Unprocessable("This is not a CSV file. In Excel, use Save As > CSV.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    try:
        reader = csv.reader(io.StringIO(text))
        header = [re.sub(r"[\s-]+", "_", h.strip().lower()) for h in next(reader, [])]
        missing = REQUIRED - set(header)
        if missing:
            raise Unprocessable(f"Missing columns: {', '.join(sorted(missing))}. Download the template.")
        rows = []
        for line, values in enumerate(reader, start=2):
            if not any(v.strip() for v in values):
                continue
            if len(rows) >= max_rows:
                raise Unprocessable(f"A file can hold at most {max_rows} rows.")
            record = {k: v.strip() for k, v in zip(header, values, strict=False) if k in COLUMNS}
            rows.append({"row": line, **record})
    except csv.Error as exc:
        raise Unprocessable("The CSV file could not be read.") from exc
    if not rows:
        raise Unprocessable("The file has no data rows.")
    return rows


def parse_date(value: str) -> date:
    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(value, fmt).date()
        except ValueError:
            continue
        if 2000 <= parsed.year <= 2100:
            return parsed
    raise ValueError("Use a date such as 31-03-2026 or 2026-03-31.")


def parse_amount(value: str, allow_zero: bool = False) -> Decimal:
    cleaned = re.sub(r"[,\s₹]|^(?:rs\.?|inr)", "", value.lower())
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("Not a valid amount.") from exc
    if not amount.is_finite() or amount > MAX_AMOUNT or amount < 0 or (amount == 0 and not allow_zero):
        raise ValueError("Amount must be a positive number.")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError("Use at most two decimal places.")
    return amount.quantize(Decimal("0.01"))
