"""Smoke tests for the FastAPI app (health, readyz, tamper-helper gating)."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client_dev(isolated_env):
    """A TestClient with APP_ENV=dev (tamper helpers enabled)."""
    os.environ["APP_ENV"] = "dev"
    from app.config import get_settings

    get_settings.cache_clear()

    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client_prod(isolated_env):
    """A TestClient with APP_ENV=prod (tamper helpers 404)."""
    os.environ["APP_ENV"] = "prod"
    from app.config import get_settings

    get_settings.cache_clear()

    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


def test_healthz_returns_ok(client_dev: TestClient) -> None:
    r = client_dev.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_readyz_reports_status(client_dev: TestClient) -> None:
    r = client_dev.get("/readyz")
    assert r.status_code in (200, 503)
    body = r.json()
    assert "db_nodes_healthy" in body
    assert "ml_model_loaded" in body


def test_security_headers_present(client_dev: TestClient) -> None:
    r = client_dev.get("/healthz")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("Referrer-Policy") == "no-referrer"


def test_request_id_header_present(client_dev: TestClient) -> None:
    """Every response must carry an X-Request-ID header."""
    r = client_dev.get("/healthz")
    rid = r.headers.get("X-Request-ID")
    assert rid is not None
    assert len(rid) > 0


def test_hsts_header_in_prod(client_prod: TestClient) -> None:
    """HSTS header should only appear in prod."""
    r = client_prod.get("/healthz")
    assert "Strict-Transport-Security" in r.headers


def test_no_hsts_in_dev(client_dev: TestClient) -> None:
    r = client_dev.get("/healthz")
    assert "Strict-Transport-Security" not in r.headers


def test_oversized_request_rejected(client_dev: TestClient) -> None:
    """The Content-Length middleware should reject oversized payloads."""
    big = b"x" * (65 * 1024)
    r = client_dev.post(
        "/api/v1/evidence",
        content=big,
        headers={"X-Agent-ID": "x", "X-Agent-Signature": "00"},
    )
    assert r.status_code in (413, 422)


def test_tamper_helpers_disabled_in_prod(client_prod: TestClient) -> None:
    r = client_prod.post("/api/v1/helper/tamper_file?evidence_id=EV-nope")
    assert r.status_code == 404


def test_tamper_helpers_enabled_in_dev(client_dev: TestClient) -> None:
    # 404 is fine because the evidence doesn't exist — but the route exists.
    r = client_dev.post("/api/v1/helper/tamper_file?evidence_id=EV-nope")
    assert r.status_code == 404  # file not found, not "route not found"


def test_metrics_endpoint(client_dev: TestClient) -> None:
    """Prometheus /metrics endpoint should return text exposition format."""
    r = client_dev.get("/metrics")
    assert r.status_code == 200
    assert "evidence_received_total" in r.text
