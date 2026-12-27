# Architecture

## Implemented system

The application is a modular monolith with synchronous SQLAlchemy sessions. FastAPI handlers validate and delegate to domain services. PostgreSQL is the production-target database; isolated automated tests use SQLite.

```mermaid
flowchart LR
  C[Client] --> API[FastAPI API v1]
  API --> Auth[Auth and membership dependencies]
  API --> S[Domain services]
  S --> DB[(PostgreSQL / SQLAlchemy)]
  S --> Audit[Transactional audit records]
  Audit --> DB
```

Modules cover users, organizations, memberships, workflow templates and execution, approvals, and audit. Routes do not own business transactions. Audit records for successful business mutations are inserted in the same SQLAlchemy transaction as the mutation.

## Tenant boundaries

Organization-owned queries join the authenticated user's membership. Organization IDs and resource IDs from clients are never sufficient by themselves. Approval requires exact match with the stage's required organization role; organization administrators do not bypass that rule. Request creators cannot approve their own requests.

## Approval lifecycle

Instances flow `DRAFT → PENDING → APPROVED`, `PENDING → REJECTED`, or `PENDING → CHANGES_REQUESTED → PENDING`. Returning for changes creates a new task attempt at the same stage and preserves the prior decision. PostgreSQL row locks and conditional pending-task updates protect decisions; constraints enforce template/stage consistency and unique task attempts.

## Production limits

This repository does not include deployment-specific TLS, secret management, rate limiting, monitoring, backup/restore, or a PostgreSQL concurrency test pipeline. These need validation for the target deployment before production use.
