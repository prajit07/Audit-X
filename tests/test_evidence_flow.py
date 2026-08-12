"""Integration tests for the full evidence submission flow."""

from __future__ import annotations

import json
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi.testclient import TestClient


def _sign(priv_key, payload_bytes: bytes) -> str:
    """Sign bytes with a private key, return hex signature."""
    return priv_key.sign(
        payload_bytes,
        padding.PKCS1v15(),
        hashes.SHA256(),
    ).hex()


def _make_payload(evidence_id: str = "EV-integ-001", agent_id: str = "TestAgent") -> dict:
    return {
        "evidence_id": evidence_id,
        "timestamp": int(time.time()),
        "collector_id": agent_id,
        "source_system": "ci",
        "evidence_data": {
            "firewall_status": "Enabled",
            "antivirus_status": "Active",
            "password_policy_status": "Compliant",
            "os_version": "Windows 11",
            "password_min_length": 12,
        },
    }


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


class TestEvidenceFlow:
    """End-to-end: register → submit → verify anchored → compliance record."""

    def test_submit_valid_evidence(self, registered_client: TestClient) -> None:
        priv = registered_client._test_priv_key
        payload = _make_payload()
        canonical = _canonical(payload)
        sig = _sign(priv, canonical)

        r = registered_client.post(
            "/api/v1/evidence",
            content=canonical,
            headers={
                "X-Agent-ID": "TestAgent",
                "X-Agent-Signature": sig,
                "Content-Type": "application/json",
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["evidence_id"] == "EV-integ-001"
        assert "hash" in body

    def test_idempotency_rejects_duplicate(self, registered_client: TestClient) -> None:
        priv = registered_client._test_priv_key
        payload = _make_payload(evidence_id="EV-dup-001")
        canonical = _canonical(payload)
        sig = _sign(priv, canonical)
        headers = {
            "X-Agent-ID": "TestAgent",
            "X-Agent-Signature": sig,
            "Content-Type": "application/json",
        }

        r1 = registered_client.post("/api/v1/evidence", content=canonical, headers=headers)
        assert r1.status_code == 200

        r2 = registered_client.post("/api/v1/evidence", content=canonical, headers=headers)
        assert r2.status_code == 409

    def test_unknown_agent_rejected(self, registered_client: TestClient) -> None:
        priv = registered_client._test_priv_key
        payload = _make_payload()
        canonical = _canonical(payload)
        sig = _sign(priv, canonical)

        r = registered_client.post(
            "/api/v1/evidence",
            content=canonical,
            headers={
                "X-Agent-ID": "UnknownAgent",
                "X-Agent-Signature": sig,
                "Content-Type": "application/json",
            },
        )
        assert r.status_code == 401

    def test_invalid_signature_rejected(self, registered_client: TestClient) -> None:
        payload = _make_payload(evidence_id="EV-badsig")
        canonical = _canonical(payload)

        r = registered_client.post(
            "/api/v1/evidence",
            content=canonical,
            headers={
                "X-Agent-ID": "TestAgent",
                "X-Agent-Signature": "00" * 128,  # wrong signature
                "Content-Type": "application/json",
            },
        )
        assert r.status_code == 401

    def test_stale_timestamp_rejected(self, registered_client: TestClient) -> None:
        priv = registered_client._test_priv_key
        payload = _make_payload(evidence_id="EV-stale")
        payload["timestamp"] = int(time.time()) - 10_000  # ancient

        canonical = _canonical(payload)
        sig = _sign(priv, canonical)

        r = registered_client.post(
            "/api/v1/evidence",
            content=canonical,
            headers={
                "X-Agent-ID": "TestAgent",
                "X-Agent-Signature": sig,
                "Content-Type": "application/json",
            },
        )
        assert r.status_code == 401

    def test_oversized_payload_rejected(self, registered_client: TestClient) -> None:
        big = b"x" * (65 * 1024)
        r = registered_client.post(
            "/api/v1/evidence",
            content=big,
            headers={
                "X-Agent-ID": "TestAgent",
                "X-Agent-Signature": "00",
                "Content-Type": "application/json",
            },
        )
        assert r.status_code in (413, 422)


class TestAdminAuth:
    """Admin token gating on /api/v1/register."""

    def test_register_open_when_no_token(self, isolated_env, keypair, monkeypatch) -> None:
        """Without ADMIN_API_TOKEN, registration is open."""
        import os

        os.environ["APP_ENV"] = "dev"
        monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
        from app.config import get_settings

        get_settings.cache_clear()
        from app.main import create_app

        app = create_app()

        _, pub_pem = keypair
        with TestClient(app) as c:
            r = c.post("/api/v1/register", json={"agent_id": "Open", "public_key": pub_pem})
            assert r.status_code == 200

    def test_register_gated_when_token_set(self, isolated_env, keypair, monkeypatch) -> None:
        """With ADMIN_API_TOKEN, missing/wrong bearer is 403."""
        import os

        os.environ["APP_ENV"] = "dev"
        monkeypatch.setenv("ADMIN_API_TOKEN", "secret-token-123")
        from app.config import get_settings

        get_settings.cache_clear()
        from app.main import create_app

        app = create_app()

        _, pub_pem = keypair
        with TestClient(app) as c:
            # No auth header
            r = c.post("/api/v1/register", json={"agent_id": "X", "public_key": pub_pem})
            assert r.status_code == 403

            # Wrong token
            r = c.post(
                "/api/v1/register",
                json={"agent_id": "X", "public_key": pub_pem},
                headers={"Authorization": "Bearer wrong"},
            )
            assert r.status_code == 403

            # Correct token
            r = c.post(
                "/api/v1/register",
                json={"agent_id": "X", "public_key": pub_pem},
                headers={"Authorization": "Bearer secret-token-123"},
            )
            assert r.status_code == 200
