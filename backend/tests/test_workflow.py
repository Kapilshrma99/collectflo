"""Disputes, follow-ups, promises, notifications and the scheduled job."""

from datetime import date, timedelta

from tests.conftest import day

PDF = b"%PDF-1.4\n%test\n"


def dispute(api, invoice, amount="200.00", **extra):
    body = {
        "invoice_id": invoice["id"], "category": "quantity_mismatch", "disputed_amount": amount,
        "explanation": "Received 80 of 100 pieces", **extra,
    }
    return api.post("/disputes", json=body)


def promise(api, invoice, amount="100.00", on=0, **extra):
    body = {"invoice_id": invoice["id"], "amount": amount, "promised_date": day(on), **extra}
    return api.post("/promises", json=body)


def pay(owner, invoice, amount, reference):
    body = {
        "customer_id": invoice["customer_id"], "amount": amount, "received_on": day(), "method": "upi",
        "reference": reference, "allocations": [{"invoice_id": invoice["id"], "amount": amount}],
    }
    return owner.ok("POST", "/payments", json=body)


def run_job(today_offset=0):
    from app.core.db import SessionLocal
    from app.jobs import run_all

    with SessionLocal() as db:
        run_all(db, today=date.today() + timedelta(days=today_offset))


# --- disputes -----------------------------------------------------------------------------


def test_partial_dispute_leaves_the_rest_collectible(owner, customer, make_invoice):
    invoice = make_invoice("1000.00")
    assert dispute(owner, invoice).status_code == 201
    state = owner.ok("GET", f"/invoices/{invoice['id']}")
    assert (state["status"], state["disputed_amount"], state["collectible_amount"]) == (
        "disputed", "200.00", "800.00",
    )
    assert state["is_overdue"] is True
    assert owner.ok("GET", f"/customers/{customer['id']}")["disputed"] == "200.00"


def test_active_disputes_cannot_exceed_the_balance(owner, make_invoice):
    invoice = make_invoice("1000.00")
    dispute(owner, invoice, "700.00")
    assert dispute(owner, invoice, "300.01").status_code == 422
    assert dispute(owner, invoice, "300.00").status_code == 201


def test_resolving_requires_notes_and_can_apply_a_credit_note(owner, make_invoice):
    invoice = make_invoice("1000.00")
    record = dispute(owner, invoice).json()["data"]
    path = f"/disputes/{record['id']}/status"
    assert owner.post(path, json={"status": "resolved"}).status_code == 422
    done = owner.ok(
        "POST", path,
        json={"status": "resolved", "resolution_notes": "Short supply confirmed", "credit_note_amount": "200"},
    )
    assert done["status"] == "resolved" and done["resolved_at"]
    state = owner.ok("GET", f"/invoices/{invoice['id']}")
    assert (state["balance"], state["disputed_amount"], state["amount_adjusted"]) == (
        "800.00", "0.00", "200.00",
    )


def test_credit_note_on_resolution_needs_the_adjustment_right(make_member, owner, make_invoice):
    sales = make_member("sales_executive")
    record = dispute(sales, make_invoice()).json()["data"]
    path = f"/disputes/{record['id']}/status"
    refused = sales.post(path, json={"status": "resolved", "resolution_notes": "x", "credit_note_amount": "1"})
    assert refused.status_code == 403
    assert sales.post(path, json={"status": "under_investigation"}).status_code == 200


def test_assignment_notifies_and_history_is_kept(owner, make_member, make_invoice):
    sales = make_member("sales_executive")
    record = dispute(owner, make_invoice(), assigned_to=sales.user_id).json()["data"]
    assert [n["kind"] for n in sales.ok("GET", "/notifications")] == ["dispute_assigned"]
    assert sales.ok("GET", "/notifications/unread-count") == {"unread": 1}
    owner.ok("POST", f"/disputes/{record['id']}/comments", json={"body": "Checking challan"})
    detail = owner.ok("GET", f"/disputes/{record['id']}")
    assert detail["comments"][0]["body"] == "Checking challan"
    history = owner.ok("GET", f"/activity?entity_type=dispute&entity_id={record['id']}")
    assert {h["action"] for h in history} == {"opened", "commented"}


def test_cannot_assign_to_someone_outside_the_organisation(owner, outsider, make_invoice):
    assert dispute(owner, make_invoice(), assigned_to=outsider.user_id).status_code == 422


def test_evidence_upload_and_download(owner, outsider, make_invoice):
    record = dispute(owner, make_invoice()).json()["data"]
    base = f"/disputes/{record['id']}/attachments"
    saved = owner.ok("POST", base, files={"file": ("../../challan.pdf", PDF, "application/pdf")})
    assert saved["filename"] == "challan.pdf"
    download = owner.get(f"{base}/{saved['id']}")
    assert download.content == PDF
    assert "attachment" in download.headers["content-disposition"]
    assert download.headers["x-content-type-options"] == "nosniff"
    assert outsider.get(f"{base}/{saved['id']}").status_code == 404


def test_upload_type_is_judged_by_content(owner, make_invoice):
    record = dispute(owner, make_invoice()).json()["data"]
    response = owner.post(
        f"/disputes/{record['id']}/attachments",
        files={"file": ("x.pdf", b"<script>alert(1)</script>", "application/pdf")},
    )
    assert response.status_code == 422


# --- follow-ups ---------------------------------------------------------------------------


def test_followup_lifecycle_with_next_step_and_promise(owner, customer, make_invoice):
    invoice = make_invoice("500.00")
    created = owner.ok(
        "POST", "/followups",
        json={"customer_id": customer["id"], "invoice_id": invoice["id"], "due_on": day(-1), "channel": "phone"},
    )
    assert created["is_overdue"] is True and created["assigned_to"] == owner.user_id
    owner.ok(
        "POST", f"/followups/{created['id']}/complete",
        json={
            "customer_response": "Will pay Friday", "next_followup_on": day(3), "next_channel": "whatsapp",
            "promise": {"invoice_id": invoice["id"], "amount": "500", "promised_date": day(3)},
        },
    )
    statuses = sorted(f["status"] for f in owner.ok("GET", "/followups"))
    assert statuses == ["done", "open"]
    assert owner.ok("GET", "/promises")[0]["amount"] == "500.00"
    assert owner.post(f"/followups/{created['id']}/complete", json={}).status_code == 409


def test_followup_invoice_must_match_the_customer(owner, make_invoice):
    other = owner.ok("POST", "/customers", json={"name": "Other"})
    body = {"customer_id": other["id"], "invoice_id": make_invoice()["id"], "due_on": day(), "channel": "phone"}
    assert owner.post("/followups", json=body).status_code == 422


# --- promises -----------------------------------------------------------------------------


def test_promise_rules(owner, make_invoice):
    invoice = make_invoice("100.00")
    assert promise(owner, invoice, "101").status_code == 422
    assert promise(owner, invoice, on=-1).status_code == 422
    record = promise(owner, invoice).json()["data"]
    path = f"/promises/{record['id']}/status"
    assert owner.post(path, json={"status": "fulfilled"}).status_code == 409  # no money recorded
    assert owner.post(path, json={"status": "missed"}).status_code == 409  # date not passed


def test_date_passing_marks_missed_only_when_nothing_arrived(owner, make_invoice):
    unpaid, part = make_invoice("100.00"), make_invoice("100.00")
    ignored = promise(owner, unpaid).json()["data"]
    partly = promise(owner, part).json()["data"]
    pay(owner, part, "40", "P1")
    run_job(today_offset=2)
    by_id = {p["id"]: p for p in owner.ok("GET", "/promises")}
    assert by_id[ignored["id"]]["status"] == "missed"
    assert by_id[partly["id"]]["status"] == "pending"
    assert by_id[partly["id"]]["received_since_promise"] == "40.00"
    confirmed = owner.ok(
        "POST", f"/promises/{partly['id']}/status", json={"status": "partially_fulfilled"}
    )
    assert confirmed["status"] == "partially_fulfilled"


def test_job_is_idempotent_and_raises_each_notification_once(owner, customer, make_invoice):
    invoice = make_invoice("100.00")
    promise(owner, invoice)
    owner.ok(
        "POST", "/followups",
        json={"customer_id": customer["id"], "due_on": day(2), "channel": "phone"},
    )
    run_job(today_offset=2)
    run_job(today_offset=2)
    kinds = sorted(n["kind"] for n in owner.ok("GET", "/notifications"))
    assert kinds == ["followup_due", "invoices_overdue", "promise_missed"]
    first = owner.ok("GET", "/notifications")[0]
    owner.ok("POST", f"/notifications/{first['id']}/read")
    assert owner.ok("GET", "/notifications/unread-count") == {"unread": 2}
    owner.ok("POST", "/notifications/read-all")
    assert owner.ok("GET", "/notifications/unread-count") == {"unread": 0}


def test_workflow_records_are_tenant_scoped(owner, outsider, customer, make_invoice):
    invoice = make_invoice()
    d = dispute(owner, invoice).json()["data"]
    p = promise(owner, invoice).json()["data"]
    f = owner.ok("POST", "/followups", json={"customer_id": customer["id"], "due_on": day(), "channel": "phone"})
    assert outsider.ok("GET", "/disputes") == outsider.ok("GET", "/followups") == []
    assert outsider.ok("GET", "/promises") == []
    assert outsider.get(f"/disputes/{d['id']}").status_code == 404
    assert outsider.post(f"/disputes/{d['id']}/status", json={"status": "open"}).status_code == 404
    assert outsider.get(f"/followups/{f['id']}").status_code == 404
    assert outsider.post(f"/promises/{p['id']}/status", json={"status": "cancelled"}).status_code == 404
    assert dispute(outsider, invoice).status_code == 404
    assert promise(outsider, invoice).status_code == 404


def test_read_only_cannot_change_workflow(make_member, make_invoice):
    reader, invoice = make_member("read_only"), make_invoice()
    assert dispute(reader, invoice).status_code == 403
    assert promise(reader, invoice).status_code == 403
    assert reader.get("/disputes").status_code == 200
