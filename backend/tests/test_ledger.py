"""Customers, invoices, payments and adjustments. Rules: docs/architecture/SYSTEM_DESIGN.md."""

from concurrent.futures import ThreadPoolExecutor

from tests.conftest import Api, day


def pay(owner, customer, amount, allocations=(), method="bank_transfer", reference=None, **extra):
    body = {
        "customer_id": customer["id"], "amount": amount, "received_on": day(), "method": method,
        "reference": reference,
        "allocations": [{"invoice_id": i["id"], "amount": a} for i, a in allocations], **extra,
    }
    return owner.post("/payments", json=body)


def get(owner, invoice):
    return owner.ok("GET", f"/invoices/{invoice['id']}")


# --- derived state ------------------------------------------------------------------------


def test_new_overdue_invoice(owner, make_invoice):
    invoice = make_invoice("1180.50", due=-45)
    assert invoice["balance"] == "1180.50"
    assert invoice["status"] == "overdue"
    assert invoice["is_overdue"] is True
    assert invoice["days_overdue"] == 45
    assert invoice["ageing_bucket"] == "31_60"


def test_invoice_due_today_is_not_overdue(owner, make_invoice):
    invoice = make_invoice(due=0)
    assert (invoice["status"], invoice["is_overdue"], invoice["ageing_bucket"]) == ("unpaid", False, "not_due")


def test_due_date_defaults_from_customer_terms(owner, customer):
    invoice = owner.ok(
        "POST", "/invoices",
        json={"customer_id": customer["id"], "invoice_number": "T-1", "invoice_date": day(), "total_amount": "5"},
    )
    assert invoice["due_date"] == day(30)


def test_total_comes_from_line_items_with_exact_decimals(owner, customer):
    invoice = owner.ok(
        "POST", "/invoices",
        json={
            "customer_id": customer["id"], "invoice_number": "T-2", "invoice_date": day(),
            "items": [
                {"description": "Cable", "quantity": "3", "unit_price": "0.10"},
                {"description": "Switch", "quantity": "2.5", "unit_price": "99.99"},
            ],
        },
    )
    assert invoice["total_amount"] == "250.28"
    assert [i["line_total"] for i in invoice["items"]] == ["0.30", "249.98"]


def test_stated_total_that_disagrees_with_items_is_rejected(owner, customer):
    response = owner.post(
        "/invoices",
        json={
            "customer_id": customer["id"], "invoice_number": "T-3", "invoice_date": day(), "total_amount": "10",
            "items": [{"description": "x", "quantity": "1", "unit_price": "9"}],
        },
    )
    assert response.status_code == 422


def test_invoice_number_is_unique_within_a_financial_year(owner, customer):
    def create(number, on):
        return owner.post(
            "/invoices",
            json={"customer_id": customer["id"], "invoice_number": number, "invoice_date": on, "total_amount": "1"},
        ).status_code

    assert create("A/1", "2026-04-01") == 201
    assert create("a/1", "2027-03-31") == 409
    assert create("A/1", "2026-03-31") == 201  # previous financial year


def test_draft_is_excluded_from_outstanding_and_takes_no_payment(owner, customer, make_invoice):
    draft = make_invoice("500.00", draft=True)
    assert draft["status"] == "draft"
    assert owner.ok("GET", f"/customers/{customer['id']}")["outstanding"] == "0.00"
    assert pay(owner, customer, "500", [(draft, "500")]).status_code == 409
    assert owner.ok("POST", f"/invoices/{draft['id']}/issue")["status"] == "overdue"


def test_there_is_no_way_to_set_paid_directly(owner, make_invoice):
    invoice = make_invoice()
    owner.patch(f"/invoices/{invoice['id']}", json={"status": "paid", "amount_paid": "1000.00"})
    assert get(owner, invoice)["balance"] == "1000.00"


# --- payments -----------------------------------------------------------------------------


def test_partial_then_full_payment(owner, customer, make_invoice):
    invoice = make_invoice("1000.00", due=10)
    assert pay(owner, customer, "400", [(invoice, "400")], reference="U1").status_code == 201
    state = get(owner, invoice)
    assert (state["status"], state["balance"]) == ("partially_paid", "600.00")
    pay(owner, customer, "600", [(invoice, "600")], reference="U2")
    state = get(owner, invoice)
    assert (state["status"], state["balance"]) == ("paid", "0.00")
    assert len(state["payments"]) == 2


def test_one_payment_across_invoices_leaves_an_advance(owner, customer, make_invoice):
    first, second = make_invoice("300.00"), make_invoice("200.00")
    response = pay(owner, customer, "600", [(first, "300"), (second, "200")])
    payment = response.json()["data"]
    assert (payment["allocated_amount"], payment["unallocated_amount"]) == ("500.00", "100.00")
    third = make_invoice("150.00")
    owner.ok(
        "POST", f"/payments/{payment['id']}/allocations",
        json={"allocations": [{"invoice_id": third["id"], "amount": "100"}]},
    )
    assert get(owner, third)["balance"] == "50.00"
    again = owner.post(
        f"/payments/{payment['id']}/allocations",
        json={"allocations": [{"invoice_id": third["id"], "amount": "1"}]},
    )
    assert again.status_code == 422


def test_cannot_allocate_more_than_balance_or_payment(owner, customer, make_invoice):
    invoice = make_invoice("100.00")
    assert pay(owner, customer, "500", [(invoice, "100.01")]).status_code == 422
    other = make_invoice("100.00")
    assert pay(owner, customer, "150", [(invoice, "100"), (other, "100")]).status_code == 422
    assert get(owner, invoice)["balance"] == "100.00"
    assert owner.ok("GET", "/payments") == []


def test_cannot_pay_another_customers_invoice(owner, make_invoice):
    invoice = make_invoice()
    other = owner.ok("POST", "/customers", json={"name": "Verma & Sons"})
    assert pay(owner, other, "100", [(invoice, "100")]).status_code == 422


def test_same_reference_is_rejected_until_the_first_is_reversed(owner, customer):
    first = pay(owner, customer, "100", method="upi", reference="UTR-9").json()["data"]
    duplicate = pay(owner, customer, "100", method="upi", reference="utr-9")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_reference"
    owner.ok("POST", f"/payments/{first['id']}/reverse", json={"reason": "Entry error"})
    assert pay(owner, customer, "100", method="upi", reference="UTR-9").status_code == 201


def test_payment_without_reference_needs_confirmation_when_it_looks_repeated(owner, customer):
    assert pay(owner, customer, "100", method="cash").status_code == 201
    repeat = pay(owner, customer, "100", method="cash")
    assert repeat.json()["error"]["code"] == "possible_duplicate"
    assert pay(owner, customer, "100", method="cash", confirm_duplicate=True).status_code == 201


def test_retry_with_same_idempotency_key_records_once(owner, customer, make_invoice):
    invoice = make_invoice("1000.00")
    body = {
        "customer_id": customer["id"], "amount": "100", "received_on": day(), "method": "cash",
        "allocations": [{"invoice_id": invoice["id"], "amount": "100"}],
    }
    headers = {"Idempotency-Key": "abc-123"}
    first = owner.ok("POST", "/payments", json=body, headers=headers)
    second = owner.ok("POST", "/payments", json=body, headers=headers)
    assert first["id"] == second["id"]
    assert get(owner, invoice)["balance"] == "900.00"


def test_concurrent_payments_cannot_overpay(owner, customer, make_invoice):
    invoice = make_invoice("100.00")

    def attempt(n):
        return pay(owner, customer, "100", [(invoice, "100")], reference=f"R{n}").status_code

    with ThreadPoolExecutor(4) as pool:
        statuses = sorted(pool.map(attempt, range(4)))
    assert statuses == [201, 422, 422, 422]
    assert get(owner, invoice)["balance"] == "0.00"


def test_future_dated_and_zero_payments_are_rejected(owner, customer):
    assert pay(owner, customer, "0").status_code == 422
    body = {"customer_id": customer["id"], "amount": "1", "received_on": day(2), "method": "cash"}
    assert owner.post("/payments", json=body).status_code == 422
    assert pay(owner, customer, "1", method="opening_balance").status_code == 422


def test_reversal_restores_the_balance_and_keeps_the_record(owner, customer, make_invoice):
    invoice = make_invoice("800.00")
    payment = pay(owner, customer, "800", [(invoice, "800")], method="cheque", reference="000123").json()["data"]
    reversed_payment = owner.ok("POST", f"/payments/{payment['id']}/reverse", json={"reason": "Cheque bounced"})
    assert reversed_payment["reversal_reason"] == "Cheque bounced"
    assert get(owner, invoice)["balance"] == "800.00"
    again = owner.post(f"/payments/{payment['id']}/reverse", json={"reason": "again"})
    assert again.status_code == 409
    history = owner.ok("GET", f"/activity?entity_type=payment&entity_id={payment['id']}")
    assert [h["action"] for h in history] == ["reversed", "recorded"]


# --- adjustments --------------------------------------------------------------------------


def test_tds_closes_the_remaining_balance_and_can_be_reversed(owner, customer, make_invoice):
    invoice = make_invoice("1000.00")
    pay(owner, customer, "999", [(invoice, "999")])
    state = owner.ok("POST", f"/invoices/{invoice['id']}/adjustments", json={"kind": "tds", "amount": "1.00"})
    assert (state["status"], state["balance"], state["amount_adjusted"]) == ("paid", "0.00", "1.00")
    adjustment = state["adjustments"][0]
    state = owner.ok(
        "POST", f"/invoices/{invoice['id']}/adjustments/{adjustment['id']}/reverse", json={"reason": "Wrong"}
    )
    assert state["balance"] == "1.00"


def test_adjustment_cannot_exceed_balance(owner, make_invoice):
    invoice = make_invoice("10.00")
    response = owner.post(f"/invoices/{invoice['id']}/adjustments", json={"kind": "write_off", "amount": "11"})
    assert response.status_code == 422


def test_cancel_is_blocked_once_money_has_moved(owner, customer, make_invoice):
    paid, clean = make_invoice(), make_invoice()
    pay(owner, customer, "1", [(paid, "1")])
    assert owner.post(f"/invoices/{paid['id']}/cancel").status_code == 409
    assert owner.ok("POST", f"/invoices/{clean['id']}/cancel")["status"] == "cancelled"
    assert owner.patch(f"/invoices/{clean['id']}", json={"notes": "x"}).status_code == 409


def test_amount_of_a_paid_invoice_cannot_be_edited(owner, customer, make_invoice):
    invoice = make_invoice()
    pay(owner, customer, "1", [(invoice, "1")])
    assert owner.patch(f"/invoices/{invoice['id']}", json={"total_amount": "5000"}).status_code == 409
    assert owner.ok("PATCH", f"/invoices/{invoice['id']}", json={"due_date": day(5)})["due_date"] == day(5)


# --- customers, lists ---------------------------------------------------------------------


def test_customer_totals_and_safe_delete(owner, customer, make_invoice):
    make_invoice("100.00", due=-1)
    make_invoice("200.00", due=20)
    state = owner.ok("GET", f"/customers/{customer['id']}")
    assert (state["outstanding"], state["overdue"]) == ("300.00", "100.00")
    assert owner.delete(f"/customers/{customer['id']}").status_code == 409

    unused = owner.ok("POST", "/customers", json={"name": "Unused"})
    assert owner.ok("DELETE", f"/customers/{unused['id']}") == {"archived": False, "deleted": True}


def test_settled_customer_is_archived_not_deleted(owner, customer, make_invoice):
    invoice = make_invoice("100.00")
    pay(owner, customer, "100", [(invoice, "100")])
    assert owner.ok("DELETE", f"/customers/{customer['id']}") == {"archived": True, "deleted": False}
    assert owner.ok("GET", "/customers") == []
    assert len(owner.ok("GET", "/customers?archived=true")) == 1
    assert owner.ok("POST", f"/customers/{customer['id']}/restore")["archived"] is False


def test_invoice_filters_search_sort_and_pagination(owner, make_invoice):
    make_invoice("100.00", due=-5)
    make_invoice("300.00", due=5)
    make_invoice("200.00", due=15)
    assert [i["total_amount"] for i in owner.ok("GET", "/invoices?sort=-total_amount")] == [
        "300.00", "200.00", "100.00",
    ]
    assert [i["total_amount"] for i in owner.ok("GET", "/invoices?status=overdue")] == ["100.00"]
    assert len(owner.ok("GET", "/invoices?search=sharma")) == 3
    assert owner.ok("GET", "/invoices?search=%25") == []
    page = owner.get("/invoices?page=2&page_size=2").json()
    assert page["meta"] == {"page": 2, "page_size": 2, "total": 3} and len(page["data"]) == 1
    assert owner.get("/invoices?sort=password").status_code == 422


# --- permissions and tenancy --------------------------------------------------------------


def test_read_only_can_view_but_not_change(make_member, customer, make_invoice):
    invoice = make_invoice()
    reader = make_member("read_only")
    assert reader.get("/invoices").status_code == 200
    assert reader.post("/customers", json={"name": "x"}).status_code == 403
    assert reader.post(f"/invoices/{invoice['id']}/cancel").status_code == 403
    assert reader.post(f"/invoices/{invoice['id']}/adjustments", json={"kind": "tds", "amount": "1"}).status_code == 403
    assert pay(reader, customer, "1").status_code == 403


def test_sales_executive_cannot_record_payments(make_member, customer):
    assert pay(make_member("sales_executive"), customer, "1").status_code == 403


def test_other_organisations_records_are_invisible(owner, outsider, customer, make_invoice):
    invoice = make_invoice()
    payment = pay(owner, customer, "1", [(invoice, "1")]).json()["data"]
    assert outsider.ok("GET", "/customers") == []
    assert outsider.ok("GET", "/invoices") == []
    assert outsider.ok("GET", "/payments") == []
    for path in (f"/customers/{customer['id']}", f"/invoices/{invoice['id']}", f"/payments/{payment['id']}"):
        assert outsider.get(path).status_code == 404
    assert outsider.patch(f"/customers/{customer['id']}", json={"name": "x"}).status_code == 404
    assert outsider.delete(f"/customers/{customer['id']}").status_code == 404
    assert outsider.post(f"/payments/{payment['id']}/reverse", json={"reason": "x"}).status_code == 404
    theirs = outsider.ok("POST", "/customers", json={"name": "Theirs"})
    cross = {
        "customer_id": customer["id"], "invoice_number": "X", "invoice_date": day(), "total_amount": "1",
    }
    assert outsider.post("/invoices", json=cross).status_code == 404
    assert pay(outsider, theirs, "1", [(invoice, "1")]).status_code == 422
    assert Api(owner.client, owner.token).get("/invoices").status_code == 422  # header required
