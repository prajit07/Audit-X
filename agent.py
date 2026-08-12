"""AuditChain Guard — Edge Agent.

Collects Windows security telemetry, cryptographically signs it, and
submits it to the central GRC server. Designed to run as a background
service on each monitored endpoint.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import subprocess
import time
import uuid
from pathlib import Path

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

# ---------------------------------------------------------------------------
# Configuration (all from env vars with sensible defaults)
# ---------------------------------------------------------------------------
SERVER_URL = os.environ.get("GRC_SERVER_URL", "http://localhost:8000").strip().rstrip("/")
AGENT_ID = os.environ.get("GRC_AGENT_ID", "Agent_01").strip()
PRIVATE_KEY_FILE = os.environ.get("GRC_PRIVATE_KEY_FILE", "agent_private_key.pem").strip()
PUBLIC_KEY_FILE = os.environ.get("GRC_PUBLIC_KEY_FILE", "agent_public_key.pem").strip()
EVIDENCE_BACKUP_DIR = os.environ.get("GRC_EVIDENCE_BACKUP_DIR", "agent_evidence_backups").strip()
COLLECTION_INTERVAL = int(os.environ.get("GRC_COLLECTION_INTERVAL", "30"))

# Canonical JSON separators — MUST match server's app.crypto.CANONICAL_SEPARATORS.
CANONICAL_SEPARATORS = (",", ":")

# Retry configuration
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 1  # seconds; retries at 1s, 2s, 4s

# ---------------------------------------------------------------------------
# Logging (stdlib — agent is standalone, no structlog dependency needed)
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("agent")


# ---------------------------------------------------------------------------
# Key management
# ---------------------------------------------------------------------------


def generate_key_pair() -> None:
    """Generate an RSA key pair if they do not exist."""
    if Path(PRIVATE_KEY_FILE).exists() and Path(PUBLIC_KEY_FILE).exists():
        return

    log.info("Generating new RSA key pair for agent attestation...")
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    # Save private key
    with open(PRIVATE_KEY_FILE, "wb") as f:
        f.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
    # Save public key
    public_key = private_key.public_key()
    with open(PUBLIC_KEY_FILE, "wb") as f:
        f.write(
            public_key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
    log.info("Keys generated and saved locally.")


def load_private_key():
    with open(PRIVATE_KEY_FILE, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def load_public_key_pem() -> str:
    with open(PUBLIC_KEY_FILE) as f:
        return f.read()


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_agent() -> None:
    """Register the agent public key with the central server."""
    pub_key_pem = load_public_key_pem()
    url = f"{SERVER_URL}/api/v1/register"
    payload = {
        "agent_id": AGENT_ID,
        "public_key": pub_key_pem,
    }
    try:
        response = requests.post(url, json=payload, timeout=5)
        if response.status_code == 200:
            log.info("Agent %s registered successfully with server.", AGENT_ID)
        else:
            log.warning("Agent registration failed: %s", response.json())
    except Exception as e:
        log.error("Could not connect to server at %s for registration: %s", SERVER_URL, e)


# ---------------------------------------------------------------------------
# Telemetry collectors
# ---------------------------------------------------------------------------


def get_firewall_status() -> str:
    """Query Windows Firewall status using netsh."""
    if platform.system() != "Windows":
        return "Unknown (Non-Windows)"
    try:
        result = subprocess.run(
            ["netsh", "advfirewall", "show", "allprofiles"],
            capture_output=True,
            text=True,
            check=True,
        )
        output = result.stdout.lower()
        if "state" in output:
            if "state                     off" in output or "state off" in output:
                return "Disabled"
            return "Enabled"
        return "Unknown"
    except Exception as e:
        log.error("Error querying firewall: %s", e)
        return "Error"


def get_antivirus_status() -> str:
    """Query Windows Defender status using PowerShell."""
    if platform.system() != "Windows":
        return "Unknown (Non-Windows)"
    try:
        cmd = 'powershell -Command "Get-MpComputerStatus | Select-Object -Property RealTimeProtectionEnabled, AntivirusEnabled | ConvertTo-Json"'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            data = json.loads(result.stdout)
            rt_protection = data.get("RealTimeProtectionEnabled")
            av_enabled = data.get("AntivirusEnabled")
            if rt_protection is True or av_enabled is True:
                return "Active"
            else:
                return "Inactive"
        return "Inactive"
    except Exception as e:
        log.error("Error querying antivirus: %s", e)
        return "Error"


def get_password_policy() -> dict:
    """Query password policy settings via net accounts."""
    if platform.system() != "Windows":
        return {"min_length": 0, "status": "Unknown (Non-Windows)"}
    try:
        result = subprocess.run(["net", "accounts"], capture_output=True, text=True)
        output = result.stdout
        min_length = 0
        for line in output.split("\n"):
            if "Minimum password length" in line:
                parts = line.split(":")
                if len(parts) > 1:
                    min_length = int(parts[1].strip())

        status = "Compliant" if min_length >= 8 else "Non-Compliant"
        return {"min_length": min_length, "status": status}
    except Exception as e:
        log.error("Error querying password policy: %s", e)
        return {"min_length": 0, "status": "Error"}


# ---------------------------------------------------------------------------
# Telemetry assembly
# ---------------------------------------------------------------------------


def collect_telemetry() -> dict:
    """Gather all system metrics into a structured dict."""
    os_info = f"{platform.system()} {platform.release()} (Version: {platform.version()})"
    fw_status = get_firewall_status()
    av_status = get_antivirus_status()
    pwd_policy = get_password_policy()

    # UUID-based evidence ID — eliminates sub-second collisions between agents.
    evidence_id = f"EV-{uuid.uuid4()}"

    telemetry = {
        "evidence_id": evidence_id,
        "timestamp": int(time.time()),
        "collector_id": AGENT_ID,
        "source_system": platform.node(),
        "evidence_data": {
            "firewall_status": fw_status,
            "antivirus_status": av_status,
            "os_version": os_info,
            "password_policy_status": pwd_policy["status"],
            "password_min_length": pwd_policy["min_length"],
        },
    }
    return telemetry


# ---------------------------------------------------------------------------
# Crypto
# ---------------------------------------------------------------------------


def sign_payload(payload: dict) -> str:
    """Sign the telemetry payload using the agent's private key.

    Uses canonical JSON encoding (sorted keys, compact separators) to
    match the server's verification logic in app.crypto.canonical_dumps.
    """
    payload_bytes = json.dumps(
        payload,
        sort_keys=True,
        separators=CANONICAL_SEPARATORS,
    ).encode("utf-8")
    private_key = load_private_key()
    signature = private_key.sign(
        payload_bytes,
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return signature.hex()


# ---------------------------------------------------------------------------
# Evidence persistence & transmission
# ---------------------------------------------------------------------------


def save_evidence_locally(payload: dict) -> str:
    """Save a local backup of the evidence using canonical encoding."""
    Path(EVIDENCE_BACKUP_DIR).mkdir(parents=True, exist_ok=True)
    filepath = os.path.join(EVIDENCE_BACKUP_DIR, f"{payload['evidence_id']}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=4, sort_keys=True)
    return filepath


def _send_with_retry(url: str, payload_bytes: bytes, headers: dict) -> requests.Response | None:
    """POST with exponential backoff retry."""
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.post(url, data=payload_bytes, headers=headers, timeout=10)
            return response
        except requests.RequestException as e:
            wait = RETRY_BACKOFF_BASE * (2**attempt)
            log.warning(
                "Attempt %d/%d failed: %s — retrying in %ds",
                attempt + 1,
                MAX_RETRIES,
                e,
                wait,
            )
            time.sleep(wait)
    log.error("All %d attempts failed for %s", MAX_RETRIES, url)
    return None


def send_evidence(payload: dict, signature: str) -> None:
    """Transmit evidence and signature to the central server."""
    url = f"{SERVER_URL}/api/v1/evidence"
    payload_bytes = json.dumps(
        payload,
        sort_keys=True,
        separators=CANONICAL_SEPARATORS,
    ).encode("utf-8")
    headers = {
        "X-Agent-Signature": signature,
        "X-Agent-ID": AGENT_ID,
        "Content-Type": "application/json",
    }

    response = _send_with_retry(url, payload_bytes, headers)
    if response is None:
        return

    if response.status_code == 200:
        log.info(
            "Evidence %s anchored successfully. Server: %s",
            payload["evidence_id"],
            response.json(),
        )
    elif response.status_code == 401 and "register" in response.text.lower():
        log.warning("Server reports agent not registered. Attempting registration...")
        register_agent()
        # Retry once after re-registration.
        retry = _send_with_retry(url, payload_bytes, headers)
        if retry and retry.status_code == 200:
            log.info("Evidence %s anchored after re-registration.", payload["evidence_id"])
        else:
            status_code = retry.status_code if retry else "no response"
            log.error("Still rejected after re-registration: %s", status_code)
    else:
        log.error(
            "Server rejected evidence: %s - %s",
            response.status_code,
            response.text,
        )


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


def main() -> None:
    log.info("=== Starting GRC Endpoint Edge Client (%s) ===", AGENT_ID)
    generate_key_pair()
    register_agent()

    try:
        while True:
            log.info("Collecting telemetry...")
            payload = collect_telemetry()
            log.info(
                "  Firewall: %s | Antivirus: %s | Password: min_length=%s (%s)",
                payload["evidence_data"]["firewall_status"],
                payload["evidence_data"]["antivirus_status"],
                payload["evidence_data"]["password_min_length"],
                payload["evidence_data"]["password_policy_status"],
            )

            backup_path = save_evidence_locally(payload)
            log.info("  Local backup: %s", backup_path)

            sig_hex = sign_payload(payload)
            send_evidence(payload, sig_hex)

            log.info("Sleeping for %ds...", COLLECTION_INTERVAL)
            time.sleep(COLLECTION_INTERVAL)
    except KeyboardInterrupt:
        log.info("Edge Client stopped by user.")


if __name__ == "__main__":
    main()
