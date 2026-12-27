# Enterprise Workflow Engine

A backend API for organizations to define approval workflows, submit requests, route them through ordered approval stages, and retain a record of important business events. The project is a synchronous Python modular monolith built with FastAPI, SQLAlchemy, and PostgreSQL.

## Live deployment

- API base: [enterprise-workflow-engine.onrender.com](https://enterprise-workflow-engine.onrender.com)
- Interactive Swagger UI: [enterprise-workflow-engine.onrender.com/docs](https://enterprise-workflow-engine.onrender.com/docs)
- Health: [`/api/v1/health`](https://enterprise-workflow-engine.onrender.com/api/v1/health)
- Database health: [`/api/v1/health/database`](https://enterprise-workflow-engine.onrender.com/api/v1/health/database)

The deployed service uses Render and Neon PostgreSQL. The hosting free tier may spin down after inactivity, so the first request after idle time can take longer while the service wakes. These links describe the configured deployment; availability can change independently of this repository.

## What it does

Organizations can create workflow templates with ordered stages, then create requests from active templates. Requests are submitted to role-based approval tasks. Approvers can approve, reject, or return requests for changes. A returned request can be revised and resubmitted at the same stage while earlier task decisions are preserved.

The API also provides user registration and JWT login, organization membership management, tenant-scoped resource access, and read-only audit log queries.

### Implemented workflow lifecycle

```mermaid
stateDiagram-v2
    [*] --> DRAFT: create request from active template
    DRAFT --> PENDING: submit / create first approval task
    PENDING --> PENDING: approve / create next-stage task
    PENDING --> APPROVED: approve final stage
    PENDING --> REJECTED: reject with reason
    PENDING --> CHANGES_REQUESTED: return with explanation
    CHANGES_REQUESTED --> PENDING: requester revises and resubmits
```

Instances cannot be edited after submission unless an approver returns them for changes. Rejected and completed instances cannot be resubmitted. Approval decisions require the stage's exact organization role; OWNER and ADMIN do not bypass that requirement, and request creators cannot approve their own requests.

## Architecture

The app is a modular monolith. FastAPI route handlers validate HTTP input and delegate business operations to services. Synchronous SQLAlchemy sessions keep request transactions explicit. PostgreSQL is the deployed database; the normal test suite uses an isolated SQLite database.

```mermaid
flowchart LR
    Client --> API[FastAPI /api/v1]
    API --> Auth[JWT authentication]
    API --> Routes[Domain routers]
    Routes --> Services[Business services]
    Services --> Membership[Membership-scoped authorization]
    Services --> DB[(PostgreSQL via SQLAlchemy)]
    Services --> Audit[Audit records in business transactions]
    Audit --> DB
```

### Repository layout

```text
app/
  api/v1/                 Shared versioned API routes and health checks
  core/                   Settings, security, database and request context
  modules/
    auth/                 Registration, login and authenticated-user dependency
    users/                User persistence and registration service
    organizations/        Organization endpoints and services
    memberships/          Organization roles and membership persistence
    workflows/            Templates, stages, instances, tasks and approval services
    audit/                Transactional event recording and scoped read API
  main.py                 FastAPI application and request correlation middleware
alembic/                  Migration environment and schema revisions
tests/                    Isolated SQLite API tests
tests_postgres/           Guarded PostgreSQL concurrency/integrity tests
docs/                     Architecture, API, schema and security notes
```

## Technology stack

- Python 3.12+
- FastAPI and Pydantic v2 / Pydantic Settings
- PostgreSQL with SQLAlchemy 2.x synchronous sessions and psycopg 3
- Alembic migrations
- Argon2 password hashing and PyJWT access tokens
- Pytest and Ruff
- Docker / Docker Compose for containerized local development and deployment
- Render web service with Neon PostgreSQL for the linked deployment

## Authentication and tenant security

Registration stores an Argon2 password hash; login returns a signed bearer access token. The authenticated profile endpoint returns identity fields without credential data. JWT secret, algorithm, and expiration are configuration values.

Users can belong to multiple organizations with roles `OWNER`, `ADMIN`, `MANAGER`, `APPROVER`, and `MEMBER`. Organization-owned reads join the authenticated user's membership; client-supplied organization, template, instance, and task IDs do not grant access by themselves. Template changes require OWNER, ADMIN, or MANAGER. Approval actions require an exact match with the task's required stage role. There is no implicit administrator override.

Passwords and tokens are not returned by user APIs or included in audit metadata. Production settings reject the development JWT secret, the default database password, debug mode, and non-required database SSL mode.

## API overview

All application endpoints are under `/api/v1`. Swagger UI at `/docs` and OpenAPI JSON at `/openapi.json` are provided by FastAPI.

| Area | Endpoints |
| --- | --- |
| Health | `GET /health`, `GET /health/database` |
| Identity | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| Organizations | `POST /organizations`, `GET /organizations`, `POST /organizations/{organization_id}/members` |
| Templates | `POST /workflows/templates`, `GET /workflows/templates`, `GET /workflows/templates/{template_id}`, `PATCH /workflows/templates/{template_id}`, `PUT /workflows/templates/{template_id}/stages`, `POST /workflows/templates/{template_id}/activate` |
| Instances | `POST /workflows/instances`, `GET /workflows/instances`, `GET /workflows/instances/{instance_id}`, `PATCH /workflows/instances/{instance_id}`, `POST /workflows/instances/{instance_id}/submit` |
| Approval tasks | `GET /approvals/tasks`, `GET /approvals/tasks/{task_id}`, `POST /approvals/tasks/{task_id}/approve`, `POST /approvals/tasks/{task_id}/reject`, `POST /approvals/tasks/{task_id}/request-changes` |
| Audit | `GET /audit-logs`, `GET /audit-logs/{audit_id}` |

The audit list supports organization, action, entity type, start time, and end time filters and returns at most 200 records. Reject and request-changes decisions require a meaningful explanation; approve comments are optional.

### Example: register, log in, and create an organization

```powershell
$base = "http://127.0.0.1:8000/api/v1"
$email = "you@example.com"
$password = "use-a-private-local-password"

Invoke-RestMethod -Method Post -Uri "$base/auth/register" `
  -ContentType "application/json" `
  -Body (@{ email = $email; password = $password } | ConvertTo-Json)

$login = Invoke-RestMethod -Method Post -Uri "$base/auth/login" `
  -ContentType "application/json" `
  -Body (@{ email = $email; password = $password } | ConvertTo-Json)
$headers = @{ Authorization = "Bearer $($login.access_token)" }

Invoke-RestMethod -Method Post -Uri "$base/organizations" `
  -Headers $headers -ContentType "application/json" `
  -Body (@{ name = "Example team" } | ConvertTo-Json)
```

Use a local throwaway password for this example. Do not place real credentials in shell history, issue trackers, or source control.

## Data model and transactions

Alembic revisions `0001_initial` through `0006_audit_hardening` create users, organizations, memberships, workflow templates/stages, workflow instances, approval tasks, and audit logs. IDs are UUIDs and timestamps are timezone-aware. Constraints reinforce membership uniqueness, ordered stage positions, same-organization template ownership, same-template task/stage relationships, and unique approval attempts.

Submission, approval, rejection, request-changes, stage advancement, and their corresponding audit records are committed together. PostgreSQL row locks and conditional task updates guard concurrent decisions; task-attempt uniqueness protects resubmission history. SQLite tests do not model PostgreSQL locking semantics, so a separate PostgreSQL suite is included.

Audit records capture business action, actor, organization where applicable, entity, timestamp, safe structured metadata, and request ID when available. Audit reads are membership-scoped. The API does not expose audit update or delete operations; actor and organization foreign keys use `SET NULL` so records can outlive those related rows.

## Local development

Requirements: Python 3.12+ and PostgreSQL. Docker Compose is optional.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
Copy-Item .env.example .env
```

Edit `.env` privately with the local PostgreSQL role/password and a unique local JWT secret. `.env` is gitignored. The example file contains placeholders only. For a local PostgreSQL service, use `DATABASE_HOST=localhost`, `DATABASE_PORT=5432`, your local database name, and an appropriate local `DATABASE_SSLMODE` (the default is `prefer`). Neon hosts are forced to `sslmode=require`; production mode also requires `DATABASE_SSLMODE=require`.

| Variable | Purpose | Default/example |
| --- | --- | --- |
| `APP_NAME` | FastAPI title | `Enterprise Workflow Engine` |
| `APP_ENV` | Environment mode | `development` |
| `APP_DEBUG` | FastAPI debug mode | `false` |
| `API_V1_PREFIX` | Versioned route prefix | `/api/v1` |
| `DATABASE_USERNAME` | PostgreSQL role | `workflow` in the local example |
| `DATABASE_PASSWORD` | PostgreSQL password | Replace the example placeholder locally |
| `DATABASE_HOST` | PostgreSQL host | `localhost` locally; Neon host in Render |
| `DATABASE_PORT` | PostgreSQL port | `5432` |
| `DATABASE_NAME` | PostgreSQL database | `enterprise_workflow_engine` in `.env.example` |
| `DATABASE_SSLMODE` | PostgreSQL TLS mode | `prefer` locally; `require` in production |
| `JWT_SECRET_KEY` | Access-token signing secret | Replace the example placeholder |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime | `30` |

Apply local migrations and start the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

The local API is at `http://127.0.0.1:8000`; Swagger is at `http://127.0.0.1:8000/docs`. `GET /api/v1/health` checks process responsiveness. `GET /api/v1/health/database` executes a database query and returns a generic 503 when unavailable.

### Docker Compose

The Compose configuration starts a local PostgreSQL container and the API with development-only placeholder credentials. Do not reuse those credentials outside local development.

```powershell
docker compose up --build
```

The API listens on port 8000 locally. In a container, the Dockerfile binds to `0.0.0.0` and uses `PORT`, falling back to 8000. For a persistent local database, Compose uses the `postgres_data` volume.

## Migrations

The Alembic URL is constructed from separate settings; credentials are not manually concatenated into a URL. Local development:

```powershell
alembic upgrade head
alembic current
alembic check
```

For Render production, set the production database environment variables in Render and use `alembic upgrade head` as the service's Pre-Deploy Command. Do not run the production migration command from a local development shell. Render runs pre-deploy commands before the service starts and supports this workflow for eligible service plans. [Render deploy documentation](https://render.com/docs/deploys)

## Tests and quality checks

The default suite uses an in-memory SQLite database and does not touch the configured PostgreSQL database:

```powershell
pytest
ruff check .
ruff format --check .
```

The PostgreSQL suite must target a dedicated database ending in `_test` and requires explicit opt-in. Create the database first, then configure `.env` for that test database and run:

```powershell
$env:DATABASE_NAME = "enterprise_workflow_engine_test"
$env:EWE_RUN_POSTGRES_TESTS = "1"
alembic upgrade head
pytest tests_postgres
```

The PostgreSQL suite uses independent sessions for concurrent submission/decision tests and cleans up only its own uniquely named records. It includes rollback, tenant-scope, and database-constraint checks. Never point it at development or production data.

GitHub Actions runs Ruff, SQLite tests, migrations, and PostgreSQL tests against an isolated PostgreSQL service.

## Deployment and remaining work

Render runs the Docker service and Neon provides PostgreSQL. Configure `APP_ENV=production`, `APP_DEBUG=false`, all `DATABASE_*` settings, `DATABASE_SSLMODE=require`, and a high-entropy `JWT_SECRET_KEY` in Render's environment settings. Keep credentials in Render secrets. The container uses Render's assigned `PORT`; the database health path is `/api/v1/health/database`.

This repository does not implement rate limiting, notifications, background workers, individualized approver assignment, or approval delegation. It does not itself provide TLS termination, secret rotation, database least-privilege provisioning, monitoring/alerting, backups, or restore validation. Those remain deployment responsibilities. The included checks do not establish production readiness, and container build/runtime validation depends on having Docker available.
