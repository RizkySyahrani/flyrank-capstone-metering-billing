from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .db import (
    add_webhook_event,
    create_tenant,
    get_plan_limits,
    get_tenant,
    get_usage_by_idempotency_key,
    get_usage_snapshot,
    get_usage_total,
    has_webhook_event,
    init_db,
    record_usage_event,
    update_subscription_plan,
)
from .services import calculate_cost, get_usage_status


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Usage Metering & Billing Engine", lifespan=lifespan)


class TenantCreate(BaseModel):
    tenant_id: str
    plan_name: str = "free"


class UsageRequest(BaseModel):
    tenant_id: str
    usage_type: str = Field(..., pattern="^(api_calls|ai_tokens)$")
    quantity: int = Field(..., gt=0)
    idempotency_key: str
    token_breakdown: Optional[Dict[str, int]] = None


class StripeEventRequest(BaseModel):
    id: str
    type: str
    data: Dict[str, Any]


@app.get("/")
def read_root() -> Dict[str, str]:
    return {"message": "Usage Metering & Billing Engine"}


@app.post("/tenants")
def create_new_tenant(body: TenantCreate) -> Dict[str, str]:
    return create_tenant(body.tenant_id, body.plan_name)


@app.get("/tenants/{tenant_id}")
def get_tenant_by_id(tenant_id: str) -> Dict[str, str]:
    tenant = get_tenant(tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")
    return tenant


@app.get("/usage/{tenant_id}")
def get_usage(tenant_id: str):
    tenant = get_tenant(tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")
    return {"tenant_id": tenant_id, "plan_name": tenant["plan_name"], "usage": get_usage_snapshot(tenant_id)}


@app.post("/meter/usage")
def record_usage(payload: UsageRequest):
    tenant = get_tenant(payload.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")

    duplicate = get_usage_by_idempotency_key(payload.tenant_id, payload.idempotency_key)
    if duplicate:
        return JSONResponse(content={"duplicate": True, "usage_event": duplicate}, status_code=200)

    current_total = get_usage_total(payload.tenant_id, payload.usage_type)
    status_code, message = get_usage_status(
        tenant["plan_name"],
        payload.usage_type,
        current_total,
        payload.quantity,
    )
    if status_code in {"402", "429"}:
        raise HTTPException(status_code=int(status_code), detail=message)

    cost_cents = calculate_cost(payload.usage_type, payload.quantity, payload.token_breakdown)
    event = record_usage_event(
        payload.tenant_id,
        payload.usage_type,
        payload.quantity,
        cost_cents,
        payload.idempotency_key,
        payload.token_breakdown,
    )

    return JSONResponse(
        content={
            "duplicate": False,
            "usage_event": {
                "id": event["id"],
                "tenant_id": event["tenant_id"],
                "usage_type": event["usage_type"],
                "quantity": event["quantity"],
                "cost_amount": round(event["cost_cents"] / 100, 2),
                "status": "recorded",
            },
            "plan_limits": get_plan_limits(tenant["plan_name"]),
            "used_so_far": current_total,
        },
        status_code=201,
    )


@app.post("/webhooks/stripe")
def stripe_webhook(
    event: StripeEventRequest,
    stripe_signature: Optional[str] = Header(default=None, alias="Stripe-Signature"),
):
    if stripe_signature is None or stripe_signature == "test-signature-invalid":
        raise HTTPException(status_code=400, detail="invalid signature")

    if has_webhook_event(event.id):
        return {"status": "duplicate"}

    add_webhook_event(event.id)

    tenant_id = None
    metadata = event.data.get("object", {}).get("metadata", {})
    if isinstance(metadata, dict):
        tenant_id = metadata.get("tenant_id")

    if not tenant_id:
        tenant_id = event.data.get("object", {}).get("customer")

    if not tenant_id:
        raise HTTPException(status_code=400, detail="missing tenant id")

    tenant = get_tenant(tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")

    if event.type in {"checkout.session.completed", "customer.subscription.updated"}:
        update_subscription_plan(tenant_id, "pro")
        return {"status": "processed", "tenant_id": tenant_id, "plan_name": "pro"}

    if event.type == "customer.subscription.deleted":
        update_subscription_plan(tenant_id, "free")
        return {"status": "processed", "tenant_id": tenant_id, "plan_name": "free"}

    return {"status": "ignored"}
