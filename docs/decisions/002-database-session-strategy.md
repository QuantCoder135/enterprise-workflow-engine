# Decision 002: Synchronous database sessions

## Status

Accepted.

## Decision

Use synchronous SQLAlchemy 2.x sessions and synchronous route handlers for database work.

## Rationale

This MVP prioritizes clear transaction boundaries and simple operational behavior. The request dependency owns session creation and closure; services added later will participate in explicit session transactions. Async database access can be reconsidered if measured workload requirements justify its added complexity.
