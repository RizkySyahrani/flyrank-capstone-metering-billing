import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import psycopg
from psycopg.rows import dict_row

from .config import DATABASE_URL

_DB_INITIALIZED = False


def _connect_raw():
    last_error = None
    for _ in range(20):
        try:
            return psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5)
        except psycopg.OperationalError as exc:
            last_error = exc
            time.sleep(1)
    raise last_error


def _ensure_database_exists() -> None:
    parsed = urlparse(DATABASE_URL)
    db_name = parsed.path.lstrip("/")
    if not db_name:
        return

    admin_url = (
        f"postgresql://{parsed.username}:{parsed.password}@{parsed.hostname}:{parsed.port or 5432}/postgres"
    )

    for _ in range(20):
        try:
            with psycopg.connect(admin_url, connect_timeout=5) as admin_conn:
                with admin_conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
                    if cur.fetchone() is None:
                        cur.execute(f'CREATE DATABASE "{db_name}"')
            return
        except psycopg.OperationalError:
            time.sleep(1)


def get_connection():
    init_db()
    return _connect_raw()


def init_db() -> None:
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return

    _ensure_database_exists()
    conn = _connect_raw()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS plans (
                    plan_name TEXT PRIMARY KEY,
                    api_call_limit INTEGER NOT NULL,
                    ai_token_limit INTEGER NOT NULL,
                    monthly_price_cents INTEGER NOT NULL
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS tenants (
                    tenant_id TEXT PRIMARY KEY,
                    plan_name TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    FOREIGN KEY(plan_name) REFERENCES plans(plan_name)
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS subscriptions (
                    tenant_id TEXT PRIMARY KEY,
                    plan_name TEXT NOT NULL,
                    stripe_customer_id TEXT,
                    stripe_subscription_id TEXT,
                    status TEXT NOT NULL DEFAULT 'inactive',
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    FOREIGN KEY(tenant_id) REFERENCES tenants(tenant_id)
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS usage_events (
                    id SERIAL PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    usage_type TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    cost_cents INTEGER NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    token_breakdown TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE(tenant_id, idempotency_key)
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS webhook_events (
                    event_id TEXT PRIMARY KEY,
                    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )

            cur.execute(
                "INSERT INTO plans(plan_name, api_call_limit, ai_token_limit, monthly_price_cents) VALUES (%s, %s, %s, %s) ON CONFLICT (plan_name) DO NOTHING",
                ("free", 1000, 100000, 0),
            )
            cur.execute(
                "INSERT INTO plans(plan_name, api_call_limit, ai_token_limit, monthly_price_cents) VALUES (%s, %s, %s, %s) ON CONFLICT (plan_name) DO NOTHING",
                ("pro", 50000, 500000, 2000),
            )
            conn.commit()
            _DB_INITIALIZED = True
    finally:
        conn.close()


def create_tenant(tenant_id: str, plan_name: str = "free") -> Dict[str, Any]:
    cleaned_plan = plan_name.lower()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO tenants(tenant_id, plan_name)
                VALUES (%s, %s)
                ON CONFLICT (tenant_id) DO UPDATE SET plan_name = EXCLUDED.plan_name
                """,
                (tenant_id, cleaned_plan),
            )
            cur.execute(
                """
                INSERT INTO subscriptions(tenant_id, plan_name, status)
                VALUES (%s, %s, 'active')
                ON CONFLICT (tenant_id) DO UPDATE SET plan_name = EXCLUDED.plan_name, status = 'active', updated_at = NOW()
                """,
                (tenant_id, cleaned_plan),
            )
            conn.commit()
    finally:
        conn.close()
    return {"tenant_id": tenant_id, "plan_name": cleaned_plan}


def get_tenant(tenant_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT tenant_id, plan_name FROM tenants WHERE tenant_id = %s", (tenant_id,))
            row = cur.fetchone()
            if row is None:
                return None
            return {"tenant_id": row["tenant_id"], "plan_name": row["plan_name"]}
    finally:
        conn.close()


def get_plan_limits(plan_name: str) -> Dict[str, int]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT api_call_limit, ai_token_limit FROM plans WHERE plan_name = %s", (plan_name.lower(),))
            row = cur.fetchone()
            if row is None:
                return {"api_calls": 0, "ai_tokens": 0}
            return {"api_calls": row["api_call_limit"], "ai_tokens": row["ai_token_limit"]}
    finally:
        conn.close()


def get_usage_by_idempotency_key(tenant_id: str, idempotency_key: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, tenant_id, usage_type, quantity, cost_cents, idempotency_key FROM usage_events WHERE tenant_id = %s AND idempotency_key = %s",
                (tenant_id, idempotency_key),
            )
            row = cur.fetchone()
            if row is None:
                return None
            return {
                "id": row["id"],
                "tenant_id": row["tenant_id"],
                "usage_type": row["usage_type"],
                "quantity": row["quantity"],
                "cost_cents": row["cost_cents"],
                "duplicate": True,
            }
    finally:
        conn.close()


def record_usage_event(
    tenant_id: str,
    usage_type: str,
    quantity: int,
    cost_cents: int,
    idempotency_key: str,
    token_breakdown: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, tenant_id, usage_type, quantity, cost_cents FROM usage_events WHERE tenant_id = %s AND idempotency_key = %s",
                (tenant_id, idempotency_key),
            )
            row = cur.fetchone()
            if row is not None:
                return {
                    "id": row["id"],
                    "tenant_id": row["tenant_id"],
                    "usage_type": row["usage_type"],
                    "quantity": row["quantity"],
                    "cost_cents": row["cost_cents"],
                    "duplicate": True,
                }

            cur.execute(
                """
                INSERT INTO usage_events (tenant_id, usage_type, quantity, cost_cents, idempotency_key, token_breakdown)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, tenant_id, usage_type, quantity, cost_cents
                """,
                (tenant_id, usage_type, quantity, cost_cents, idempotency_key, str(token_breakdown) if token_breakdown else None),
            )
            inserted = cur.fetchone()
            conn.commit()
            return {
                "id": inserted["id"],
                "tenant_id": inserted["tenant_id"],
                "usage_type": inserted["usage_type"],
                "quantity": inserted["quantity"],
                "cost_cents": inserted["cost_cents"],
                "duplicate": False,
            }
    finally:
        conn.close()


def get_usage_total(tenant_id: str, usage_type: str) -> int:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(SUM(quantity), 0) AS total FROM usage_events WHERE tenant_id = %s AND usage_type = %s",
                (tenant_id, usage_type),
            )
            row = cur.fetchone()
            return int(row["total"] or 0)
    finally:
        conn.close()


def get_usage_snapshot(tenant_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT tenant_id, usage_type, SUM(quantity) AS total_quantity, SUM(cost_cents) AS total_cost_cents FROM usage_events WHERE tenant_id = %s GROUP BY tenant_id, usage_type ORDER BY usage_type",
                (tenant_id,),
            )
            rows = cur.fetchall()
            return [dict(row) for row in rows]
    finally:
        conn.close()


def update_subscription_plan(tenant_id: str, plan_name: str) -> None:
    cleaned_plan = plan_name.lower()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE tenants SET plan_name = %s WHERE tenant_id = %s",
                (cleaned_plan, tenant_id),
            )
            cur.execute(
                """
                INSERT INTO subscriptions(tenant_id, plan_name, status, updated_at)
                VALUES (%s, %s, 'active', NOW())
                ON CONFLICT (tenant_id) DO UPDATE
                SET plan_name = EXCLUDED.plan_name,
                    status = 'active',
                    updated_at = NOW()
                """,
                (tenant_id, cleaned_plan),
            )
            conn.commit()
    finally:
        conn.close()


def add_webhook_event(event_id: str) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO webhook_events(event_id) VALUES (%s) ON CONFLICT (event_id) DO NOTHING",
                (event_id,),
            )
            conn.commit()
    finally:
        conn.close()


def has_webhook_event(event_id: str) -> bool:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM webhook_events WHERE event_id = %s", (event_id,))
            return cur.fetchone() is not None
    finally:
        conn.close()
