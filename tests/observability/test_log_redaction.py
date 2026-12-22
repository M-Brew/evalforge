import json
import logging

from app.core.request_context import request_id_var
from app.observability.logging import (
    JsonFormatter,
    RequestContextFilter,
)


def format_record(message="message", exc_info=None, **extra) -> dict:
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg=message,
        args=(),
        exc_info=exc_info,
    )
    for key, value in extra.items():
        setattr(record, key, value)

    RequestContextFilter().filter(record)

    return json.loads(JsonFormatter().format(record))


def test_sensitive_fields_are_redacted():
    result = format_record(
        password="hunter2",
        access_token="eyJ...",
        authorization="Bearer abc",
        openai_api_key="sk-live",
        headers={"Cookie": "session=1", "Accept": "json"},
        experiment_id="exp-1",
        celery_task_id="task-1",
    )

    assert result["password"] == "[REDACTED]"
    assert result["access_token"] == "[REDACTED]"
    assert result["authorization"] == "[REDACTED]"
    assert result["openai_api_key"] == "[REDACTED]"
    assert result["headers"] == {"Cookie": "[REDACTED]", "Accept": "json"}
    assert result["experiment_id"] == "exp-1"
    assert result["celery_task_id"] == "task-1"


def test_credentials_in_messages_and_tracebacks_are_masked():
    try:
        raise RuntimeError(
            "401 for key sk-abcd1234567890XYZ, header Bearer eyJhbGciOi"
        )
    except RuntimeError:
        import sys

        result = format_record(
            "Provider said api_key=sk-secretvalue123 is invalid",
            exc_info=sys.exc_info(),
        )

    assert "sk-secretvalue123" not in result["message"]
    assert "sk-abcd1234567890XYZ" not in result["exception"]
    assert "eyJhbGciOi" not in result["exception"]
    assert "[REDACTED]" in result["exception"]


def test_request_id_is_added_to_records():
    token = request_id_var.set("req-123")

    try:
        result = format_record()
    finally:
        request_id_var.reset(token)

    assert result["request_id"] == "req-123"


def test_records_outside_a_request_have_no_request_id():
    assert "request_id" not in format_record()
