# Build Log

## 1. Project Overview

This capstone project focuses on building a usage metering and billing engine for a SaaS platform. The application tracks tenant consumption, enforces plan limits, calculates usage costs, and simulates Stripe-style subscription updates using a PostgreSQL database and a FastAPI backend.

The primary objective was to develop a working billing workflow that demonstrates how metering, quota enforcement, and billing synchronization can be implemented in a simple but realistic system.

## 2. Project Milestones

### Milestone 1: Initial project setup

Date: Week 1

- Created the project structure and Python environment
- Initialized the FastAPI application and backend package layout
- Installed required dependencies for the app and tests
- Configured Docker Compose for PostgreSQL and pgAdmin
- Set up environment variables for local development

### Milestone 2: Database design and schema development

Date: Week 1 - Week 2

- Designed the core database tables for plans, tenants, subscriptions, usage events, and webhook events
- Implemented the schema creation logic in the database layer
- Added default data for `free` and `pro` plans
- Established unique constraints and foreign key relationships to maintain data integrity
- Added support for idempotent usage tracking and duplicate webhook prevention

### Milestone 3: Core metering and billing logic

Date: Week 2

- Implemented tenant creation and lookup endpoints
- Added usage event recording with idempotency protection
- Enforced plan quota checks before accepting usage requests
- Calculated cost for API calls and AI token consumption
- Stored usage data in a way that supports auditing, duplicate detection, and future reporting

### Milestone 4: Stripe-style webhook integration

Date: Week 2 - Week 3

- Implemented webhook endpoint handling for subscription-related events
- Added logic to validate processing of duplicate webhook IDs
- Synced tenant plan state based on received events such as checkout completion and subscription updates
- Ensured that a tenant can move between `free` and `pro` plans through webhook-driven updates

### Milestone 5: Testing and verification

Date: Week 3

- Added tests for idempotent usage processing
- Added tests for quota rejection and proper HTTP response behavior
- Added tests for AI token cost calculation
- Added tests for Stripe webhook verification and duplicate replay handling
- Executed the validation suite to confirm the main billing behavior works as expected

## 3. Technical Decisions and Rationale

### Use of PostgreSQL

PostgreSQL was chosen because the system requires persistent data storage for tenant records, plan definitions, usage history, and billing metadata. It also supports relational modeling that fits the billing design cleanly.

### Use of FastAPI

FastAPI was selected because it provides a fast way to expose REST endpoints, validate request payloads, and integrate cleanly with Python-based backend logic.

### Use of Docker Compose

Docker Compose was used to provide a local development environment for PostgreSQL and pgAdmin, making the project easier to run and inspect without extra manual setup.

### Idempotency as a core requirement

One of the key concerns in billing systems is preventing duplicate charges or repeated usage entries. The system therefore uses an idempotency key on usage events so repeated requests with the same key do not create duplicate billable records.

### Webhook deduplication

Stripe-style events can be replayed or retried. To avoid processing the same event multiple times, the app records webhook IDs and ignores duplicates.

## 4. Challenges Encountered

During implementation, several important technical considerations emerged:

- Ensuring usage requests do not incorrectly double count when identical requests are retried
- Maintaining correct plan limits while validating usage across different usage types
- Distinguishing between usage events and subscription events so the billing logic stays predictable
- Handling webhook duplicates without creating inconsistent plan state
- Keeping the implementation simple enough for a capstone project while still reflecting realistic SaaS billing patterns

## 5. Build Notes and Observations

- Usage is tracked per tenant and per usage type, allowing the system to enforce quota rules accurately.
- Each usage event stores the quantity and calculated cost, which supports auditing and reporting.
- The plan table acts as the core reference for quota rules and price values.
- The subscription table tracks current plan state and external billing references.
- The webhook table functions as a replay protection layer for subscription synchronization.

## 6. Completed Status

The project has reached the core implementation and validation stage. The following are complete:

- database schema and plan setup
- tenant creation and retrieval
- usage recording and quota enforcement
- cost calculation for usage events
- Stripe-like webhook processing
- duplicate protection for usage and webhook events
- automated test coverage for the primary workflows

## 7. Future Enhancements

The current version is a solid capstone implementation, but a production-ready system would benefit from the following additions:

- richer billing reports and monthly summaries
- API authentication and access control
- stronger webhook signature and security validation
- monitoring and logging for operational visibility
- better admin interfaces for tenant and billing management
- scheduling and recurring invoice generation logic

## 8. Final Summary

This project demonstrates a practical SaaS billing model in a compact, readable implementation. It covers the central concerns of metering, quota enforcement, billable usage accounting, and subscription updates while maintaining strong attention to idempotency and data integrity. The current build is complete enough to validate the main Flyrank capstone requirements and provides a strong foundation for future extension.
