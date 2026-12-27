# Decision 001: Modular monolith

## Status

Accepted.

## Decision

Build one deployable FastAPI application with separate business modules and shared infrastructure.

## Rationale

The initial scope is a cohesive workflow product with no evidence that independent service deployment is needed. A modular monolith keeps local development and transactions straightforward while module boundaries preserve room for future growth. Domain modules remain planned; only foundational packages exist now.
