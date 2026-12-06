"""Structured JSON logger with automatic secret and API-key redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

REDACTED_MASK = "[REDACTED]"
_SECRET_KEYS = frozenset(
    {
        "password",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "proxy-authorization",
        "api_key",
        "apikey",
        "google_api_key",
        "x-api-key",
        "x-goog-api-key",
        "secret",
        "client_secret",
        "private_key",
        "mnemonic",
        "seed",
        "cookie",
        "set-cookie",
    }
)
_KEY_PATTERN = re.compile(r"(?i)\b(bearer\s+[A-Za-z0-9._\-+/=]{8,}|AIza[0-9A-Za-z\-_]{16,})")


def redact_value(key: str | None, value: Any) -> Any:
    """Recursively redact sensitive keys and credential patterns before logging."""
    if key and (key.lower() in _SECRET_KEYS or key.lower().replace("-", "_") in _SECRET_KEYS):
        return REDACTED_MASK
    if isinstance(value, dict):
        return {str(k): redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(None, v) for v in value]
    if isinstance(value, str):
        return _KEY_PATTERN.sub(REDACTED_MASK, value)
    return value


class RedactingJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_value(None, record.getMessage()),
        }
        ctx = getattr(record, "context", None)
        if isinstance(ctx, dict):
            payload["context"] = redact_value(None, ctx)
        return json.dumps(payload, ensure_ascii=False)


def get_structured_logger(name: str, level: str = "INFO") -> logging.Logger:
    """Create or retrieve a structured JSON logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(RedactingJsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger
