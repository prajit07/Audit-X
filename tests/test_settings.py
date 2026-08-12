"""Tests for app.config.Settings."""

from __future__ import annotations

import pytest


def test_default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("DB_NODES", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    from app.config import get_settings

    s = get_settings()
    assert s.app_env == "dev"
    assert s.consensus_threshold == 2
    assert s.max_request_bytes == 64 * 1024
    assert len(s.db_nodes) == 3
    assert s.tamper_helpers_enabled is True
    assert s.is_prod is False


def test_prod_settings_disable_tamper_helpers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    from app.config import get_settings

    s = get_settings()
    assert s.is_prod is True
    assert s.tamper_helpers_enabled is False


def test_db_nodes_csv_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_NODES", "a.db, b.db ,c.db")
    from app.config import get_settings

    s = get_settings()
    assert s.db_nodes == ["a.db", "b.db", "c.db"]


def test_invalid_env_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")  # not in Literal
    from pydantic import ValidationError

    from app.config import get_settings

    with pytest.raises((ValidationError, Exception)):
        get_settings()
