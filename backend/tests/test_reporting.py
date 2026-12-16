"""Dashboard and report figures must equal the underlying records."""

from tests.conftest import day


def seed(owner, make_invoice):
    old = make_invoice("1000.00", due=-100)
    recent = make_invoice("500.00", due=-5)
    future = make_invoice("300.00", due=20)
    make_invoice("999.00", draft=True)
    owner.ok(
        "POST", "/payments",
        json={
            "customer_id": old["customer_id"], "amount": "400", "received_on": day(), "method": "cash",
            "allocations": [{"invoice_id": old["id"], "amount": "400"}],
        },
    )
    owner.ok(
        "POST", "/disputes",
        json={"invoice_id": recent["id"], "category": "damaged_goods", "disputed_amount": "100",
              "explanation": "Broken"},
    )
    owner.ok("POST", "/promises", json={"invoice_id": future["id"], "amount": "300", "promised_date": day(5)})


def test_dashboard_summary(owner, make_invoice):
    seed(owner, make_invoice)
    summary = owner.ok("GET", "/dashboard/summary")
    assert summary["outstanding"] == "1400.00"
    assert summary["overdue"] == "1100.00"
    assert summary["disputed"] == "100.00"
    assert summary["promised"] == "300.00"
    assert summary["collected"] == "400.00"
    assert summary["overdue_invoices"] == 2
    assert summary["customers_with_missed_promises"] == 0


def test_dashboard_charts(owner, make_invoice):
    seed(owner, make_invoice)
    ageing = {b["bucket"]: b["amount"] for b in owner.ok("GET", "/dashboard/ageing")}
    assert ageing == {
        "not_due": "300.00", "1_30": "500.00", "31_60": "0.00", "61_90": "0.00", "90_plus": "600.00",
    }
    months = owner.ok("GET", "/dashboard/collections?months=6")
    assert len(months) == 6 and months[-1]["amount"] == "400.00"
    assert owner.ok("GET", "/dashboard/disputes") == [
        {"category": "damaged_goods", "count": 1, "amount": "100.00"}
    ]
    me = owner.ok("GET", "/dashboard/performance")[0]
    assert (me["promises_made"], me["open_disputes"]) == (1, 0)


def test_reports_match_and_export(owner, customer, make_invoice):
    seed(owner, make_invoice)
    totals = {
        "outstanding": ("balance", "1400.00"),
        "overdue": ("balance", "1100.00"),
        "disputed": ("disputed_amount", "100.00"),
        "ageing": ("total", "1400.00"),
        "collections": ("amount", "400.00"),
    }
    for name, (column, expected) in totals.items():
        report = owner.ok("GET", f"/reports/{name}")
        assert report["totals"][column] == expected, name
        assert {column} <= {c["key"] for c in report["columns"]}
    for name in ("missed-promises", "performance"):
        owner.ok("GET", f"/reports/{name}")
    export = owner.get("/reports/outstanding.csv")
    assert export.status_code == 200 and "text/csv" in export.headers["content-type"]
    assert "INV-0001" in export.text and "INV-0004" not in export.text


def test_export_neutralises_spreadsheet_formulas(owner):
    customer = owner.ok("POST", "/customers", json={"name": "=HYPERLINK(1)"})
    owner.ok(
        "POST", "/invoices",
        json={"customer_id": customer["id"], "invoice_number": "@x", "invoice_date": day(), "total_amount": "1"},
    )
    text = owner.get("/reports/outstanding.csv").text
    assert "'=HYPERLINK(1)" in text and "'@x" in text


def test_reports_are_scoped_and_export_needs_permission(owner, outsider, make_member, make_invoice):
    seed(owner, make_invoice)
    assert outsider.ok("GET", "/reports/outstanding")["rows"] == []
    assert outsider.ok("GET", "/dashboard/summary")["outstanding"] == "0.00"
    reader = make_member("read_only")
    assert reader.get("/reports/outstanding").status_code == 200
    assert reader.get("/reports/outstanding.csv").status_code == 403
    assert owner.get("/reports/nonsense").status_code == 404
