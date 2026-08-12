"""Tests for app.crypto (canonical hashing + signature verification)."""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


def _new_keypair() -> tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def test_canonical_dumps_key_order_invariant() -> None:
    from app.crypto import canonical_dumps

    a = canonical_dumps({"b": 1, "a": 2})
    b = canonical_dumps({"a": 2, "b": 1})
    assert a == b


def test_canonical_dumps_no_whitespace() -> None:
    from app.crypto import canonical_dumps

    raw = canonical_dumps({"x": [1, 2, 3], "y": {"a": "b"}})
    # No literal ": " or ", " separators — compact form only.
    assert b": " not in raw
    assert b", " not in raw


def test_sha256_hex_known_vector() -> None:
    from app.crypto import sha256_hex

    # sha256("{}") with our canonical encoding (compact, sorted, utf-8)
    assert sha256_hex({}) == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"


def test_signature_roundtrip() -> None:
    from app.crypto import verify_rsa_signature

    priv, pub = _new_keypair()
    pem = pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    msg = b"hello world"
    sig = priv.sign(msg, padding.PKCS1v15(), hashes.SHA256()).hex()
    assert verify_rsa_signature(pem, msg, sig) is True
    assert verify_rsa_signature(pem, b"hello WORLD", sig) is False


def test_signature_rejects_bad_pem() -> None:
    from app.crypto import verify_rsa_signature

    assert verify_rsa_signature("not-a-pem", b"x", "00") is False


def test_signature_rejects_malformed_hex() -> None:
    from app.crypto import verify_rsa_signature

    _, pub = _new_keypair()
    pem = pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    assert verify_rsa_signature(pem, b"x", "not-hex") is False
