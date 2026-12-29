"""
Calling a judge model, shared by the judge-based evaluators.
"""

import json
from typing import Any

from litellm import acompletion

from app.evaluation.contracts import EvaluationInput


async def judge_json(
    *,
    model: str,
    api_key: str | None,
    prompt: str,
    judge_name: str,
) -> dict[str, Any]:
    """
    Send the prompt to the judge, at temperature 0, and return its
    reply as a JSON object. Raises ValueError for an empty or
    non-object reply; the engine records that as an evaluator
    error.
    """

    response = await acompletion(
        model=model,
        api_key=api_key,
        messages=[
            {
                "role": "user",
                "content": prompt,
            }
        ],
        response_format={
            "type": "json_object",
        },
        temperature=0,
    )

    content = response.choices[0].message.content

    if not content:
        raise ValueError(
            f"The {judge_name} judge returned an empty response."
        )

    try:
        result = json.loads(content)

    except json.JSONDecodeError as exc:
        raise ValueError(
            f"The {judge_name} judge returned invalid JSON."
        ) from exc

    if not isinstance(result, dict):
        raise ValueError(
            f"The {judge_name} judge returned JSON that is not "
            f"an object."
        )

    return result


def request_without_context(
    data: EvaluationInput,
    context_field: str,
) -> str:
    """
    The example's input as JSON, without the context field, so a
    judge prompt that shows the context separately does not
    include it twice.
    """

    request = {
        key: value
        for key, value in data.input_variables.items()
        if key != context_field
    }

    if not request:
        return data.input

    return json.dumps(request, ensure_ascii=False, default=str)
