"""FastAPI application factory and routes."""

from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app import __version__
from app.config import Settings, get_settings
from app.crypto import sha256_hex, verify_rsa_signature
from app.db import (
    all_nodes_healthy,
    append_block,
    evidence_already_anchored,
    fetch_all_blocks,
    fetch_compliance_records,
    fetch_ledger_hashes,
    fetch_metrics,
    init_nodes,
    load_registered_agents,
    tamper_block,
    verify_chain,
    write_compliance_record,
)
from app.db import (
    register_agent as db_register_agent,
)
from app.logging_config import configure_logging, get_logger
from app.metrics import (
    anomaly_detections_total,
    consensus_failures_total,
    evidence_received_total,
    metrics_route,
)
from app.middleware import attach_middleware
from app.ml import AnomalyModel, load_or_train
from app.risk import calculate_risk_ale, compliance_score

log = get_logger(__name__)


# --- Agent key registry: in-memory cache hydrated from DB ---
_agent_keys: dict[str, str] = {}
_ml_model: AnomalyModel | None = None
_settings: Settings | None = None


def _get_settings() -> Settings:
    return get_settings()


def _get_model() -> AnomalyModel | None:
    return _ml_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = _get_settings()
    configure_logging(settings)
    log.info("startup_begin", app_env=settings.app_env, version=__version__)

    init_nodes(settings)
    _agent_keys.update(load_registered_agents(settings))

    global _ml_model
    _ml_model = load_or_train(settings.ml_model_path, settings.ml_contamination)
    if not _ml_model:
        raise RuntimeError("ML model failed to initialize")

    log.info("startup_complete")
    yield
    log.info("shutdown_begin")


# --- Pydantic models ---


class AgentRegister(BaseModel):
    agent_id: str = Field(min_length=1, max_length=128)
    public_key: str = Field(min_length=1, max_length=8192)


# --- App factory ---


def create_app() -> FastAPI:
    app = FastAPI(
        title="Blockchain-Augmented GRC Auditing Core",
        version=__version__,
        lifespan=lifespan,
    )

    settings = _get_settings()
    attach_middleware(app, settings)

    _register_routes(app)
    return app


# --- Auth helper ---


def _require_admin_token(request: Request) -> None:
    """Enforce admin API token when configured (non-None).

    In dev with no token set, registration is open.  In prod the token
    *should* always be set — the server logs a warning at startup if not.
    """
    settings = _get_settings()
    token = settings.admin_api_token
    if token is None:
        return  # open registration (dev default)

    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {token}":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing admin token.",
        )


# --- Routes ---


def _register_routes(app: FastAPI) -> None:
    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        """Liveness — process is up."""
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz() -> Response:
        """Readiness — DB nodes reachable and ML model loaded."""
        settings = _get_settings()
        ok = all_nodes_healthy(settings) and _ml_model is not None
        body = {
            "status": "ready" if ok else "not_ready",
            "db_nodes_healthy": all_nodes_healthy(settings),
            "ml_model_loaded": _ml_model is not None,
        }
        return Response(
            content=json.dumps(body),
            status_code=status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE,
            media_type="application/json",
        )

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        """Prometheus metrics endpoint."""
        return metrics_route()

    @app.post("/api/v1/register")
    def register_agent(agent: AgentRegister, request: Request) -> dict[str, str]:
        _require_admin_token(request)
        try:
            db_register_agent(_get_settings(), agent.agent_id, agent.public_key)
        except Exception as exc:
            log.error("register_failed", agent_id=agent.agent_id, error=str(exc))
            raise HTTPException(status_code=500, detail="Registration failed.") from exc
        _agent_keys[agent.agent_id] = agent.public_key
        log.info("agent_registered", agent_id=agent.agent_id)
        return {"status": "Agent registered successfully", "agent_id": agent.agent_id}

    @app.post("/api/v1/evidence")
    async def receive_evidence(
        request: Request,
        background_tasks: BackgroundTasks,
        x_agent_signature: str = Header(..., min_length=1),
        x_agent_id: str = Header(..., min_length=1),
    ) -> dict[str, Any]:
        settings = _get_settings()

        raw_body = await request.body()
        if len(raw_body) > settings.max_request_bytes:
            evidence_received_total.labels(status="rejected").inc()
            raise HTTPException(status_code=413, detail="Payload too large.")

        pub_key = _agent_keys.get(x_agent_id)
        if not pub_key:
            evidence_received_total.labels(status="rejected").inc()
            raise HTTPException(status_code=401, detail="Unknown agent. Register first.")

        if not verify_rsa_signature(pub_key, raw_body, x_agent_signature):
            log.warning("signature_invalid", agent_id=x_agent_id)
            evidence_received_total.labels(status="rejected").inc()
            raise HTTPException(status_code=401, detail="Cryptographic attestation failed.")

        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            evidence_received_total.labels(status="rejected").inc()
            raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc}") from exc

        # Replay guard: payload must be fresh.
        ts = int(payload.get("timestamp", 0))
        if ts <= 0 or abs(time.time() - ts) > settings.evidence_max_age_seconds:
            evidence_received_total.labels(status="rejected").inc()
            raise HTTPException(
                status_code=401, detail="Stale or missing timestamp (replay guard)."
            )

        # Idempotency: client-supplied IDs are still honored but must be unique.
        evidence_id = str(payload.get("evidence_id") or f"EV-{uuid.uuid4()}")
        if evidence_already_anchored(settings, evidence_id):
            evidence_received_total.labels(status="rejected").inc()
            raise HTTPException(status_code=409, detail=f"Evidence {evidence_id} already anchored.")
        payload["evidence_id"] = evidence_id

        evidence_hash = sha256_hex(payload)

        background_tasks.add_task(
            _process_and_anchor,
            payload,
            evidence_hash,
            x_agent_signature,
        )

        evidence_received_total.labels(status="accepted").inc()
        log.info(
            "evidence_accepted",
            evidence_id=evidence_id,
            agent_id=x_agent_id,
            hash=evidence_hash,
        )
        return {
            "status": "Attestation verified. Anchoring to ledger.",
            "evidence_id": evidence_id,
            "hash": evidence_hash,
        }

    # --- Dashboard ---

    @app.get("/api/v1/dashboard/metrics")
    def dashboard_metrics() -> dict[str, float | int]:
        return fetch_metrics(_get_settings())

    @app.get("/api/v1/dashboard/records")
    def dashboard_records() -> list[dict]:
        return fetch_compliance_records(_get_settings())

    @app.get("/api/v1/dashboard/ledger")
    def dashboard_ledger(limit: int = 100, offset: int = 0) -> dict:
        settings = _get_settings()
        blocks_per_node = fetch_all_blocks(settings, limit=limit, offset=offset)
        # Serialize BlockRow dataclasses to dicts
        out: dict[str, list[dict]] = {}
        for node, rows in blocks_per_node.items():
            out[node] = [
                {
                    "block_number": r.block_number,
                    "timestamp": r.timestamp,
                    "evidence_id": r.evidence_id,
                    "collector_id": r.collector_id,
                    "evidence_hash": r.evidence_hash,
                    "previous_hash": r.previous_hash,
                    "signature": r.signature,
                }
                for r in rows
            ]
        return out

    @app.get("/api/v1/dashboard/verify_integrity")
    def verify_integrity() -> dict[str, Any]:
        settings = _get_settings()
        ledger_hashes = fetch_ledger_hashes(settings)
        results: list[dict] = []
        verified = 0
        total = len(ledger_hashes)

        for ev_id, ledger_hash in ledger_hashes.items():
            file_path = os.path.join(settings.evidence_store_dir, f"{ev_id}.json")
            if not os.path.exists(file_path):
                results.append(
                    {
                        "evidence_id": ev_id,
                        "ledger_hash": ledger_hash,
                        "calculated_hash": "File Missing",
                        "status": "Missing",
                    }
                )
                continue
            try:
                with open(file_path, encoding="utf-8") as f:
                    payload = json.load(f)
                calc = sha256_hex(payload)
                status_label = "Verified" if calc == ledger_hash else "Tampered"
                if status_label == "Verified":
                    verified += 1
                results.append(
                    {
                        "evidence_id": ev_id,
                        "ledger_hash": ledger_hash,
                        "calculated_hash": calc,
                        "status": status_label,
                    }
                )
            except Exception as exc:
                results.append(
                    {
                        "evidence_id": ev_id,
                        "ledger_hash": ledger_hash,
                        "calculated_hash": f"Error: {exc}",
                        "status": "Error",
                    }
                )

        # Also run hash-chain verification across all nodes.
        chain_errors: list[dict] = []
        for db_name in settings.db_nodes:
            for err in verify_chain(db_name):
                chain_errors.append(
                    {
                        "node": err.node,
                        "block_number": err.block_number,
                        "expected_prev_hash": err.expected_prev_hash,
                        "actual_prev_hash": err.actual_prev_hash,
                    }
                )

        return {
            "integrity_score": round(verified / total, 4) if total else 1.0,
            "verified_evidence_count": verified,
            "total_evidence_count": total,
            "results": results,
            "chain_errors": chain_errors,
        }

    # --- Tamper helpers: DEV ONLY ---
    # These are intentionally registered last and gated. In prod they MUST 404
    # rather than 403, to avoid leaking existence.

    def _gate_helpers() -> None:
        settings = _get_settings()
        if not settings.tamper_helpers_enabled:
            raise HTTPException(status_code=404, detail="Not Found")

    @app.post("/api/v1/helper/tamper_file")
    def tamper_file(evidence_id: str) -> dict[str, str]:
        _gate_helpers()
        settings = _get_settings()
        path = os.path.join(settings.evidence_store_dir, f"{evidence_id}.json")
        if not os.path.exists(path):
            raise HTTPException(status_code=404, detail="Evidence file not found.")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        ed = data.setdefault("evidence_data", {})
        ed["firewall_status"] = "Enabled"
        ed["antivirus_status"] = "Active"
        data["tampered_by_attacker"] = True
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
        log.warning("tamper_file_invoked", evidence_id=evidence_id)
        return {"status": "File tampered successfully.", "evidence_id": evidence_id}

    @app.post("/api/v1/helper/tamper_ledger")
    def tamper_ledger(node_index: int, block_number: int) -> dict[str, str]:
        _gate_helpers()
        settings = _get_settings()
        if node_index < 1 or node_index > len(settings.db_nodes):
            raise HTTPException(status_code=400, detail="Invalid node index.")
        db_name = settings.db_nodes[node_index - 1]
        try:
            tamper_block(db_name, block_number)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        log.warning("tamper_ledger_invoked", node_index=node_index, block_number=block_number)
        return {
            "status": f"Ledger block on Node {node_index} tampered successfully.",
            "block_number": str(block_number),
        }


def _process_and_anchor(payload: dict, evidence_hash: str, signature: str) -> None:
    """Background task: persist evidence, replicate block, evaluate compliance."""
    settings = _get_settings()
    evidence_id = payload["evidence_id"]
    collector_id = payload["collector_id"]
    timestamp = payload["timestamp"]
    ev_data = payload["evidence_data"]

    firewall = ev_data["firewall_status"]
    antivirus = ev_data["antivirus_status"]
    password_status = ev_data["password_policy_status"]
    os_version = ev_data["os_version"]

    # Persist evidence file (canonical encoding would be ideal here, but the
    # current dump preserves human readability; sha256_hex() canonicalizes
    # before hashing so audit comparisons remain stable).
    file_path = os.path.join(settings.evidence_store_dir, f"{evidence_id}.json")
    os.makedirs(settings.evidence_store_dir, exist_ok=True)
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4)
    except Exception as exc:
        log.error("evidence_file_write_failed", evidence_id=evidence_id, error=str(exc))
        return

    successes = append_block(
        settings,
        evidence_id=evidence_id,
        collector_id=collector_id,
        evidence_hash=evidence_hash,
        signature=signature,
    )

    if successes < settings.consensus_threshold:
        consensus_failures_total.inc()
        log.error(
            "consensus_failed",
            evidence_id=evidence_id,
            successes=successes,
            threshold=settings.consensus_threshold,
        )

    model = _get_model()
    if model:
        result = model.predict_with_score(firewall, antivirus, password_status, os_version)
        anomaly_status = result.label
        anomaly_detections_total.labels(result=anomaly_status).inc()
    else:
        anomaly_status = "Unknown"

    score = compliance_score(firewall, antivirus, password_status)
    ale = calculate_risk_ale(firewall, antivirus, password_status)

    record = {
        "evidence_id": evidence_id,
        "timestamp": timestamp,
        "collector_id": collector_id,
        "firewall_status": firewall,
        "antivirus_status": antivirus,
        "password_policy_status": password_status,
        "compliance_score": score,
        "risk_ale": ale,
        "anomaly_status": anomaly_status,
    }
    write_compliance_record(settings, record)
    log.info(
        "evidence_processed",
        evidence_id=evidence_id,
        score=score,
        risk_ale=ale,
        anomaly=anomaly_status,
    )


# Module-level app for `uvicorn app.main:app`
app = create_app()
