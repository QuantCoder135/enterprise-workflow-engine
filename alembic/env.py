"""Alembic environment configured from application settings."""

from sqlalchemy import URL, create_engine, pool

from alembic import context
from app.core.config import get_settings
from app.core.database import Base
from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.memberships import models as membership_models  # noqa: F401
from app.modules.organizations import models as organization_models  # noqa: F401
from app.modules.users import models as user_models  # noqa: F401
from app.modules.workflows import models as workflow_models  # noqa: F401

config = context.config
target_metadata = Base.metadata


def get_database_url() -> URL:
    """Build an escaped database URL from discrete settings."""
    settings = get_settings()
    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.database_username,
        password=settings.database_password.get_secret_value(),
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_name,
    )


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(get_database_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
