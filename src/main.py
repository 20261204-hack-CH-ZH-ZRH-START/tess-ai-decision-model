"""Entrypoint for tess-ai-decision-model."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from config import Config  # noqa: E402
from infrastructure.logging_redactor import get_structured_logger  # noqa: E402
from interfaces.http_app import create_app  # noqa: E402


def main() -> None:
    """Start Uvicorn ASGI server on configured host and port (default 8084)."""
    config = Config.from_env()
    logger = get_structured_logger(__name__, config.log_level)
    uvicorn = importlib.import_module("uvicorn")
    logger.info(
        "Starting System-One Decision & Conformal Abstention microservice",
        extra={
            "context": {
                "host": config.host,
                "port": config.port,
                "model_id": config.model_id,
                "alpha": config.conformal_alpha,
            }
        },
    )
    uvicorn.run(
        create_app(config),
        host=config.host,
        port=config.port,
        log_level=config.log_level.lower(),
    )


if __name__ == "__main__":
    main()
