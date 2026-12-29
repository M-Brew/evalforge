import csv
import io
import json
from typing import Any

from pydantic import ValidationError

from app.core.exceptions import (
    ValidationError as ApplicationValidationError,
)
from app.schemas.datasets import DatasetExampleCreate


MAX_EXAMPLES_PER_IMPORT = 10_000


class DatasetImportError(ApplicationValidationError):
    code = "DATASET_IMPORT_INVALID"


def parse_input(
    value: Any,
) -> dict[str, Any]:

    if isinstance(value, dict):
        return value

    if isinstance(value, str):

        value = value.strip()

        if not value:
            raise ValueError(
                "Input cannot be empty."
            )

        # Allow a JSON object encoded as a string.
        if value.startswith("{"):

            try:
                parsed = json.loads(value)

                if isinstance(parsed, dict):
                    return parsed

            except json.JSONDecodeError:
                pass

        # Otherwise treat it as plain text.
        return {
            "text": value,
        }

    raise ValueError(
        "Input must be a JSON object or string."
    )


def parse_metadata(
    value: Any,
) -> dict[str, Any]:

    if value is None or value == "":
        return {}

    if isinstance(value, dict):
        return value

    if isinstance(value, str):

        try:
            parsed = json.loads(value)

        except json.JSONDecodeError as exc:
            raise ValueError(
                "Metadata must contain valid JSON."
            ) from exc

        if not isinstance(parsed, dict):
            raise ValueError(
                "Metadata must be a JSON object."
            )

        return parsed

    raise ValueError(
        "Metadata must be a JSON object."
    )


def parse_reference_doc_ids(
    value: Any,
) -> Any:
    """
    In a CSV file the column holds JSON text: a list of ids or
    an object of {id: grade}. An empty cell means not labelled.
    """

    if value is None or value == "":
        return None

    if isinstance(value, str):

        try:
            return json.loads(value)

        except json.JSONDecodeError as exc:
            raise ValueError(
                "reference_doc_ids must be a JSON list of ids "
                "or an object of {id: grade}."
            ) from exc

    return value


def validate_row(
    row: dict[str, Any],
    row_number: int,
) -> DatasetExampleCreate:

    try:
        normalised = {
            **row,
            "input": parse_input(row.get("input")),
            "metadata": parse_metadata(
                row.get("metadata", {})
            ),
            "reference_doc_ids": parse_reference_doc_ids(
                row.get("reference_doc_ids")
            ),
        }

        return DatasetExampleCreate.model_validate(
            normalised
        )

    except (ValueError, ValidationError) as exc:

        raise DatasetImportError(
            f"Invalid row {row_number}: {exc}"
        ) from exc


def parse_jsonl(
    content: str,
) -> list[DatasetExampleCreate]:

    examples = []

    for line_number, line in enumerate(
        content.splitlines(),
        start=1,
    ):

        if not line.strip():
            continue

        try:
            row = json.loads(line)

        except json.JSONDecodeError as exc:
            raise DatasetImportError(
                f"Invalid JSON on line {line_number}: "
                f"{exc.msg}"
            ) from exc

        if not isinstance(row, dict):
            raise DatasetImportError(
                f"Line {line_number} must contain "
                "a JSON object."
            )

        example = validate_row(
            row,
            line_number,
        )

        examples.append(example)

        if len(examples) > MAX_EXAMPLES_PER_IMPORT:
            raise DatasetImportError(
                "Import exceeds the maximum of "
                f"{MAX_EXAMPLES_PER_IMPORT} examples."
            )

    if not examples:
        raise DatasetImportError(
            "The uploaded file contains no examples."
        )

    return examples


def parse_csv(
    content: str,
) -> list[DatasetExampleCreate]:

    reader = csv.DictReader(
        io.StringIO(content)
    )

    if not reader.fieldnames or "input" not in reader.fieldnames:
        raise DatasetImportError(
            "CSV must contain an input column."
        )

    examples = []

    for row_number, row in enumerate(
        reader,
        start=2,
    ):

        example = validate_row(
            row,
            row_number,
        )

        examples.append(example)

        if len(examples) > MAX_EXAMPLES_PER_IMPORT:
            raise DatasetImportError(
                "Import exceeds the maximum of "
                f"{MAX_EXAMPLES_PER_IMPORT} examples."
            )

    if not examples:
        raise DatasetImportError(
            "The uploaded file contains no examples."
        )

    return examples


def parse_dataset_file(
    filename: str,
    file_content: bytes,
) -> list[DatasetExampleCreate]:

    try:
        content = file_content.decode("utf-8-sig")

    except UnicodeDecodeError as exc:
        raise DatasetImportError(
            "The uploaded file must use UTF-8 encoding."
        ) from exc

    extension = filename.lower().rsplit(".", 1)[-1]

    if extension == "jsonl":
        examples = parse_jsonl(content)

    elif extension == "csv":
        examples = parse_csv(content)

    else:
        raise DatasetImportError(
            "Unsupported file format. "
            "Upload a CSV or JSONL file."
        )

    external_ids = [
        example.external_id
        for example in examples
        if example.external_id is not None
    ]

    if len(external_ids) != len(set(external_ids)):
        raise DatasetImportError(
            "The file contains duplicate external IDs."
        )

    return examples