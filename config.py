# config.py

from functools import lru_cache
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated application configuration."""

    app_name: str = "Financial Analysis Platform"

    environment: Literal[
        "development",
        "testing",
        "production",
    ] = "development"

    log_level: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"

    api_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=120.0,
    )

    financial_data_api_key: SecretStr | None = None

    # The only host the API key is ever sent to, e.g.
    # "https://api.example-data.com". When set, fetch_json refuses
    # every other host.
    financial_data_base_url: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Applies to variable NAMES only; values are normalized below.
        case_sensitive=False,
    )

    @field_validator("environment", mode="before")
    @classmethod
    def normalize_environment(cls, value: Any) -> Any:
        """Accept ENVIRONMENT=Production as well as production."""
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: Any) -> Any:
        """Accept LOG_LEVEL=info as well as INFO."""
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("app_name")
    @classmethod
    def validate_app_name(cls, value: str) -> str:
        """Reject empty application names."""

        value = value.strip()

        if not value:
            raise ValueError(
                "Application name cannot be empty."
            )

        return value

    @field_validator("financial_data_api_key")
    @classmethod
    def validate_api_key(
        cls,
        value: SecretStr | None,
    ) -> SecretStr | None:
        """Reject an explicitly supplied empty API key."""

        if value is not None and not value.get_secret_value().strip():
            raise ValueError(
                "Financial data API key cannot be empty."
            )

        return value

    @field_validator("financial_data_base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        """Require an HTTPS URL with a hostname."""

        if value is None:
            return None

        parsed = urlsplit(value.strip())

        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise ValueError(
                "FINANCIAL_DATA_BASE_URL must be an https:// URL."
            )

        return value.strip()

    @property
    def trusted_api_host(self) -> str | None:
        """Lower-cased hostname of the configured data provider."""

        if self.financial_data_base_url is None:
            return None

        hostname = urlsplit(self.financial_data_base_url).hostname
        return hostname.lower().rstrip(".") if hostname else None

    @model_validator(mode="after")
    def validate_runtime_requirements(self) -> "Settings":
        """Validate settings required by the active environment."""

        if self.environment == "production":
            if self.financial_data_api_key is None:
                raise ValueError(
                    "FINANCIAL_DATA_API_KEY is required in production."
                )
            if self.financial_data_base_url is None:
                raise ValueError(
                    "FINANCIAL_DATA_BASE_URL is required in production "
                    "so the API key is only sent to a trusted host."
                )

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached, validated settings instance.

    Settings are loaded lazily (never at import time). Tests that change
    environment variables should call ``get_settings.cache_clear()``.
    """

    return Settings()
