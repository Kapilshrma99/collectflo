"""Regression tests for the independent review. The id in each name is the finding."""

import pytest

from tests.conftest import PASSWORD, Api, day, register
from tests.test_workflow import dispute, pay, promise, run_job


@pytest.fixture
def mail(monkeypatch):
    sent = []
    monkeypatch.setattr("app.core.email.send_email", lambda to, subject, body: sent.append((to, body)))
    return sent


def invite(api, email, role="read_only"):
    return api.post("/users/invitations", json={"email": email, "full_name": "Invited", "role": role})


def token_in(text):
    return text.split("token=")[1].split()[0]


def accept(client, token, password=PASSWORD):
    client.cookies.clear()
    return client.post("/api/v1/auth/accept-invitation", json={"token": token, "password": password})


def test_h1_admin_cannot_take_over_a_pending_owner(owner, make_member):
    admin = make_member("admin")
    assert invite(owner, "cofounder@alpha.example.com", "owner").status_code == 201
    assert invite(admin, "cofounder@alpha.example.com", "read_only").status_code == 403


def test_h2_existing_account_joins_only_through_the_emailed_link(client, owner, mail):
    squatter = register(client, "accounts@supplier.example.com")
    response = invite(owner, squatter.email, "admin")
    assert response.status_code == 201
    data = response.json()["data"]
    assert (data["invite_url"], data["pending"], data["full_name"]) == (None, True, "Invited")
    intruder = Api(client, squatter.token, owner.org_id)
    assert intruder.get("/customers").status_code == 403
    assert intruder.ok("GET", "/auth/me")["memberships"] == []

    # The real mailbox owner follows the emailed link and takes the account back.
    joined = accept(client, token_in(mail[-1][1]), "the-real-owners-password")
    assert joined.status_code == 200
    real = Api(client, joined.json()["data"]["access_token"], owner.org_id)
    assert real.get("/customers").status_code == 200
    assert intruder.get("/customers").status_code == 401


def test_h2_pre_claimed_via_another_organisation(client, owner, outsider, mail):
    link = invite(outsider, "victim@example.com").json()["data"]["invite_url"]
    squat = accept(client, token_in(link)).json()["data"]["access_token"]
    assert invite(owner, "victim@example.com").json()["data"]["invite_url"] is None
    assert Api(client, squat, owner.org_id).get("/customers").status_code == 403


def test_pending_member_cannot_be_given_work(owner, make_invoice):
    pending = invite(owner, "new@alpha.example.com", "sales_executive").json()["data"]
    assert dispute(owner, make_invoice(), assigned_to=pending["user_id"]).status_code == 422


def test_h3_credit_note_cannot_be_repeated_or_exceed_the_dispute(owner, make_invoice):
    invoice = make_invoice("1000.00")
    record = dispute(owner, invoice).json()["data"]
    path = f"/disputes/{record['id']}/status"
    body = {"status": "resolved", "resolution_notes": "ok", "credit_note_amount": "200"}
    too_much = owner.post(path, json={**body, "credit_note_amount": "201"})
    assert too_much.status_code == 422
    assert owner.post(path, json=body).status_code == 200
    assert owner.post(path, json=body).status_code == 409
    owner.ok("POST", path, json={"status": "open"})
    assert owner.post(path, json=body).status_code == 409
    assert owner.ok("GET", f"/invoices/{invoice['id']}")["balance"] == "800.00"


def test_m1_drafts_and_summaries_cover_every_open_invoice(owner, customer, make_invoice):
    for _ in range(25):
        make_invoice("100.00")
    draft = owner.ok("POST", "/ai/draft-message", json={"customer_id": customer["id"]})["message"]
    assert "2,500.00" in draft and "5 more" in draft
    summary = owner.ok("POST", f"/ai/customers/{customer['id']}/summary")["summary"]
    assert "2,500.00" in summary and "25 invoices" in summary


def test_m2_report_totals_include_truncated_rows(owner, make_invoice, monkeypatch):
    monkeypatch.setattr("app.modules.reports.service.MAX_ROWS", 3)
    for _ in range(5):
        make_invoice("100.00")
    report = owner.ok("GET", "/reports/outstanding")
    assert (report["totals"]["balance"], len(report["rows"]), report["truncated"]) == ("500.00", 3, True)
    assert owner.get("/reports/outstanding.csv").text.count("INV-") == 5


def test_m3_dispute_breakdown_never_exceeds_the_balance(owner, make_invoice):
    invoice = make_invoice("1000.00")
    dispute(owner, invoice, "600.00")
    dispute(owner, invoice, "400.00", category="damaged_goods")
    pay(owner, invoice, "600", "M3")
    parts = owner.ok("GET", "/dashboard/disputes")
    assert {p["category"]: p["amount"] for p in parts} == {
        "quantity_mismatch": "240.00", "damaged_goods": "160.00",
    }


def test_m4_dispute_cannot_be_reopened_on_a_cancelled_invoice(owner, make_invoice):
    invoice = make_invoice()
    record = dispute(owner, invoice).json()["data"]
    path = f"/disputes/{record['id']}/status"
    owner.ok("POST", path, json={"status": "rejected", "resolution_notes": "x"})
    owner.ok("POST", f"/invoices/{invoice['id']}/cancel")
    assert owner.post(path, json={"status": "open"}).status_code == 422


def test_m5_promises_follow_what_is_still_owed(owner, make_invoice):
    cancelled, settled, stacked = make_invoice("1000.00"), make_invoice("1000.00"), make_invoice("1000.00")
    promise(owner, cancelled, "1000")
    owner.ok("POST", f"/invoices/{cancelled['id']}/cancel")
    promise(owner, settled, "1000")
    owner.ok("POST", f"/invoices/{settled['id']}/adjustments", json={"kind": "write_off", "amount": "1000"})
    promise(owner, stacked, "1000")
    promise(owner, stacked, "1000")
    assert owner.ok("GET", "/dashboard/summary")["promised"] == "1000.00"
    run_job(today_offset=2)
    statuses = {
        (p["invoice_id"], p["status"]) for p in owner.ok("GET", "/promises")
    }
    assert (cancelled["id"], "cancelled") in statuses
    assert (settled["id"], "cancelled") in statuses
    assert owner.ok("GET", "/dashboard/summary")["customers_with_missed_promises"] == 1  # stacked only


def test_m6_the_same_money_is_recovered_once(owner, make_invoice):
    invoice = make_invoice("1000.00")
    first = promise(owner, invoice, "1000").json()["data"]
    second = promise(owner, invoice, "1000").json()["data"]
    pay(owner, invoice, "1000", "M6")
    for record in (first, second):
        owner.ok("POST", f"/promises/{record['id']}/status", json={"status": "fulfilled"})
    assert owner.ok("GET", "/dashboard/performance")[0]["recovered"] == "1000.00"


def test_l1_blank_idempotency_key_is_ignored(owner, customer):
    for reference in ("L1", "L2"):
        body = {
            "customer_id": customer["id"], "amount": "1", "received_on": day(), "method": "upi",
            "reference": reference,
        }
        assert owner.post("/payments", json=body, headers={"Idempotency-Key": ""}).status_code == 201


def test_l2_an_earlier_advance_applied_after_a_promise_counts(owner, customer, make_invoice):
    advance = owner.ok(
        "POST", "/payments",
        json={"customer_id": customer["id"], "amount": "100", "received_on": day(-3), "method": "cash"},
    )
    invoice = make_invoice("100.00")
    promise(owner, invoice)
    owner.ok(
        "POST", f"/payments/{advance['id']}/allocations",
        json={"allocations": [{"invoice_id": invoice["id"], "amount": "100"}]},
    )
    assert owner.ok("GET", "/promises")[0]["received_since_promise"] == "100.00"


def test_l5_password_change_voids_outstanding_links(client, owner, mail):
    client.post("/api/v1/auth/forgot-password", json={"email": owner.email})
    token = token_in(mail[-1][1])
    owner.ok(
        "POST", "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "another-good-password-2"},
    )
    reset = client.post("/api/v1/auth/reset-password", json={"token": token, "password": PASSWORD})
    assert reset.status_code == 400


def test_l6_bare_figures_count_as_amounts():
    from decimal import Decimal

    from app.modules.ai.service import _invents_amounts

    allowed = {Decimal("1500.00")}
    assert _invents_amounts("Please pay 500000 today", allowed)
    assert not _invents_amounts("INV-0001 of 14 Dec 2026: ₹1,500.00 due within 7 days", allowed)


def confirm(owner, record):
    owner.ok("POST", f"/promises/{record['id']}/status", json={"status": "fulfilled"})


def test_n1_two_promises_paid_in_turn_are_both_recovered(owner, make_invoice):
    invoice = make_invoice("1000.00")
    first = promise(owner, invoice, "500").json()["data"]
    pay(owner, invoice, "500", "N1a")
    confirm(owner, first)
    from sqlalchemy import text

    from app.core.db import engine

    # Age the first promise and its payment so the second promise cannot see that money.
    with engine.begin() as conn:
        for table in ("payment_promises", "payments", "payment_allocations"):
            conn.execute(text(f"UPDATE {table} SET created_at = created_at - interval '5 days'"))
        conn.execute(text("UPDATE payments SET received_on = received_on - 5"))
    second = promise(owner, invoice, "500").json()["data"]
    pay(owner, invoice, "500", "N1b")
    confirm(owner, second)
    assert owner.ok("GET", "/dashboard/performance?from=2000-01-01")[0]["recovered"] == "1000.00"


def test_n3_missed_report_received_total_takes_the_largest_per_invoice(owner, make_invoice):
    from sqlalchemy import text

    from app.core.db import engine

    invoice = make_invoice("1000.00")
    promise(owner, invoice, "500")
    pay(owner, invoice, "500", "N3")
    promise(owner, invoice, "500", on=1)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE payments SET created_at = created_at - interval '5 days'"
                 ", received_on = received_on - 1")
        )
        conn.execute(text("UPDATE payment_allocations SET created_at = created_at - interval '5 days'"))
        conn.execute(
            text("UPDATE payment_promises SET created_at = created_at - interval '3 days'"
                 " WHERE promised_date = :today"),
            {"today": day()}
        )
        conn.execute(text("UPDATE payment_promises SET status = 'missed'"))
    report = owner.ok("GET", f"/reports/missed-promises?to={day(5)}")
    assert sorted(r["received"] for r in report["rows"]) == ["0.00", "500.00"]
    assert report["totals"]["received"] == "500.00"


def test_n6_invoice_numbers_and_counts_are_not_amounts():
    from decimal import Decimal

    from app.modules.ai.service import _invents_amounts

    allowed = {Decimal("1500.00")}
    assert not _invents_amounts("Invoice 4521: ₹1,500.00 is 120 days overdue", allowed, {"4521"})
    assert not _invents_amounts("Due 14 December 2026: ₹1,500.00", allowed, set())
    assert _invents_amounts("Please pay 2000 today", allowed, set())


def test_invitations_are_rate_limited(owner):
    statuses = [invite(owner, f"p{n}@alpha.example.com").status_code for n in range(31)]
    assert statuses[:30] == [201] * 30 and statuses[30] == 429
