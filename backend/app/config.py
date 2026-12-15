"""Application configuration.

All settings come from environment variables (or a local .env file) so that
no credentials are ever hardcoded in the source code. See `.env.example`.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root: backend/app/config.py -> parents[2] == repo root
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "BizIntel"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost:8080"

    # --- Database ---
    # Example: postgresql+psycopg2://user:password@localhost:5432/bizintel
    database_url: str = Field(..., description="SQLAlchemy database URL")

    # --- Security ---
    jwt_secret_key: str = Field(..., min_length=16)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120

    # Demo users created by the seed script (local demonstration only)
    seed_admin_email: str = "admin@bizintel.local"
    seed_admin_password: str | None = None
    seed_analyst_email: str = "analyst@bizintel.local"
    seed_analyst_password: str | None = None
    seed_manager_email: str = "manager@bizintel.local"
    seed_manager_password: str | None = None

    # --- Data / ETL ---
    data_dir: Path = REPO_ROOT / "data"
    max_upload_mb: int = 50
    # If > 0, a background scheduler processes pending landing files every N minutes
    etl_schedule_minutes: int = 0
    # Random seed used by the synthetic data generator (reproducibility)
    data_seed: int = 42

    @property
    def landing_dir(self) -> Path:
        return self.data_dir / "landing"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
