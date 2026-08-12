"""Shared pytest fixtures and config."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    """Reset the lru_cache on get_settings between tests."""
    from app.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create an isolated environment with temp DB nodes and evidence store.

    Sets env vars so that Settings picks up the temp paths.  Yields the
    tmp_path for further use by the test.
    """
    db_nodes = [str(tmp_path / f"ledger_node_{i}.db") for i in range(1, 4)]
    evidence_dir = str(tmp_path / "evidence_store")
    ml_model = str(tmp_path / "ml_model.joblib")

    monkeypatch.setenv("DB_NODES", ",".join(db_nodes))
    monkeypatch.setenv("EVIDENCE_STORE_DIR", evidence_dir)
    monkeypatch.setenv("ML_MODEL_PATH", ml_model)
    monkeypatch.setenv("LOG_JSON", "false")
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    # Prevent the real .env file from polluting test runs
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8501")

    # Clear any previous settings cache so the new env vars take effect.
    from app.config import get_settings

    get_settings.cache_clear()

    yield tmp_path


@pytest.fixture()
def keypair():
    """Generate an ephemeral RSA keypair for test signing."""
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = priv.public_key()
    pub_pem = pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return priv, pub_pem


def _sign(priv_key, payload_bytes: bytes) -> str:
    """Sign bytes with a private key, return hex signature."""
    return priv_key.sign(
        payload_bytes,
        padding.PKCS1v15(),
        hashes.SHA256(),
    ).hex()


@pytest.fixture()
def registered_client(isolated_env, keypair):
    """TestClient with APP_ENV=dev and a pre-registered agent."""

    os.environ["APP_ENV"] = "dev"
    from app.config import get_settings

    get_settings.cache_clear()

    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    priv, pub_pem = keypair

    with TestClient(app) as client:
        # Register the agent
        r = client.post(
            "/api/v1/register",
            json={
                "agent_id": "TestAgent",
                "public_key": pub_pem,
            },
        )
        assert r.status_code == 200

        # Attach helpers for the test to use
        client._test_priv_key = priv  # type: ignore[attr-defined]
        client._test_pub_pem = pub_pem  # type: ignore[attr-defined]
        client._test_agent_id = "TestAgent"  # type: ignore[attr-defined]
        yield client
