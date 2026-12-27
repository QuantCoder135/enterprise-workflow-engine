"""Database URL and production security configuration tests."""

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.database import build_database_url


def test_neon_database_url_requires_ssl_without_rendering_credentials():
    settings = Settings(
        database_username="test-role",
        database_password=SecretStr("password with @ and : characters"),
        database_host="ep-test.region.neon.tech",
        database_name="workflow",
        database_sslmode="prefer",
    )
    url = build_database_url(settings)
    assert url.query["sslmode"] == "require"
    assert url.password == "password with @ and : characters"


def test_production_requires_ssl_and_non_default_secrets():
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_sslmode="prefer",
            jwt_secret_key=SecretStr("production-secret-value"),
            database_password=SecretStr("rotated-password"),
        )
