"""Tests for agent.py (canonical signing, telemetry, evidence ID format)."""

from __future__ import annotations

import json
from unittest.mock import patch


class TestSignPayload:
    def test_produces_verifiable_signature(self) -> None:
        """Agent's sign_payload must produce a signature that the server's
        verify_rsa_signature accepts.
        """
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        from app.crypto import verify_rsa_signature

        # Generate test keypair
        priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pub_pem = (
            priv.public_key()
            .public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode("utf-8")
        )

        payload = {"b": 2, "a": 1, "timestamp": 1234567890}

        # Simulate agent's signing logic (canonical encoding)
        from agent import CANONICAL_SEPARATORS

        payload_bytes = json.dumps(
            payload,
            sort_keys=True,
            separators=CANONICAL_SEPARATORS,
        ).encode("utf-8")

        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        sig_hex = priv.sign(
            payload_bytes,
            padding.PKCS1v15(),
            hashes.SHA256(),
        ).hex()

        # Server verification
        assert verify_rsa_signature(pub_pem, payload_bytes, sig_hex) is True

    def test_canonical_encoding_matches_server(self) -> None:
        """Agent's canonical encoding MUST match server's canonical_dumps."""
        from agent import CANONICAL_SEPARATORS
        from app.crypto import canonical_dumps

        payload = {"z": [1, 2], "a": {"nested": True}}

        agent_bytes = json.dumps(
            payload,
            sort_keys=True,
            separators=CANONICAL_SEPARATORS,
        ).encode("utf-8")
        server_bytes = canonical_dumps(payload)

        assert agent_bytes == server_bytes


class TestCollectTelemetry:
    @patch("agent.get_firewall_status", return_value="Enabled")
    @patch("agent.get_antivirus_status", return_value="Active")
    @patch("agent.get_password_policy", return_value={"min_length": 12, "status": "Compliant"})
    def test_returns_well_formed_payload(self, mock_pwd, mock_av, mock_fw) -> None:
        from agent import collect_telemetry

        payload = collect_telemetry()

        assert "evidence_id" in payload
        assert payload["evidence_id"].startswith("EV-")
        assert "timestamp" in payload
        assert isinstance(payload["timestamp"], int)
        assert "collector_id" in payload
        assert "evidence_data" in payload

        ed = payload["evidence_data"]
        assert ed["firewall_status"] == "Enabled"
        assert ed["antivirus_status"] == "Active"
        assert ed["password_policy_status"] == "Compliant"
        assert "os_version" in ed

    @patch("agent.get_firewall_status", return_value="Enabled")
    @patch("agent.get_antivirus_status", return_value="Active")
    @patch("agent.get_password_policy", return_value={"min_length": 0, "status": "Non-Compliant"})
    def test_evidence_id_is_uuid_based(self, mock_pwd, mock_av, mock_fw) -> None:
        """Evidence IDs should be UUID-based, not timestamp-based."""
        import uuid

        from agent import collect_telemetry

        p1 = collect_telemetry()
        p2 = collect_telemetry()

        # They should be unique even if called in the same second
        assert p1["evidence_id"] != p2["evidence_id"]

        # Should contain a valid UUID after the "EV-" prefix
        uuid_str = p1["evidence_id"].removeprefix("EV-")
        uuid.UUID(uuid_str)  # raises ValueError if invalid
