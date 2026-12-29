"""
Passages: the context a RAG application gives the model.

A dataset can hold context as plain text, or as the passages a
retriever returned, in rank order:

    "context": [
        {"id": "bundles-02", "text": "The 10GB bundle ..."},
        {"id": "roaming-01", "text": "Roaming calls ..."}
    ]

Every evaluator that reads context goes through this module, so
they all agree on what a passage is, and passages supplied some
other way (such as by a live retrieval endpoint, later) only need
to fill EvaluationInput.retrieved_contexts.
"""

import json
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from app.evaluation.contracts import EvaluationInput


class Passage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The document or chunk identifier, matched against an
    # example's reference_doc_ids. Optional: plain-text context has
    # none, and only the rank-based retrieval evaluators need it.
    id: str | None = None

    text: str

    # 1-based position in the order the retriever returned.
    rank: int

    score: float | None = None


def to_passages(value: Any) -> list[Passage]:
    """
    Read a context value as passages, in rank order.

    A string is one passage. A list holds one passage per item:
    a string, or an object with "text" (or "content") and,
    optionally, "id" and "score".
    """

    if value is None:
        return []

    if isinstance(value, str):
        return [Passage(text=value, rank=1)] if value.strip() else []

    if isinstance(value, list):
        return [
            to_passage(item, rank)
            for rank, item in enumerate(value, start=1)
        ]

    raise ValueError(
        "Context must be text or a list of passages, not "
        f"{type(value).__name__}."
    )


def to_passage(item: Any, rank: int) -> Passage:
    if isinstance(item, str):
        return Passage(text=item, rank=rank)

    if not isinstance(item, dict):
        raise ValueError(
            f"Passage {rank} must be text or an object, not "
            f"{type(item).__name__}."
        )

    text = next(
        (
            item[key]
            for key in ("text", "content")
            if isinstance(item.get(key), str)
        ),
        None,
    )

    if text is None:
        raise ValueError(
            f"Passage {rank} has no text: give it a \"text\" "
            f"or \"content\" key."
        )

    passage_id = item.get("id")

    if passage_id is not None and not isinstance(passage_id, (str, int)):
        raise ValueError(
            f"Passage {rank} has an id that is not text or a number."
        )

    score = item.get("score")

    if isinstance(score, bool) or not isinstance(score, (int, float)):
        score = None

    return Passage(
        id=None if passage_id is None else str(passage_id),
        text=text,
        rank=rank,
        score=score,
    )


def relevance_grades(
    reference_doc_ids: list[str] | dict[str, float] | None,
) -> dict[str, float] | None:
    """
    An example's reference_doc_ids as {id: grade}: a list gives
    each id a grade of 1, and ids graded 0 are left out, since
    they are not relevant. None (unlabelled) stays None.
    """

    if reference_doc_ids is None:
        return None

    if isinstance(reference_doc_ids, dict):
        return {
            str(doc_id): float(grade)
            for doc_id, grade in reference_doc_ids.items()
            if grade > 0
        }

    return {str(doc_id): 1.0 for doc_id in reference_doc_ids}


def format_passages(passages: list[Passage]) -> str:
    """Numbered passages, as shown to the model or a judge."""

    return "\n\n".join(
        f"[{passage.rank}] {passage.text}"
        for passage in passages
    )


def format_context(value: Any) -> str:
    """
    Render a context value as text: a string unchanged, a list as
    numbered passages, anything else as JSON. Used by the
    `passages` template filter and the faithfulness judge.
    """

    if isinstance(value, str):
        return value

    if isinstance(value, list):
        return format_passages(to_passages(value))

    return json.dumps(value, ensure_ascii=False, default=str)


def context_passages(
    data: "EvaluationInput",
    context_field: str,
    evaluator_name: str,
) -> list[Passage]:
    """
    The passages the model was shown for this example.

    Passages supplied on the evaluation input (by an endpoint
    target) are used as they are, even if there are none: an
    endpoint that retrieved nothing is a retrieval failure to
    score, not a dataset problem. Otherwise the passages come from
    the example's input[context_field], and having none raises,
    naming the field.
    """

    if data.retrieved_contexts is not None:
        return data.retrieved_contexts

    passages = to_passages(
        data.input_variables.get(context_field)
    )

    if not passages:
        raise ValueError(
            f"{evaluator_name} requires input.{context_field}: "
            f"the context the model was shown. Set the "
            f"evaluator's context_field if the prompt template "
            f"uses a different variable."
        )

    return passages
