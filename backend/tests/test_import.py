from tests.conftest import day

HEADER = "customer_name,invoice_number,invoice_date,due_date,total_amount,outstanding_amount\n"


def preview(api, csv_text, create_customers=True, encoding="utf-8"):
    return api.post(
        "/invoices/import/preview",
        files={"file": ("invoices.csv", csv_text.encode(encoding), "text/csv")},
        data={"create_customers": str(create_customers).lower()},
    )


def test_template_downloads(owner):
    response = owner.get("/invoices/import/template")
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbfcustomer_name,invoice_number,invoice_date")


def test_preview_saves_nothing_then_commit_creates_everything(owner, customer):
    text = HEADER + (
        f'Sharma Traders,T-1,{day(-40)},{day(-10)},"1,000.00",\n'
        "New Buyer,T-2,01/04/2026,,₹2500,2500\n"
    )
    result = preview(owner, text).json()["data"]
    assert (result["total_rows"], result["valid_rows"], result["errors"]) == (2, 2, [])
    assert result["new_customers"] == ["New Buyer"]
    assert owner.ok("GET", "/invoices") == []

    done = owner.ok("POST", f"/invoices/import/{result['job_id']}/commit")
    assert done == {"created_invoices": 2, "created_customers": 1, "opening_balances": 0}
    invoices = {i["invoice_number"]: i for i in owner.ok("GET", "/invoices")}
    assert invoices["T-1"]["balance"] == "1000.00"
    assert (invoices["T-2"]["invoice_date"], invoices["T-2"]["due_date"]) == ("2026-04-01", "2026-05-01")
    assert owner.post(f"/invoices/import/{result['job_id']}/commit").status_code == 409


def test_part_paid_invoice_records_an_opening_balance_payment(owner):
    text = HEADER + f"Buyer,T-1,{day(-40)},{day(-10)},1000,250\n"
    job = preview(owner, text).json()["data"]["job_id"]
    assert owner.ok("POST", f"/invoices/import/{job}/commit")["opening_balances"] == 1
    invoice = owner.ok("GET", "/invoices")[0]
    assert (invoice["balance"], invoice["amount_paid"]) == ("250.00", "750.00")
    payment = owner.ok("GET", "/payments")[0]
    assert (payment["method"], payment["amount"]) == ("opening_balance", "750.00")


def test_row_errors_and_duplicates_are_reported(owner, make_invoice):
    make_invoice(issued=-40)
    text = HEADER + (
        f"Sharma Traders,INV-0001,{day(-40)},,100,\n"
        f"Sharma Traders,N-1,31/02/2026,,100,\n"
        f"Sharma Traders,N-2,{day()},,-5,\n"
        f"Sharma Traders,N-3,{day()},,100,101\n"
        f",N-4,{day()},,100,\n"
        f"Sharma Traders,N-5,{day()},,100,\n"
        f"Sharma Traders,n-5,{day()},,100,\n"
        f"Sharma Traders,N-6,{day()},{day(-1)},100,\n"
        f"Sharma Traders,N-7,{day()},,100.005,\n"
        f"Sharma Traders,N-8,{day()},,NaN,\n"
    )
    result = preview(owner, text).json()["data"]
    assert result["valid_rows"] == 1
    assert {(e["row"], e["field"]) for e in result["errors"]} == {
        (2, "invoice_number"), (3, "invoice_date"), (4, "total_amount"), (5, "outstanding_amount"),
        (6, "customer_name"), (8, "invoice_number"), (9, "due_date"), (10, "total_amount"),
        (11, "total_amount"),
    }


def test_unknown_customer_is_an_error_when_creation_is_off(owner):
    result = preview(owner, HEADER + f"Ghost,T-1,{day()},,10,\n", create_customers=False).json()["data"]
    assert result["valid_rows"] == 0 and result["errors"][0]["field"] == "customer_name"


def test_bad_files_are_rejected(owner):
    assert preview(owner, "a,b\n1,2\n").status_code == 422
    assert preview(owner, HEADER).status_code == 422
    binary = owner.post(
        "/invoices/import/preview", files={"file": ("x.csv", b"PK\x03\x04\x00\x00", "text/csv")}
    )
    assert binary.status_code == 422


def test_excel_windows_encoding_and_header_spacing_are_accepted(owner):
    text = f"Customer Name,Invoice Number,Invoice Date,Total Amount\nCafé Stores,T-1,{day()},10\n"
    assert preview(owner, text, encoding="cp1252").json()["data"]["valid_rows"] == 1


def test_import_is_tenant_scoped_and_permissioned(owner, outsider, make_member):
    job = preview(owner, HEADER + f"Buyer,T-1,{day()},,10,\n").json()["data"]["job_id"]
    assert outsider.post(f"/invoices/import/{job}/commit").status_code == 404
    assert preview(make_member("sales_executive"), HEADER).status_code == 403
