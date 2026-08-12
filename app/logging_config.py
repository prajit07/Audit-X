"""Structured logging setup using structlog."""

from __future__ import annotations

import logging
import sys

import structlog

from app.config import Settings


def configure_logging(settings: Settings) -> None:
    """Configure stdlib logging + structlog based on settings.

    - JSON output in prod (machine-parseable, shippable to ELK/Loki)
    - Console renderer with colors in dev
    - Request IDs flow via structlog contextvars (bound in middleware)
    """
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    # Stdlib root logger — used by uvicorn, sqlalchemy, etc.
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
    )

    shared_processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if settings.log_json:
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    structlog.configure(
        processors=[
            *shared_processors,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


from typing import Any

def get_logger(name: str | None = None) -> Any:
    """Return a bound logger. Usage: log = get_logger(__name__)."""
    return structlog.get_logger(name)
