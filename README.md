# Enterprise Workflow Engine

A synchronous FastAPI modular monolith for tenant-scoped workflow requests, approval routing, and append-only business event records. Identity, organization management, workflow templates and stages, execution, approvals, and audit reads are implemented. Broader deployment controls still require environment-specific validation.

## Local setup

Requires Python 3.12 or newer and PostgreSQL. Docker Compose is optional.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
Copy-Item .env.example .env
# Set database and JWT values privately in .env
alembic upgrade head
uvicorn app.main:app --reload
```

Set `DATABASE_USERNAME`, `DATABASE_PASSWORD`, `DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME`, and `JWT_SECRET_KEY`. Production mode also requires `APP_ENV=production`, `APP_DEBUG=false`, a non-default JWT secret, and a non-default database password. `.env` is gitignored.

Health: `GET /api/v1/health`, `GET /api/v1/health/database`. API docs are available from FastAPI in development.

## Tests and quality

```powershell
pytest
ruff check .
ruff format --check .
alembic check
```

The default test suite uses an isolated in-memory SQLite database. PostgreSQL locking and integrity checks live in a separate guarded suite described below.

## PostgreSQL integration tests

Use a dedicated database whose name ends in `_test`. The suite refuses to run without both that naming guard and `EWE_RUN_POSTGRES_TESTS=1`. Set the PostgreSQL connection settings to the dedicated test database, apply migrations, and run:

```powershell
$env:DATABASE_NAME = "enterprise_workflow_engine_test"
$env:EWE_RUN_POSTGRES_TESTS = "1"
alembic upgrade head
pytest tests_postgres
```

The PostgreSQL suite creates uniquely named fixtures and removes only its own test entities; audit rows remain with nullable references by design. Do not point it at a development or production database.

See [architecture](docs/architecture.md), [API design](docs/api-design.md), [database schema](docs/database-schema.md), and [security](docs/security.md).
