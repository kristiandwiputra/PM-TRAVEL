import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine


def _resolve_env_file() -> Path:
    """Resolve backend env file across Windows (LOCALAPPDATA) and Linux servers."""
    explicit = os.environ.get("PMTRAVEL_ENV_FILE")
    if explicit:
        return Path(explicit)
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "PM-TRAVEL" / "backend.env"
    linux_etc = Path("/etc/nexus/backend.env")
    if linux_etc.exists():
        return linux_etc
    return Path(__file__).resolve().parent / ".env"


ENV_FILE = _resolve_env_file()


class Settings(BaseSettings):
    pg_host: str = "127.0.0.1"
    pg_port: int = 5432
    pg_database: str = "pmtravel_dev"
    pg_user: str = "pmtravel_app"
    pg_password: str

    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1884
    mqtt_username: str
    mqtt_password: str

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

database_url = URL.create(
    "postgresql+psycopg",
    username=settings.pg_user,
    password=settings.pg_password,
    host=settings.pg_host,
    port=settings.pg_port,
    database=settings.pg_database,
)

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 3},
)