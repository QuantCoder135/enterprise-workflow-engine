"""Environment-backed application settings."""

from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings loaded from environment variables and an optional .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Enterprise Workflow Engine"
    app_env: str = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_username: str = "workflow"
    database_password: SecretStr = SecretStr("workflow")
    database_host: str = "localhost"
    database_port: int = 5432
    database_name: str = "workflow"
    database_sslmode: str = "prefer"
    jwt_secret_key: SecretStr = SecretStr("development-only-change-this-secret-key")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.app_env.lower() == "production":
            if self.jwt_secret_key.get_secret_value() == "development-only-change-this-secret-key":
                raise ValueError("JWT_SECRET_KEY must be set to a production secret")
            if self.database_password.get_secret_value() == "workflow":
                raise ValueError("DATABASE_PASSWORD must be set for production")
            if self.app_debug:
                raise ValueError("APP_DEBUG must be false in production")
            if self.database_sslmode != "require":
                raise ValueError("DATABASE_SSLMODE must be require in production")
        if self.database_sslmode not in {
            "disable",
            "prefer",
            "require",
            "verify-ca",
            "verify-full",
        }:
            raise ValueError("DATABASE_SSLMODE is not a supported PostgreSQL SSL mode")
        if self.access_token_expire_minutes < 1:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be positive")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
