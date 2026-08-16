"""Structured-capable logging aligned with the existing Python services."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.core.config import AppSettings
from app.core.request_context import get_correlation_id, get_request_id

_STANDARD = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__)


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id() or "N/A"
        record.correlation_id = get_correlation_id() or "N/A"
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "requestId": getattr(record, "request_id", "N/A"),
            "correlationId": getattr(record, "correlation_id", "N/A"),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD and key not in {"request_id", "correlation_id"}:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, separators=(",", ":"))


def setup_logging(settings: AppSettings) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(ContextFilter())
    if settings.LOG_JSON:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(name)s "
                "[req=%(request_id)s corr=%(correlation_id)s] - %(message)s"
            )
        )
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.LOG_LEVEL)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
