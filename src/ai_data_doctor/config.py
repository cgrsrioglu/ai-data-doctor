"""Settings, read from environment variables or a local .env file."""

from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    llm_api_key: SecretStr | None = None
    llm_base_url: str = GEMINI_URL
    llm_model: str = "gemini-3.5-flash-lite"
    llm_fallback_models: str = ""
    llm_timeout_seconds: float = 60
    llm_max_retries: int = 3
    llm_requests_per_minute: int = 15
    llm_requests_per_day: int = 500
    app_port: int = 8765
    app_data_dir: Path = Path(".data")

    @field_validator("llm_api_key")
    @classmethod
    def blank_key_is_none(cls, value: SecretStr | None) -> SecretStr | None:
        return value if value and value.get_secret_value().strip() else None

    @property
    def agent_available(self) -> bool:
        return self.llm_api_key is not None

    @property
    def models(self) -> list[str]:
        extra = [m.strip() for m in self.llm_fallback_models.split(",")]
        return list(dict.fromkeys([self.llm_model, *filter(None, extra)]))
