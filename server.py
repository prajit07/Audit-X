"""Backwards-compatible entrypoint.

The real application lives in app/. This shim keeps `python server.py`,
`uvicorn server:app`, and `Dockerfile.server` (which does
`COPY server.py .`) working unchanged.
"""

from __future__ import annotations

from app.config import get_settings
from app.logging_config import configure_logging


def main() -> None:
    settings = get_settings()
    configure_logging(settings)
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.server_host,
        port=settings.server_port,
        log_level=settings.log_level.lower(),
        reload=False,
    )


if __name__ == "__main__":
    main()
