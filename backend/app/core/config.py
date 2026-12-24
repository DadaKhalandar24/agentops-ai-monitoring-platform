from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AgentOps"
    environment: str = "development"
    database_url: str = "sqlite:///./agentops.db"
    api_key: str = "dev-only-change-me"
    cors_origins: str = "http://localhost:5173"
    max_request_bytes: int = Field(default=1_000_000, gt=0, le=50_000_000)
    rate_limit_per_minute: int = Field(default=120, gt=0, le=100_000)
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
