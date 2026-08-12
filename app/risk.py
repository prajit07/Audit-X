"""Risk engine — Annual Loss Expectancy (ALE) per evidence.

ALE = ARO × SLE. ARO (Annual Rate of Occurrence) and SLE (Single Loss
Expectancy) values are derived from industry references (e.g., IBM Cost of
a Data Breach 2024) and tunable per environment.
"""

from __future__ import annotations

from typing import TypedDict


class RiskEntry(TypedDict):
    aro: float
    sle: float


# Per-control ARO/SLE defaults. Conservative mid-market values in USD.
_DEFAULT_RISK_TABLE: dict[str, RiskEntry] = {
    "firewall": {"aro": 0.4, "sle": 8_000.0},
    "antivirus": {"aro": 0.6, "sle": 12_000.0},
    "password_policy": {"aro": 0.3, "sle": 5_000.0},
}


def calculate_risk_ale(
    firewall: str,
    antivirus: str,
    password_status: str,
    table: dict[str, RiskEntry] | None = None,
) -> float:
    """Sum ALE across all failed controls."""
    table = table or _DEFAULT_RISK_TABLE
    total = 0.0

    if firewall != "Enabled":
        cfg = table["firewall"]
        total += cfg["aro"] * cfg["sle"]
    if antivirus != "Active":
        cfg = table["antivirus"]
        total += cfg["aro"] * cfg["sle"]
    if password_status != "Compliant":
        cfg = table["password_policy"]
        total += cfg["aro"] * cfg["sle"]

    return total


def compliance_score(firewall: str, antivirus: str, password_status: str) -> float:
    """0–100 percent of satisfied controls."""
    satisfied = sum(
        (
            firewall == "Enabled",
            antivirus == "Active",
            password_status == "Compliant",
        )
    )
    return (satisfied / 3.0) * 100.0
