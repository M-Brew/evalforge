import json
import logging
import re
import sys

from datetime import datetime, timezone
from typing import Any

from app.core.request_context import get_request_id


# Structured fields whose names contain one of these are never
# written out. Prompts and model outputs are not logged at all:
# they may contain customer data.
SENSITIVE_KEY_PARTS = (
    "password",
    "secret",
    "token",
    "authorization",
    "api_key",
    "apikey",
    "cookie",
    "credential",
)

# Exception messages from HTTP clients and providers sometimes
# echo credentials. These patterns are masked in messages and
# tracebacks.
_SENSITIVE_PATTERNS = (
    # Authorization: Bearer <token>
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
    # Provider keys such as sk-..., sk-ant-...
    re.compile(r"\b(sk-[A-Za-z0-9_-]{4})[A-Za-z0-9_-]{8,}"),
    # key=value pairs in URLs and messages.
    re.compile(
        r"(?i)((?:api[_-]?key|password|secret|token)[\"']?\s*[:=]\s*[\"']?)"
        r"[^\s\"'&,]+"
    ),
)

REDACTED = "[REDACTED]"

# Identifiers that are safe to log even if a future
# SENSITIVE_KEY_PARTS entry would match them.
_ALLOWED_KEYS = frozenset({"celery_task_id", "task_id", "request_id"})


def is_sensitive_key(key: str) -> bool:
    if key in _ALLOWED_KEYS:
        return False

    lowered = key.lower()

    return any(part in lowered for part in SENSITIVE_KEY_PARTS)


def redact_text(text: str) -> str:
    for pattern in _SENSITIVE_PATTERNS:
        text = pattern.sub(lambda m: m.group(1) + REDACTED, text)

    return text


def redact_value(key: str, value: Any) -> Any:
    if is_sensitive_key(key):
        return REDACTED

    if isinstance(value, dict):
        return {k: redact_value(str(k), v) for k, v in value.items()}

    if isinstance(value, str):
        return redact_text(value)

    return value


class RequestContextFilter(logging.Filter):
    """Adds the current request ID to every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "request_id", None) is None:
            request_id = get_request_id()

            if request_id is not None:
                record.request_id = request_id

        return True


class JsonFormatter(logging.Formatter):
    """
    Formats log records as JSON.

    This makes logs easier to search and aggregate
    in production logging systems: by request_id,
    experiment_id, celery_task_id, provider or status.
    """

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }

        # Include additional structured fields.
        reserved = {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "taskName",
        }

        for key, value in record.__dict__.items():
            if key not in reserved and not key.startswith("_"):
                log_data[key] = redact_value(key, value)

        if record.exc_info:
            log_data["exception"] = redact_text(
                self.formatException(record.exc_info)
            )

        return json.dumps(log_data, default=str)


def configure_logging(level: str = "INFO") -> None:
    """
    Configure application-wide structured logging.
    """

    # The process's real stdout: in Celery pool processes,
    # sys.stdout is a proxy that feeds back into logging, so
    # records written to it would loop and be dropped.
    handler = logging.StreamHandler(sys.__stdout__ or sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestContextFilter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level.upper())
