# Database Design

This project uses PostgreSQL to store tenant, plan, usage, and subscription data for a SaaS billing engine.

## 1) Database model overview

The database is designed around a simple billing flow:

- A tenant belongs to one plan
- A tenant can have a subscription record
- Usage events are recorded per tenant
- Each usage event is protected by an idempotency key
- Webhook events are tracked to avoid duplicate processing

## 2) Main tables

### plans

Stores the available pricing tiers.

| Column              | Type      | Description                                     |
| ------------------- | --------- | ----------------------------------------------- |
| plan_name           | TEXT (PK) | Unique plan identifier, such as `free` or `pro` |
| api_call_limit      | INTEGER   | Maximum API calls for the plan                  |
| ai_token_limit      | INTEGER   | Maximum AI token usage for the plan             |
| monthly_price_cents | INTEGER   | Monthly price in cents                          |

Example plans:

- `free`: 1,000 API calls, 100,000 tokens, $0
- `pro`: 50,000 API calls, 500,000 tokens, $20.00

### tenants

Stores each customer or account.

| Column     | Type        | Description                        |
| ---------- | ----------- | ---------------------------------- |
| tenant_id  | TEXT (PK)   | Unique tenant identifier           |
| plan_name  | TEXT        | Current plan for the tenant        |
| created_at | TIMESTAMPTZ | When the tenant record was created |

This table links each tenant to a plan through `plan_name`.

### subscriptions

Tracks subscription state and billing status.

| Column                 | Type        | Description                                  |
| ---------------------- | ----------- | -------------------------------------------- |
| tenant_id              | TEXT (PK)   | Foreign key to `tenants`                     |
| plan_name              | TEXT        | The active plan on the subscription          |
| stripe_customer_id     | TEXT        | Stripe customer reference                    |
| stripe_subscription_id | TEXT        | Stripe subscription reference                |
| status                 | TEXT        | Subscription status, such as active/inactive |
| updated_at             | TIMESTAMPTZ | When the subscription was last updated       |

This table is used to sync billing changes made through Stripe-style webhook events.

### usage_events

Stores every recorded usage action.

| Column          | Type        | Description                                |
| --------------- | ----------- | ------------------------------------------ |
| id              | SERIAL (PK) | Auto-increment record ID                   |
| tenant_id       | TEXT        | Tenant who used the resource               |
| usage_type      | TEXT        | Type of usage (`api_calls` or `ai_tokens`) |
| quantity        | INTEGER     | Amount consumed                            |
| cost_cents      | INTEGER     | Cost calculated for this usage             |
| idempotency_key | TEXT        | Prevents duplicate usage entries           |
| token_breakdown | TEXT        | Optional metadata for token consumption    |
| created_at      | TIMESTAMPTZ | Timestamp of the usage event               |

Important rule:

- `UNIQUE(tenant_id, idempotency_key)` ensures the same request is not processed twice.

### webhook_events

Stores processed webhook IDs to avoid repeated event handling.

| Column      | Type        | Description                     |
| ----------- | ----------- | ------------------------------- |
| event_id    | TEXT (PK)   | Unique webhook event identifier |
| received_at | TIMESTAMPTZ | When the event was recorded     |

This prevents duplicate Stripe webhook replay from changing the plan multiple times.

## 3) Relationship summary

```text
plans
  └──< tenants
          ├──< subscriptions
          └──< usage_events

webhook_events
  └── tracks processed Stripe events
```

## 4) Design rationale

The schema is intentionally simple and operational:

- `plans` holds static billing rules
- `tenants` represents the customer/account dimension
- `subscriptions` stores billing state and external Stripe references
- `usage_events` records consumption over time for metering and quota checking
- `webhook_events` guarantees idempotent webhook processing

This keeps the app easy to understand while still supporting billing logic, quota enforcement, and Stripe-like synchronization.

## 5) Result

This design supports the core requirements of the capstone project:

- tenant-level usage tracking
- quota enforcement by plan
- usage cost calculation
- webhook-driven plan changes
- duplicate-safe processing
