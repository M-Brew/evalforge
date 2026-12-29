import types
import typing
from typing import Any

from annotated_types import Ge, Gt, Le, Lt
from pydantic.fields import FieldInfo

from app.core.config import settings
from app.evaluation import create_evaluation_engine
from app.evaluation.evaluators.base import BaseEvaluator


# Judge evaluators are only registered when a judge model is
# set. To describe them either way, the listing builds a registry
# with this placeholder; it is never called.
_DESCRIBE_ONLY_JUDGE = "describe-only"

_CATEGORY_ORDER = {"reference": 0, "generation": 1, "retrieval": 2}


def _option_type(annotation: Any) -> str:
    # Optional[X] -> X
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        args = [
            arg for arg in typing.get_args(annotation)
            if arg is not type(None)
        ]
        if len(args) == 1:
            annotation = args[0]

    if typing.get_origin(annotation) in (list, tuple):
        return "string_list"

    if annotation is bool:
        return "boolean"

    if annotation is int:
        return "integer"

    if annotation is float:
        return "number"

    return "string"


def _bounds(field: FieldInfo) -> tuple[float | None, float | None]:
    minimum = maximum = None

    for constraint in field.metadata:
        if isinstance(constraint, (Ge, Gt)):
            minimum = getattr(constraint, "ge", None)
            if minimum is None:
                minimum = constraint.gt
        elif isinstance(constraint, (Le, Lt)):
            maximum = getattr(constraint, "le", None)
            if maximum is None:
                maximum = constraint.lt

    return minimum, maximum


def describe_evaluator(
    evaluator: BaseEvaluator,
    *,
    judge_configured: bool,
) -> dict[str, Any]:

    defaults = evaluator.option_defaults()
    options = []

    for name, field in evaluator.options_model.model_fields.items():
        minimum, maximum = _bounds(field)

        options.append({
            "name": name,
            "type": _option_type(field.annotation),
            "default": defaults.get(name),
            "minimum": minimum,
            "maximum": maximum,
        })

    return {
        "name": evaluator.name,
        "category": evaluator.category,
        "description": evaluator.description,
        "needs_output": evaluator.needs_output,
        "needs_judge": evaluator.needs_judge,
        "available": judge_configured or not evaluator.needs_judge,
        "requirements": list(evaluator.requirements),
        "options": options,
    }


def list_evaluators(
    judge_model: str | None = None,
) -> dict[str, Any]:
    """
    Every evaluator this server knows, with what it needs and the
    options it accepts. Judge evaluators are listed even when no
    judge model is configured, marked unavailable.
    """

    if judge_model is None:
        judge_model = settings.judge_model

    judge_configured = bool(judge_model)

    registry = create_evaluation_engine(
        judge_model=_DESCRIBE_ONLY_JUDGE,
    ).registry

    evaluators = [
        describe_evaluator(
            registry.get(name),
            judge_configured=judge_configured,
        )
        for name in registry.list_names()
    ]

    evaluators.sort(
        key=lambda item: (
            _CATEGORY_ORDER.get(item["category"], 99),
            item["name"],
        )
    )

    return {
        "judge_configured": judge_configured,
        "evaluators": evaluators,
    }
