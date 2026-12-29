import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.http_target import (
    HttpTargetAdapter,
    TargetAdapter,
    TargetError,
    TargetRequest,
)
from app.adapters.target_config import HttpTarget
from app.core.exceptions import NotFoundError
from app.models.entities import DatasetExample
from app.services.authorization import (
    DatasetVersionNotFoundError,
    get_owned_dataset_version,
)


# Characters of an unreadable response shown by a target test.
MAX_RESPONSE_EXCERPT_CHARACTERS = 2000


class DatasetExampleNotFoundError(NotFoundError):
    code = "DATASET_EXAMPLE_NOT_FOUND"


def try_target(
    db: Session,
    *,
    target: HttpTarget,
    project_id: UUID,
    dataset_version_id: UUID,
    owner_id: UUID,
    example_id: UUID | None = None,
    adapter: TargetAdapter | None = None,
) -> dict:
    """
    Call the endpoint once, with one example of the dataset
    version, and return what an experiment would read from the
    response. For checking a target, and above all its response
    mapping, before running an experiment.

    Not retried, so a failure is reported at once. The call goes
    through the same URL checks as an experiment's.
    """

    try:
        get_owned_dataset_version(
            db,
            dataset_version_id,
            owner_id,
            project_id=project_id,
        )
    except DatasetVersionNotFoundError as exc:
        raise DatasetVersionNotFoundError(
            "Dataset version does not exist in this project."
        ) from exc

    statement = select(DatasetExample).where(
        DatasetExample.dataset_version_id == dataset_version_id
    )

    if example_id is not None:
        statement = statement.where(DatasetExample.id == example_id)

    example = db.scalars(
        statement.order_by(DatasetExample.created_at).limit(1)
    ).first()

    if example is None:
        raise DatasetExampleNotFoundError(
            "The example does not exist in this dataset version."
        )

    adapter = adapter or HttpTargetAdapter(max_retries=1)

    result = {
        "example_id": example.id,
        "external_id": example.external_id,
    }

    try:
        response = adapter.call(
            TargetRequest(
                target=target,
                input=example.input,
                example_id=example.external_id,
                idempotency_key=f"target-test-{example.id}",
            )
        )

    except TargetError as exc:
        return {
            **result,
            "ok": False,
            "error": str(exc),
            "response_excerpt": excerpt(exc.body),
        }

    return {
        **result,
        "ok": True,
        "latency_ms": response.latency_ms,
        "answer": response.answer,
        "contexts": response.contexts,
        "input_tokens": response.input_tokens,
        "output_tokens": response.output_tokens,
        "estimated_cost": response.estimated_cost,
    }


def excerpt(body) -> str | None:
    if body is None:
        return None

    text = json.dumps(body, ensure_ascii=False, default=str, indent=2)

    if len(text) > MAX_RESPONSE_EXCERPT_CHARACTERS:
        return text[:MAX_RESPONSE_EXCERPT_CHARACTERS] + "\n..."

    return text
