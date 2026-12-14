import json
import logging

from app.observability.logging import JsonFormatter


def test_json_formatter_includes_structured_fields():
    formatter = JsonFormatter()

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg="Experiment started",
        args=(),
        exc_info=None,
    )

    record.experiment_id = "experiment-123"

    result = json.loads(formatter.format(record))

    assert result["level"] == "INFO"
    assert result["message"] == "Experiment started"
    assert result["experiment_id"] == "experiment-123"
    assert "timestamp" in result