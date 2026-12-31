from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Document Quality Gate"
    environment: str = "development"
    database_url: str = Field(
        default="postgresql+psycopg://dqg:dqg_dev_password@localhost:5432/document_quality_gate"
    )
    jwt_secret: str = Field(default="")
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_seconds: int = 900
    jwt_refresh_ttl_seconds: int = 604800
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_domain: str | None = None
    storage_dir: Path = Path("./data/storage")
    max_upload_bytes: int = 20 * 1024 * 1024
    max_pages_per_batch: int = 40
    max_image_pixels: int = 40_000_000
    cors_origins: str = "http://localhost:5173"
    seed_demo: bool = False
    demo_admin_password: str = ""
    demo_reviewer_password: str = ""
    demo_operator_password: str = ""
    login_rate_limit: str = "10/minute"
    upload_rate_limit: str = "20/minute"
    worker_poll_seconds: float = 0.5
    worker_max_attempts: int = 3
    worker_stale_seconds: int = 300
    access_cookie_name: str = "dqg_access"
    refresh_cookie_name: str = "dqg_refresh"
    csrf_header_name: str = "X-Requested-With"
    csrf_header_value: str = "document-quality-gate"

    @field_validator("cookie_domain", mode="before")
    @classmethod
    def empty_domain_to_none(cls, value: object) -> object:
        if value == "":
            return None
        return value

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        return value.strip().lower() or "development"

    @field_validator("jwt_secret")
    @classmethod
    def require_jwt_secret(cls, value: str) -> str:
        if not value or len(value) < 32:
            raise ValueError("JWT_SECRET must be set to a value of at least 32 characters")
        return value

    @property
    def is_production(self) -> bool:
        return self.environment in {"production", "prod"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def originals_dir(self) -> Path:
        return self.storage_dir / "originals"

    @property
    def pages_dir(self) -> Path:
        return self.storage_dir / "pages"


@lru_cache
def get_settings() -> Settings:
    return Settings()
