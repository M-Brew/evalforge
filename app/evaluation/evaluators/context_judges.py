"""
Judge-based retrieval evaluators, for datasets without
reference_doc_ids.

- context_precision: are the retrieved passages relevant, and are
  the relevant ones ranked first?
- context_recall: does the retrieved context contain everything
  the reference answer says?

The judge only gives a verdict per passage or per statement; the
score is computed from those verdicts, so it always agrees with
the details shown.

Both look at the top k passages (option k, default 5), which also
bounds the size of each judge call. An example labelled as having
nothing relevant to retrieve (an empty reference_doc_ids, or
metadata.answerable false) is "not applicable".
"""

from typing import Any

from pydantic import Field

from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.evaluators.base import (
    BaseEvaluator,
    EvaluatorOptions,
)
from app.evaluation.judge import (
    judge_json,
    request_without_context,
)
from app.evaluation.passages import (
    Passage,
    context_passages,
    format_passages,
)


class ContextJudgeOptions(EvaluatorOptions):
    k: int = Field(default=5, ge=1, le=50)
    threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    context_field: str = Field(default="context", min_length=1)


def nothing_to_retrieve(data: EvaluationInput) -> bool:
    return (
        data.relevant_doc_ids == {}
        or data.metadata.get("answerable") is False
    )


class ContextJudgeEvaluator(BaseEvaluator):

    options_model = ContextJudgeOptions

    needs_output = False

    category = "retrieval"
    requirements = ("passages",)
    needs_judge = True

    default_threshold = 0.5

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        k: int = 5,
        threshold: float | None = None,
        context_field: str = "context",
    ):
        self.model = model
        self.api_key = api_key
        self.k = k
        self.threshold = (
            self.default_threshold
            if threshold is None
            else threshold
        )
        self.context_field = context_field

    def _passages(self, data: EvaluationInput) -> list[Passage]:
        return context_passages(
            data,
            self.context_field,
            self.name,
        )[: self.k]

    def check_example(self, data: EvaluationInput) -> None:
        self._passages(data)

    def _nothing_retrieved(self) -> EvaluationOutcome:
        # No judge call: with no passages, nothing is relevant and
        # nothing in the reference answer is supported.
        return EvaluationOutcome(
            evaluator_name=self.name,
            score=0.0,
            passed=self.threshold <= 0.0,
            explanation="No passages were retrieved.",
            details=self._details(),
        )

    def _not_applicable(self) -> EvaluationOutcome:
        return EvaluationOutcome.not_applicable(
            self.name,
            "The example is labelled as having nothing relevant "
            "to retrieve.",
            {"k": self.k, "context_field": self.context_field},
        )

    async def _judge(self, prompt: str) -> dict[str, Any]:
        return await judge_json(
            model=self.model,
            api_key=self.api_key,
            prompt=prompt,
            judge_name=self.name,
        )

    def _details(self, **details: Any) -> dict[str, Any]:
        return {
            "model": self.model,
            "threshold": self.threshold,
            "k": self.k,
            "context_field": self.context_field,
            **details,
        }


class ContextPrecisionEvaluator(ContextJudgeEvaluator):
    """
    The judge marks each passage relevant or not. The score is the
    average precision over the ranks of the relevant passages: 1
    when every relevant passage comes before every irrelevant one,
    lower when irrelevant passages are ranked above relevant ones,
    and 0 when none is relevant.
    """

    name = "context_precision"
    description = (
        "A judge model marks each passage relevant; relevant "
        "passages should be ranked first. No labels needed."
    )

    default_threshold = 0.5

    async def aevaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        passages = self._passages(data)

        if nothing_to_retrieve(data):
            return self._not_applicable()

        if not passages:
            return self._nothing_retrieved()

        reference = (
            f"""
            Reference answer (what a good answer says):
            {data.reference}
            """
            if data.reference
            else ""
        )

        prompt = f"""
            You are evaluating a retrieval system. For each
            retrieved passage, decide whether it is relevant: it
            contains information needed to answer the request.
            A passage on the right topic that does not help answer
            this request is not relevant.

            Request:
            {request_without_context(data, self.context_field)}
            {reference}
            Retrieved passages:
            {format_passages(passages)}

            Return only valid JSON, with one verdict for every
            passage, by its number:
            {{
              "verdicts": [
                {{"passage": 1, "relevant": true, "reason": "..."}}
              ]
            }}
            """

        result = await self._judge(prompt)
        verdicts = parse_verdicts(result, passages, self.name)

        relevant_ranks = [
            passage.rank
            for passage in passages
            if verdicts[passage.rank]["relevant"]
        ]

        score = average_precision(relevant_ranks)

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=score,
            passed=score >= self.threshold,
            explanation=(
                f"{len(relevant_ranks)} of {len(passages)} "
                f"passage(s) relevant; average precision "
                f"{score:.2f}."
            ),
            details=self._details(
                verdicts=[
                    {
                        "rank": passage.rank,
                        "id": passage.id,
                        "relevant": verdicts[passage.rank]["relevant"],
                        "reason": verdicts[passage.rank]["reason"],
                    }
                    for passage in passages
                ],
            ),
        )


class ContextRecallEvaluator(ContextJudgeEvaluator):
    """
    The judge splits the reference answer into statements and
    names the passages, if any, that support each one. The score
    is supported statements / all statements. Needs a reference
    answer.
    """

    name = "context_recall"
    description = (
        "A judge model checks that the passages contain "
        "everything in the reference answer."
    )
    requirements = ("passages", "reference_answer")

    default_threshold = 0.8

    def check_example(self, data: EvaluationInput) -> None:
        super().check_example(data)

        if not nothing_to_retrieve(data) and not data.reference:
            raise ValueError(
                "context_recall requires a reference answer."
            )

    async def aevaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        passages = self._passages(data)

        if nothing_to_retrieve(data):
            return self._not_applicable()

        if not data.reference:
            raise ValueError(
                "context_recall requires a reference answer."
            )

        if not passages:
            return self._nothing_retrieved()

        prompt = f"""
            You are evaluating a retrieval system: whether the
            retrieved passages contain the information in a
            reference answer.

            Request:
            {request_without_context(data, self.context_field)}

            Reference answer:
            {data.reference}

            Retrieved passages:
            {format_passages(passages)}

            Split the reference answer into its factual
            statements. For each one, list the numbers of the
            passages that state it or from which it follows
            directly, or an empty list if no passage does. Do not
            use outside knowledge.

            Return only valid JSON:
            {{
              "statements": [
                {{"statement": "...", "supporting_passages": [1]}}
              ]
            }}
            """

        result = await self._judge(prompt)
        statements = parse_statements(result, passages, self.name)

        if not statements:
            return EvaluationOutcome.not_applicable(
                self.name,
                "The judge found no factual statements in the "
                "reference answer.",
                self._details(statements=[]),
            )

        supported = [
            item for item in statements
            if item["supporting_passages"]
        ]

        score = len(supported) / len(statements)

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=score,
            passed=score >= self.threshold,
            explanation=(
                f"{len(supported)} of {len(statements)} "
                f"statement(s) in the reference answer are "
                f"supported by the retrieved passages."
            ),
            details=self._details(
                statements=statements,
                missing_statements=[
                    item["statement"]
                    for item in statements
                    if not item["supporting_passages"]
                ],
            ),
        )


def average_precision(relevant_ranks: list[int]) -> float:
    """
    Mean of precision@rank over the ranks of relevant passages.
    Ranks are 1-based positions in the list judged.
    """

    if not relevant_ranks:
        return 0.0

    return sum(
        found / rank
        for found, rank in enumerate(sorted(relevant_ranks), start=1)
    ) / len(relevant_ranks)


def parse_verdicts(
    result: dict[str, Any],
    passages: list[Passage],
    judge_name: str,
) -> dict[int, dict[str, Any]]:
    """{rank: {"relevant": bool, "reason": str}}, one per passage."""

    items = result.get("verdicts")

    if not isinstance(items, list):
        raise ValueError(
            f"The {judge_name} judge did not return a list of "
            f"verdicts."
        )

    ranks = {passage.rank for passage in passages}
    verdicts: dict[int, dict[str, Any]] = {}

    for item in items:
        if not isinstance(item, dict):
            raise ValueError(
                f"The {judge_name} judge returned a verdict that "
                f"is not an object."
            )

        rank = item.get("passage")
        relevant = item.get("relevant")

        if not is_passage_number(rank, ranks):
            raise ValueError(
                f"The {judge_name} judge returned a verdict for "
                f"passage {rank!r}, which was not shown."
            )

        if rank in verdicts:
            raise ValueError(
                f"The {judge_name} judge returned two verdicts "
                f"for passage {rank}."
            )

        if not isinstance(relevant, bool):
            raise ValueError(
                f"The {judge_name} judge's verdict for passage "
                f"{rank} has no true/false relevant value."
            )

        verdicts[rank] = {
            "relevant": relevant,
            "reason": str(item.get("reason", "")),
        }

    missing = sorted(ranks - verdicts.keys())

    if missing:
        raise ValueError(
            f"The {judge_name} judge returned no verdict for "
            f"passage(s) {', '.join(map(str, missing))}."
        )

    return verdicts


def parse_statements(
    result: dict[str, Any],
    passages: list[Passage],
    judge_name: str,
) -> list[dict[str, Any]]:

    items = result.get("statements")

    if not isinstance(items, list):
        raise ValueError(
            f"The {judge_name} judge did not return a list of "
            f"statements."
        )

    ranks = {passage.rank for passage in passages}
    statements = []

    for item in items:
        if not isinstance(item, dict):
            raise ValueError(
                f"The {judge_name} judge returned a statement "
                f"that is not an object."
            )

        statement = str(item.get("statement", "")).strip()
        supporting = item.get("supporting_passages", [])

        if not statement:
            continue

        if not isinstance(supporting, list) or not all(
            is_passage_number(rank, ranks) for rank in supporting
        ):
            raise ValueError(
                f"The {judge_name} judge cited passages that were "
                f"not shown, for the statement {statement!r}."
            )

        statements.append({
            "statement": statement,
            "supporting_passages": sorted(set(supporting)),
        })

    return statements


def is_passage_number(value: Any, ranks: set[int]) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value in ranks
    )
