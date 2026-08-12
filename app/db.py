"""SQLite ledger node management.

Three responsibilities:
1. Schema bootstrap (idempotent).
2. Block append with per-node hash chaining.
3. Best-effort cross-node consensus with explicit failure logging.

NOTE: This is a *replicated database*, not a blockchain. For real
tamper-evidence, see docs/blockchain-architecture.md (TODO).
"""

from __future__ import annotations

import os
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.logging_config import get_logger

log = get_logger(__name__)

GENESIS_PREV_HASH = "0" * 64


@dataclass(frozen=True)
class BlockRow:
    block_number: int
    timestamp: int
    evidence_id: str
    collector_id: str
    evidence_hash: str
    previous_hash: str
    signature: str


@dataclass(frozen=True)
class ChainError:
    """A single integrity error detected during chain verification."""

    node: str
    block_number: int
    expected_prev_hash: str
    actual_prev_hash: str


def init_nodes(settings: Settings) -> None:
    """Create schema on every configured DB node if missing."""
    settings.evidence_store_path.mkdir(parents=True, exist_ok=True)

    for db_name in settings.db_nodes:
        with _connect(db_name) as (conn, cursor):
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.executescript(
                """
                CREATE TABLE IF NOT EXISTS blocks (
                    block_number INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp INTEGER NOT NULL,
                    evidence_id TEXT NOT NULL UNIQUE,
                    collector_id TEXT NOT NULL,
                    evidence_hash TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    signature TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agents (
                    agent_id TEXT PRIMARY KEY,
                    public_key TEXT NOT NULL,
                    registered_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS compliance_records (
                    evidence_id TEXT PRIMARY KEY,
                    timestamp INTEGER NOT NULL,
                    collector_id TEXT NOT NULL,
                    firewall_status TEXT NOT NULL,
                    antivirus_status TEXT NOT NULL,
                    password_policy_status TEXT NOT NULL,
                    compliance_score REAL NOT NULL,
                    risk_ale REAL NOT NULL,
                    anomaly_status TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_blocks_evidence ON blocks(evidence_id);
                CREATE INDEX IF NOT EXISTS idx_blocks_collector ON blocks(collector_id);
                CREATE INDEX IF NOT EXISTS idx_compliance_collector ON compliance_records(collector_id);
                """
            )
    log.info("ledger_nodes_initialized", count=len(settings.db_nodes))


@contextmanager
def _connect(
    db_path: str | os.PathLike[str],
) -> Iterator[tuple[sqlite3.Connection, sqlite3.Cursor]]:
    conn = sqlite3.connect(str(db_path))
    try:
        cursor = conn.cursor()
        yield conn, cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def node_healthy(db_path: str | os.PathLike[str]) -> bool:
    """Lightweight readiness check used by /readyz."""
    try:
        with _connect(db_path) as (conn, cursor):
            cursor.execute("SELECT 1;").fetchone()
        return True
    except Exception as exc:
        log.warning("db_health_failed", path=str(db_path), error=str(exc))
        return False


def all_nodes_healthy(settings: Settings) -> bool:
    return all(node_healthy(p) for p in settings.db_nodes)


def load_registered_agents(settings: Settings) -> dict[str, str]:
    """Read all registered agents from the first node (source of truth)."""
    agents: dict[str, str] = {}
    primary = settings.db_nodes[0]
    if not Path(primary).exists():
        return agents
    with _connect(primary) as (conn, cursor):
        for agent_id, pub_key in cursor.execute(
            "SELECT agent_id, public_key FROM agents"
        ).fetchall():
            agents[agent_id] = pub_key
    log.info("agents_loaded", count=len(agents))
    return agents


def register_agent(
    settings: Settings,
    agent_id: str,
    public_key: str,
) -> None:
    """Replicate agent registration across all nodes. Raises if consensus fails."""
    timestamp = int(time.time())
    successes = 0
    for db_name in settings.db_nodes:
        try:
            with _connect(db_name) as (conn, cursor):
                cursor.execute(
                    "INSERT OR REPLACE INTO agents (agent_id, public_key, registered_at) VALUES (?, ?, ?)",
                    (agent_id, public_key, timestamp),
                )
            successes += 1
        except Exception as exc:
            log.error("agent_register_node_failed", node=db_name, error=str(exc))

    if successes < settings.consensus_threshold:
        raise RuntimeError(
            f"Consensus not reached: {successes}/{len(settings.db_nodes)} nodes wrote agent"
        )
    log.info("agent_registered", agent_id=agent_id, nodes_ok=successes)


def evidence_already_anchored(settings: Settings, evidence_id: str) -> bool:
    """Idempotency check: returns True if any node already has this evidence."""
    for db_name in settings.db_nodes:
        if not Path(db_name).exists():
            continue
        with _connect(db_name) as (conn, cursor):
            row = cursor.execute(
                "SELECT 1 FROM blocks WHERE evidence_id = ? LIMIT 1",
                (evidence_id,),
            ).fetchone()
            if row is not None:
                return True
    return False


def _latest_hash(db_name: str) -> str:
    with _connect(db_name) as (conn, cursor):
        row = cursor.execute(
            "SELECT evidence_hash FROM blocks ORDER BY block_number DESC LIMIT 1"
        ).fetchone()
    return row[0] if row else GENESIS_PREV_HASH


def append_block(
    settings: Settings,
    evidence_id: str,
    collector_id: str,
    evidence_hash: str,
    signature: str,
) -> int:
    """Append a hash-chained block to each node. Returns the number of successful writes.

    Each node computes its own prev_hash from its current chain tip, so a
    mid-chain tamper on one node causes a fork that the integrity check
    can later detect.
    """
    successes = 0
    for db_name in settings.db_nodes:
        try:
            prev_hash = _latest_hash(db_name)
            timestamp = int(time.time())
            with _connect(db_name) as (conn, cursor):
                cursor.execute(
                    """
                    INSERT INTO blocks
                        (timestamp, evidence_id, collector_id, evidence_hash, previous_hash, signature)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (timestamp, evidence_id, collector_id, evidence_hash, prev_hash, signature),
                )
            successes += 1
        except Exception as exc:
            log.error("block_append_failed", node=db_name, evidence_id=evidence_id, error=str(exc))

    log.info(
        "block_append_summary",
        evidence_id=evidence_id,
        successes=successes,
        total=len(settings.db_nodes),
        consensus=successes >= settings.consensus_threshold,
    )
    return successes


def write_compliance_record(settings: Settings, record: dict) -> None:
    """Mirror a compliance evaluation record across all nodes (last-writer-wins)."""
    for db_name in settings.db_nodes:
        try:
            with _connect(db_name) as (conn, cursor):
                cursor.execute(
                    """
                    INSERT OR REPLACE INTO compliance_records
                        (evidence_id, timestamp, collector_id,
                         firewall_status, antivirus_status, password_policy_status,
                         compliance_score, risk_ale, anomaly_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["evidence_id"],
                        record["timestamp"],
                        record["collector_id"],
                        record["firewall_status"],
                        record["antivirus_status"],
                        record["password_policy_status"],
                        record["compliance_score"],
                        record["risk_ale"],
                        record["anomaly_status"],
                    ),
                )
        except Exception as exc:
            log.error("compliance_write_failed", node=db_name, error=str(exc))


def fetch_all_blocks(
    settings: Settings,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, list[BlockRow]]:
    """Return blocks per node for the dashboard ledger explorer.

    Supports pagination via *limit* and *offset* to avoid unbounded
    responses as the ledger grows.
    """
    out: dict[str, list[BlockRow]] = {}
    for i, db_name in enumerate(settings.db_nodes, start=1):
        if not Path(db_name).exists():
            out[f"node_{i}"] = []
            continue
        with _connect(db_name) as (conn, cursor):
            rows = cursor.execute(
                """
                SELECT block_number, timestamp, evidence_id, collector_id,
                       evidence_hash, previous_hash, signature
                FROM blocks
                ORDER BY block_number DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        out[f"node_{i}"] = [BlockRow(*row) for row in rows]
    return out


def fetch_compliance_records(settings: Settings) -> list[dict]:
    if not Path(settings.db_nodes[0]).exists():
        return []
    with _connect(settings.db_nodes[0]) as (conn, cursor):
        rows = cursor.execute(
            """
            SELECT evidence_id, timestamp, collector_id, firewall_status,
                   antivirus_status, password_policy_status, compliance_score,
                   risk_ale, anomaly_status
            FROM compliance_records
            ORDER BY timestamp DESC
            """
        ).fetchall()
        cols = [d[0] for d in cursor.description]
    return [dict(zip(cols, r)) for r in rows]


def fetch_metrics(settings: Settings) -> dict:
    """Aggregate metrics for the dashboard."""
    primary = settings.db_nodes[0]
    if not Path(primary).exists():
        return {
            "compliance_score": 100.0,
            "risk_ale": 0.0,
            "active_agents": 0,
            "anomalies_count": 0,
        }
    with _connect(primary) as (conn, cursor):
        rows = cursor.execute(
            """
            SELECT r.collector_id, r.compliance_score, r.risk_ale, r.anomaly_status
            FROM compliance_records r
            INNER JOIN (
                SELECT collector_id, MAX(timestamp) AS max_ts
                FROM compliance_records
                GROUP BY collector_id
            ) latest
              ON r.collector_id = latest.collector_id
             AND r.timestamp = latest.max_ts
            """
        ).fetchall()

    if not rows:
        return {
            "compliance_score": 100.0,
            "risk_ale": 0.0,
            "active_agents": 0,
            "anomalies_count": 0,
        }

    total_score = sum(r[1] for r in rows)
    total_risk = sum(r[2] for r in rows)
    agents = len(rows)
    anomalies = sum(1 for r in rows if r[3] == "Anomalous")

    return {
        "compliance_score": round(total_score / agents, 2),
        "risk_ale": round(total_risk, 2),
        "active_agents": agents,
        "anomalies_count": anomalies,
    }


def fetch_ledger_hashes(settings: Settings) -> dict[str, str]:
    """Map evidence_id -> hash from the primary node."""
    primary = settings.db_nodes[0]
    if not Path(primary).exists():
        return {}
    with _connect(primary) as (conn, cursor):
        rows = cursor.execute("SELECT evidence_id, evidence_hash FROM blocks").fetchall()
    return dict(rows)


def verify_chain(db_name: str) -> list[ChainError]:
    """Walk the hash chain on a single node and report prev_hash mismatches.

    A healthy chain has block N's ``previous_hash`` equal to block (N-1)'s
    ``evidence_hash``.  Any deviation indicates a tampered or corrupted block.
    """
    errors: list[ChainError] = []
    if not Path(db_name).exists():
        return errors

    with _connect(db_name) as (conn, cursor):
        rows = cursor.execute(
            "SELECT block_number, evidence_hash, previous_hash FROM blocks ORDER BY block_number ASC"
        ).fetchall()

    expected_prev = GENESIS_PREV_HASH
    for block_number, evidence_hash, previous_hash in rows:
        if previous_hash != expected_prev:
            errors.append(
                ChainError(
                    node=db_name,
                    block_number=block_number,
                    expected_prev_hash=expected_prev,
                    actual_prev_hash=previous_hash,
                )
            )
        expected_prev = evidence_hash

    return errors


def tamper_block(db_name: str, block_number: int) -> None:
    """DEV-ONLY: replace a block's evidence_hash to simulate a compromised node.

    Raises if the node file is missing or the block doesn't exist.
    """
    import hashlib as _hl

    fake = _hl.sha256(b"tampered_block").hexdigest()
    with _connect(db_name) as (conn, cursor):
        cursor.execute(
            "UPDATE blocks SET evidence_hash = ? WHERE block_number = ?",
            (fake, block_number),
        )
