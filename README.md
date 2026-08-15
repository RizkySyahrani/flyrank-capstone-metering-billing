# Usage Metering & Billing Engine

This project is a FastAPI-based billing and usage metering service for a SaaS product. It tracks tenant usage, enforces plan limits, calculates cost, and simulates Stripe webhook-driven subscription updates in test mode.

## What the app does

- Creates and reads tenants
- Records usage events with idempotency protection
- Enforces free/pro plan quotas
- Calculates usage costs for API calls and AI tokens
- Stores usage in PostgreSQL
- Processes Stripe-style webhook events to update plan state

## Tech stack

- Python 3.11+
- FastAPI
- PostgreSQL
- pgAdmin
- Docker Compose
- pytest

## Prerequisites

Before running the project, make sure you have:

- Python installed and available in your shell
- Docker Desktop or Docker Engine running
- Access to a terminal

## 1) Set up the Python environment

From the project root:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 2) Create the environment file

Create a `.env` file in the project root with values like:

```env
POSTGRES_HOST=localhost
POSTGRES_PORT=65432
POSTGRES_DB=flyrank_capstone
POSTGRES_USER=flyrank
POSTGRES_PASSWORD=flyrankpass
DATABASE_URL=postgresql://flyrank:flyrankpass@localhost:65432/flyrank_capstone
STRIPE_WEBHOOK_SECRET=whsec_test
```

> The app will automatically load this file through `python-dotenv`.

## 3) Start the database containers

This project uses PostgreSQL and pgAdmin via Docker Compose:

```bash
docker compose up -d
```

This starts:

- PostgreSQL on `localhost:65432`
- pgAdmin on `http://localhost:5050`

### pgAdmin connection details

Use pgAdmin to connect with:

- Host: `postgres` when connecting from inside the Docker network
- Host: `localhost` when connecting from your machine
- Port: `5432` inside Docker or `65432` from the host
- Database: `flyrank_capstone`
- Username: `flyrank`
- Password: `flyrankpass`

## 4) Run the FastAPI app

Start the API in development mode:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Then open:

- API docs: http://localhost:8000/docs
- Root endpoint: http://localhost:8000/

## 5) Stop the app and containers

### Stop the API server

In the terminal where Uvicorn is running, press:

```bash
Ctrl + C
```

### Stop Docker containers

```bash
docker compose stop
```

### Stop and remove containers + database volume

Use this if you want a full reset:

```bash
docker compose down -v
```

This removes the containers and deletes the persistent PostgreSQL volume.

## Example API flow

A typical usage flow is:

```bash
# Create a tenant
curl -X POST http://localhost:8000/tenants \
  -H "Content-Type: application/json" \
  -d '{"tenant_id":"tenant-a","plan_name":"free"}'

# Record usage
curl -X POST http://localhost:8000/meter/usage \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id":"tenant-a",
    "usage_type":"api_calls",
    "quantity":25,
    "idempotency_key":"idemp-1"
  }'

# View usage
curl http://localhost:8000/usage/tenant-a
```

## Relevant endpoints

- `POST /tenants`
- `GET /tenants/{tenant_id}`
- `POST /meter/usage`
- `GET /usage/{tenant_id}`
- `POST /webhooks/stripe`

## Run tests

```bash
pytest -q
```

## Notes

- The webhook route expects a `Stripe-Signature` header in the test flow.
- The app intentionally keeps the setup focused on the capstone requirements and does not include additional production deployment scaffolding.
