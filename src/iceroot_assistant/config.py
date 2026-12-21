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


class ProbeSettings(BaseSettings):
    """Settings for a read-only probe installed on a relay or forger host."""

    model_config = SettingsConfigDict(env_file=".env.probe", extra="ignore")

    bot_token: str = Field(min_length=20)
    operator_chat_id: int
    iceroot_network: str = "testnet"
    probe_label: str = "IceRoot node"
    probe_language: str = Field(default="en", pattern="^(en|ru)$")
    heartwood_bin: Path = Path("/home/iceroot/.local/bin/heartwood")
    heartwood_role: str = Field(
        default="all", pattern="^(all|relay|forger|indexer|core)$"
    )
    probe_interval_seconds: int = Field(default=300, ge=30, le=3600)
    probe_state_path: Path = Field(
        default_factory=lambda: (
            Path.home() / ".local/state/iceroot-node-assistant/probe-state.json"
        )
    )
    probe_disk_path: Path = Path("/")
    disk_warn_percent: int = Field(default=85, ge=50, le=99)
    disk_fail_percent: int = Field(default=95, ge=60, le=100)
    memory_warn_percent_available: int = Field(default=15, ge=1, le=50)
    memory_fail_percent_available: int = Field(default=5, ge=1, le=25)
    probe_heartbeat_hours: int = Field(default=24, ge=1, le=168)
    log_level: str = "INFO"
