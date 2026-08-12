"""Cryptographic primitives: canonical hashing and signature verification.

Canonical JSON is the single source of truth for "what did the agent sign?"
Any change to this function is a breaking change to the on-chain format.
"""

from __future__ import annotations

__all__ = ["CANONICAL_SEPARATORS", "canonical_dumps", "sha256_hex", "verify_rsa_signature"]

import hashlib
import json
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

# Canonical encoding: sorted keys, no whitespace, UTF-8.
# This is what the agent signs and what the server hashes.
CANONICAL_SEPARATORS = (",", ":")


def canonical_dumps(payload: Any) -> bytes:
    """Serialize a JSON-compatible object to a canonical byte string.

    sort_keys=True guarantees deterministic key order regardless of dict
    insertion order on either side of the wire.
    """
    return json.dumps(
        payload,
        sort_keys=True,
        separators=CANONICAL_SEPARATORS,
        ensure_ascii=False,
    ).encode("utf-8")


def sha256_hex(payload: Any) -> str:
    """SHA-256 of the canonical encoding of payload, as lowercase hex."""
    return hashlib.sha256(canonical_dumps(payload)).hexdigest()


def verify_rsa_signature(
    public_key_pem: str,
    message: bytes,
    signature_hex: str,
) -> bool:
    """Verify a PKCS1v15+SHA256 RSA signature. Returns False on any failure."""
    try:
        public_key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
        if not isinstance(public_key, RSAPublicKey):
            return False
        signature = bytes.fromhex(signature_hex)
        public_key.verify(
            signature,
            message,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception:
        # cryptography raises a variety of exceptions (InvalidSignature,
        # ValueError for malformed hex, etc.) — we deliberately collapse
        # them all to False here; the caller logs details.
        return False
