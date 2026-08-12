"""Typed application settings.

All runtime configuration flows through this module. Defaults are safe for
development; production deployments must set APP_ENV=prod and provide explicit
DB_NODES, secrets, and TLS termination at a reverse proxy.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["dev", "staging", "prod"]


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Runtime ---
    app_env: AppEnv = Field(
        default="dev",
        description="Runtime environment. Controls tamper-helper availability and log format.",
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = Field(
        default=True,
        description="Emit structured JSON logs. Set false for human-readable dev logs.",
    )

    # --- HTTP server ---
    server_host: str = "0.0.0.0"
    server_port: int = 8000

    # --- Storage ---
    # Stored as CSV string; access the list via the `db_nodes` property.
    db_nodes_csv: str = Field(
        default="ledger_node_1.db,ledger_node_2.db,ledger_node_3.db",
        alias="DB_NODES",
        description="Comma-separated list of ledger node paths.",
    )
    evidence_store_dir: str = "evidence_store"
    consensus_threshold: int = Field(
        default=2,
        ge=1,
        description="Minimum number of DB nodes that must acknowledge a write.",
    )

    # --- Evidence ingestion ---
    max_request_bytes: int = Field(
        default=64 * 1024,
        ge=1024,
        description="Reject evidence payloads larger than this (DoS guard).",
    )
    evidence_max_age_seconds: int = Field(
        default=300,
        ge=1,
        description="Reject evidence older than this many seconds (replay guard).",
    )

    # --- ML ---
    ml_model_path: str = "ml_model.joblib"
    ml_contamination: float = Field(default=0.02, ge=0.0, le=0.5)

    # --- Crypto ---
    agent_keys_dir: str | None = Field(
        default=None,
        description="Optional directory of <agent_id>.pem files for an additional key source.",
    )

    # --- Auth ---
    admin_api_token: str | None = Field(
        default=None,
        description="Bearer token for admin endpoints (/register). None = open in dev.",
    )

    # --- CORS ---
    cors_origins_csv: str = Field(
        default="http://localhost:8501",
        alias="CORS_ORIGINS",
        description="Comma-separated allowed CORS origins for the dashboard.",
    )

    # --- Request tracing ---
    request_id_header: str = Field(
        default="X-Request-ID",
        description="Header name for request correlation IDs.",
    )

    # --- Agent defaults (used by agent.py) ---
    grc_server_url: str = "http://localhost:8000"
    grc_agent_id: str = "Agent_01"

    # --- Computed properties ---
    @property
    def db_nodes(self) -> list[str]:
        """Split CSV db_nodes_csv into a list."""
        return [s.strip() for s in self.db_nodes_csv.split(",") if s.strip()]

    @property
    def cors_origins(self) -> list[str]:
        """Split CSV cors_origins_csv into a list."""
        return [s.strip() for s in self.cors_origins_csv.split(",") if s.strip()]

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def tamper_helpers_enabled(self) -> bool:
        """Tamper simulation endpoints are dev-only by design."""
        return self.app_env == "dev"

    @property
    def evidence_store_path(self) -> Path:
        return Path(self.evidence_store_dir)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor (overridable in tests via cache_clear)."""
    return Settings()
