"""Tests for app.risk (compliance score + ALE)."""

from __future__ import annotations


def test_compliant_score_is_100() -> None:
    from app.risk import compliance_score

    assert compliance_score("Enabled", "Active", "Compliant") == 100.0


def test_partial_compliance() -> None:
    from app.risk import compliance_score

    # 2/3 satisfied -> 66.66%
    score = compliance_score("Enabled", "Active", "Non-Compliant")
    assert round(score, 2) == 66.67


def test_zero_ale_when_all_compliant() -> None:
    from app.risk import calculate_risk_ale

    assert calculate_risk_ale("Enabled", "Active", "Compliant") == 0.0


def test_ale_per_failed_control() -> None:
    from app.risk import calculate_risk_ale

    # Firewall disabled: 0.4 * 8000 = 3200
    assert calculate_risk_ale("Disabled", "Active", "Compliant") == 3200.0
    # AV inactive: 0.6 * 12000 = 7200
    assert calculate_risk_ale("Enabled", "Inactive", "Compliant") == 7200.0
    # Password non-compliant: 0.3 * 5000 = 1500
    assert calculate_risk_ale("Enabled", "Active", "Non-Compliant") == 1500.0


def test_ale_all_failed() -> None:
    from app.risk import calculate_risk_ale

    assert calculate_risk_ale("Disabled", "Inactive", "Non-Compliant") == 3200.0 + 7200.0 + 1500.0
