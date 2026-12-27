# API design

All routes use `/api/v1`. Authentication uses registration, login, and bearer access tokens. Organization and workflow routes require authentication and scope access by organization membership.

Implemented areas:

- Health: `/health`, `/health/database`.
- Identity: `/auth/register`, `/auth/login`, `/auth/me`.
- Organizations: create/list and member addition.
- Templates: create/list/read/update, replace stages, activate.
- Execution: create/list/read/update drafts and submit.
- Approval: list/read tasks, approve, reject, request changes.
- Audit: list and read logs. Listing supports organization, action, entity type, start, and end filters; results are capped at 200.

Rejection and request-changes explanations are required. Approve comments are optional. The API returns generic database-health failures and does not expose infrastructure details.
