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
    judge_api_key: str | None = None
    judge_base_url: str | None = None
    judge_model: str = "gpt-4o-mini"
    alert_webhook_url: str | None = None
    alert_webhook_secret: str | None = None
    alert_latency_ms: float | None = Field(default=None, gt=0)
    alert_cost_usd: float | None = Field(default=None, gt=0)
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        extra="ignore",
        env_ignore_empty=True,
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
