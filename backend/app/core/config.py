from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me-0123456789abcdef"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://pcb:pcb@localhost:5432/pcb"
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str = DEV_SECRET
    access_token_minutes: int = 480
    cors_origins: list[str] = ["http://localhost:3000"]
    crawler_contact: str = ""
    rate_limit_enabled: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def crawler_user_agent(self) -> str:
        contact = f" (+{self.crawler_contact})" if self.crawler_contact else ""
        return f"PCBuilderKGBot/0.1{contact}"

    @model_validator(mode="after")
    def _safe_production(self):
        if self.is_production and (self.secret_key == DEV_SECRET or len(self.secret_key) < 32):
            raise ValueError("SECRET_KEY must be a unique value of at least 32 characters in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
