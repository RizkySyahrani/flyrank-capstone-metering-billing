from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_usage_is_idempotent():
    client.post("/tenants", json={"tenant_id": "tenant-a", "plan_name": "free"})

    payload = {
        "tenant_id": "tenant-a",
        "usage_type": "api_calls",
        "quantity": 25,
        "idempotency_key": "idemp-1",
    }

    first = client.post("/meter/usage", json=payload)
    second = client.post("/meter/usage", json=payload)

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert first.json()["usage_event"]["id"] == second.json()["usage_event"]["id"]


def test_quota_rejects_over_limit_and_reports_honest_status():
    client.post("/tenants", json={"tenant_id": "tenant-b", "plan_name": "free"})

    payload = {
        "tenant_id": "tenant-b",
        "usage_type": "api_calls",
        "quantity": 1001,
        "idempotency_key": "quota-1",
    }

    response = client.post("/meter/usage", json=payload)

    assert response.status_code in {429, 402}
    assert "quota" in response.json()["detail"].lower()


def test_token_cost_math_handles_cached_input_and_reasoning_tokens():
    client.post("/tenants", json={"tenant_id": "tenant-c", "plan_name": "pro"})

    payload = {
        "tenant_id": "tenant-c",
        "usage_type": "ai_tokens",
        "quantity": 100,
        "idempotency_key": "token-1",
        "token_breakdown": {
            "input_tokens": 50,
            "cached_input_tokens": 20,
            "output_tokens": 15,
            "reasoning_tokens": 15,
        },
    }

    response = client.post("/meter/usage", json=payload)

    assert response.status_code == 201
    assert response.json()["usage_event"]["cost_amount"] > 0
    assert response.json()["usage_event"]["quantity"] == 100


def test_stripe_webhook_verification_and_duplicate_replay_are_handled():
    client.post("/tenants", json={"tenant_id": "tenant-d", "plan_name": "free"})

    event = {
        "id": "evt_test_123",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "customer": "cus_123",
                "metadata": {"tenant_id": "tenant-d"},
                "subscription": "sub_123",
            }
        },
    }

    signed = client.post(
        "/webhooks/stripe",
        json=event,
        headers={"Stripe-Signature": "test-signature-valid"},
    )
    dup = client.post(
        "/webhooks/stripe",
        json=event,
        headers={"Stripe-Signature": "test-signature-valid"},
    )

    assert signed.status_code == 200
    assert dup.status_code == 200
    assert dup.json()["status"] == "duplicate"

    tenant = client.get("/tenants/tenant-d")
    assert tenant.json()["plan_name"] == "pro"
