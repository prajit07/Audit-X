"""Tests for app.db (ledger node management, chain verification)."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture()
def db_settings(isolated_env):
    """Return a Settings instance pointing at the isolated temp DBs."""
    from app.config import get_settings

    return get_settings()


class TestInitNodes:
    def test_creates_schema(self, db_settings) -> None:
        from app.db import init_nodes, node_healthy

        init_nodes(db_settings)
        for db_name in db_settings.db_nodes:
            assert Path(db_name).exists()
            assert node_healthy(db_name)

    def test_idempotent(self, db_settings) -> None:
        from app.db import init_nodes

        init_nodes(db_settings)
        init_nodes(db_settings)  # second call should not raise


class TestAppendBlock:
    def test_append_and_chain(self, db_settings) -> None:
        from app.db import _latest_hash, append_block, init_nodes

        init_nodes(db_settings)

        # First block: prev_hash should be genesis
        successes = append_block(
            db_settings,
            evidence_id="EV-1",
            collector_id="A1",
            evidence_hash="hash1",
            signature="sig1",
        )
        assert successes == len(db_settings.db_nodes)

        # Latest hash should now be "hash1"
        for db_name in db_settings.db_nodes:
            assert _latest_hash(db_name) == "hash1"

        # Second block chains from hash1
        append_block(
            db_settings,
            evidence_id="EV-2",
            collector_id="A1",
            evidence_hash="hash2",
            signature="sig2",
        )
        for db_name in db_settings.db_nodes:
            assert _latest_hash(db_name) == "hash2"


class TestEvidenceAlreadyAnchored:
    def test_returns_true_for_existing(self, db_settings) -> None:
        from app.db import append_block, evidence_already_anchored, init_nodes

        init_nodes(db_settings)
        append_block(db_settings, "EV-exists", "A1", "h", "s")
        assert evidence_already_anchored(db_settings, "EV-exists") is True

    def test_returns_false_for_missing(self, db_settings) -> None:
        from app.db import evidence_already_anchored, init_nodes

        init_nodes(db_settings)
        assert evidence_already_anchored(db_settings, "EV-nope") is False


class TestVerifyChain:
    def test_healthy_chain(self, db_settings) -> None:
        from app.db import append_block, init_nodes, verify_chain

        init_nodes(db_settings)
        append_block(db_settings, "EV-1", "A1", "h1", "s1")
        append_block(db_settings, "EV-2", "A1", "h2", "s2")

        for db_name in db_settings.db_nodes:
            errors = verify_chain(db_name)
            assert errors == []

    def test_tampered_chain(self, db_settings) -> None:
        from app.db import append_block, init_nodes, tamper_block, verify_chain

        init_nodes(db_settings)
        append_block(db_settings, "EV-1", "A1", "h1", "s1")
        append_block(db_settings, "EV-2", "A1", "h2", "s2")

        # Tamper block 1 on the first node — block 2's prev_hash will mismatch.
        tamper_block(db_settings.db_nodes[0], 1)
        errors = verify_chain(db_settings.db_nodes[0])
        assert len(errors) >= 1
        assert errors[0].block_number == 2  # block 2 detects the break


class TestConsensusFailure:
    def test_partial_write(self, db_settings, monkeypatch) -> None:
        """If fewer than threshold nodes succeed, it's a consensus failure."""
        from app.db import append_block, init_nodes

        init_nodes(db_settings)

        # Point two nodes at non-existent paths to simulate failure
        bad_nodes = [db_settings.db_nodes[0], "/nonexistent/a.db", "/nonexistent/b.db"]
        monkeypatch.setattr(db_settings, "db_nodes_csv", ",".join(bad_nodes))

        successes = append_block(db_settings, "EV-fail", "A1", "h", "s")
        assert successes == 1  # only the first real node succeeded
        assert successes < db_settings.consensus_threshold
