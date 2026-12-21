from pathlib import Path

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = Field(min_length=20)
    iceroot_api_base: HttpUrl = "https://api-testnet.iceroot.com"
    iceroot_network: str = "testnet"
    database_path: Path = Path("./data/iceroot-assistant.sqlite3")
    poll_interval_seconds: int = Field(default=30, ge=15, le=600)
    max_watches_per_user: int = Field(default=10, ge=1, le=50)
    commands_per_minute: int = Field(default=20, ge=5, le=120)
    log_level: str = "INFO"

