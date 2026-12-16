"""The model is replaced by a scripted provider; everything around it is real."""

import json

import pytest

from tests.conftest import day

MESSAGE = (
    "We have received only 80 pieces instead of 100. "
    "Please send the remaining goods and we will clear the payment."
)


class Scripted:
    model = "scripted-test-model"

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def generate(self, system, prompt, schema):
        self.calls.append((system, prompt))
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


@pytest.fixture
def model(monkeypatch):
    def install(*replies):
        provider = Scripted(*(r if isinstance(r, str) else json.dumps(r) for r in replies))
        monkeypatch.setattr("app.modules.ai.service.get_provider", lambda: provider)
        return provider

    return install


def classification(**overrides):
    return {
        "category": "dispute", "dispute_category": "quantity_mismatch", "claimed_received_quantity": 80,
        "claimed_invoice_quantity": 100, "promised_amount": None, "promised_date": None,
        "payment_status": "blocked_by_dispute", "summary": "Short supply of 20 pieces",
        "suggested_action": "Verify delivery challan and invoice", "confidence": 0.92, **overrides,
    }


def classify(api, invoice, message=MESSAGE):
    return api.post(
        "/ai/classify-reply",
        json={"customer_id": invoice["customer_id"], "invoice_id": invoice["id"], "message": message},
    )


def test_classification_is_only_a_suggestion(owner, make_invoice, model):
    model(classification())
    invoice = make_invoice("1000.00")
    result = classify(owner, invoice).json()["data"]
    assert result["output"]["dispute_category"] == "quantity_mismatch"
    assert result["status"] == "pending" and result["low_confidence"] is False
    assert owner.ok("GET", "/disputes") == []


def test_low_confidence_is_flagged(owner, make_invoice, model):
    model(classification(confidence=0.4))
    assert classify(owner, make_invoice()).json()["data"]["low_confidence"] is True


def test_malformed_output_is_retried_then_reported(owner, make_invoice, model):
    invoice = make_invoice()
    provider = model("not json", classification())
    assert classify(owner, invoice).status_code == 201
    assert len(provider.calls) == 2
    model({"category": "dispute"})
    failed = classify(owner, invoice)
    assert failed.status_code == 502 and failed.json()["error"]["code"] == "ai_bad_response"


def test_disabled_provider_is_a_clear_error(owner, make_invoice):
    response = classify(owner, make_invoice())
    assert response.status_code == 503 and response.json()["error"]["code"] == "ai_unavailable"
    assert owner.ok("GET", "/ai/status") == {"enabled": False}


def test_confirm_applies_the_reviewed_values_once(owner, make_invoice, model):
    model(classification())
    invoice = make_invoice("1000.00")
    record = classify(owner, invoice).json()["data"]
    body = {
        "dispute": {"category": "quantity_mismatch", "disputed_amount": "200", "explanation": "Short 20"}
    }
    done = owner.ok("POST", f"/ai/classifications/{record['id']}/confirm", json=body)
    assert done["status"] == "confirmed"
    assert owner.ok("GET", "/disputes")[0]["disputed_amount"] == "200.00"
    assert owner.post(f"/ai/classifications/{record['id']}/confirm", json=body).status_code == 409


def test_confirm_can_record_a_promise(owner, make_invoice, model):
    model(classification(category="payment_promise", promised_amount="500", promised_date=day(4)))
    record = classify(owner, make_invoice("1000.00")).json()["data"]
    body = {"promise": {"amount": "500", "promised_date": day(4)}}
    owner.ok("POST", f"/ai/classifications/{record['id']}/confirm", json=body)
    assert owner.ok("GET", "/promises")[0]["status"] == "pending"


def test_promise_above_the_balance_is_warned(owner, make_invoice, model):
    model(classification(promised_amount="5000", promised_date=day(-1)))
    result = classify(owner, make_invoice("100.00")).json()["data"]
    assert len(result["warnings"]) == 2


def test_reject(owner, make_invoice, model):
    model(classification())
    record = classify(owner, make_invoice()).json()["data"]
    assert owner.ok("POST", f"/ai/classifications/{record['id']}/reject")["status"] == "rejected"


def test_draft_without_ai_uses_real_figures(owner, customer, make_invoice):
    make_invoice("1500.00", due=-3)
    draft = owner.ok("POST", "/ai/draft-message", json={"customer_id": customer["id"]})
    assert draft["source"] == "template"
    assert "1,500.00" in draft["message"] and "INV-0001" in draft["message"]


def test_draft_with_an_invented_amount_is_discarded(owner, customer, make_invoice, model):
    make_invoice("1500.00")
    model({"message": "Please pay Rs 9,999.00 for INV-0001 immediately."})
    draft = owner.ok("POST", "/ai/draft-message", json={"customer_id": customer["id"]})
    assert draft["source"] == "template" and "9,999" not in draft["message"]
    model({"message": "Dear team, INV-0001 has ₹1,500.00 pending. Kindly arrange payment."})
    assert owner.ok("POST", "/ai/draft-message", json={"customer_id": customer["id"]})["source"] == "ai"


def test_nothing_owed_means_no_draft(owner, customer):
    assert owner.post("/ai/draft-message", json={"customer_id": customer["id"]}).status_code == 422


def test_customer_summary_works_without_ai(owner, customer, make_invoice):
    make_invoice("100.00", due=-40)
    summary = owner.ok("POST", f"/ai/customers/{customer['id']}/summary")
    assert summary["source"] == "rules"
    assert "100.00" in summary["summary"] and summary["suggested_next_step"]


def test_ai_is_tenant_scoped_and_permissioned(owner, outsider, make_member, make_invoice, model):
    provider = model(classification())
    invoice = make_invoice()
    record = classify(owner, invoice).json()["data"]
    assert classify(outsider, invoice).status_code == 404
    assert outsider.post(f"/ai/classifications/{record['id']}/reject").status_code == 404
    assert outsider.post(f"/ai/customers/{invoice['customer_id']}/summary").status_code == 404
    assert classify(make_member("read_only"), invoice).status_code == 403
    assert len(provider.calls) == 1
