"""Synchronous SQLAlchemy database setup."""

from collections.abc import Generator

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for future application models."""


settings = get_settings()


def build_database_url(settings) -> URL:
    """Create a safely escaped PostgreSQL URL and require TLS for Neon hosts."""
    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.database_username,
        password=settings.database_password.get_secret_value(),
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_name,
        query={
            "sslmode": "require"
            if settings.database_host.lower().endswith(".neon.tech")
            else settings.database_sslmode
        },
    )


database_url = build_database_url(settings)
engine = create_engine(database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, class_=Session, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a synchronous database session and always close it."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
