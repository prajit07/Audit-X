"""Prometheus metrics definitions.

All application metrics are defined here as module-level singletons.
The ``metrics_route`` function exposes them at ``/metrics`` in the
Prometheus text exposition format.
"""

from __future__ import annotations

from fastapi import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

# Use a custom registry to avoid cluttering with default process/platform
# collectors that are not useful in a containerised deployment.
REGISTRY = CollectorRegistry()

evidence_received_total = Counter(
    "evidence_received_total",
    "Total evidence submissions received",
    labelnames=["status"],  # "accepted", "rejected"
    registry=REGISTRY,
)

request_duration_seconds = Histogram(
    "request_duration_seconds",
    "HTTP request duration in seconds",
    labelnames=["method", "endpoint", "status_code"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=REGISTRY,
)

anomaly_detections_total = Counter(
    "anomaly_detections_total",
    "ML anomaly detection results",
    labelnames=["result"],  # "Normal", "Anomalous"
    registry=REGISTRY,
)

consensus_failures_total = Counter(
    "consensus_failures_total",
    "Number of block-append operations that failed consensus",
    registry=REGISTRY,
)


def metrics_route() -> Response:
    """FastAPI route handler for ``GET /metrics``."""
    body = generate_latest(REGISTRY)
    return Response(content=body, media_type=CONTENT_TYPE_LATEST)
