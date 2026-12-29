"""
Rank-based retrieval evaluators.

Each one compares the passages the model was shown, in rank
order, with the example's reference_doc_ids. They make no model
calls, so they are fast, free and give the same result every time.

How passages are counted:

- Only the top k passages are considered (option k, default 5).
- Several passages with the same id (for example, chunks of one
  document) count once, at the rank of the first. A duplicate
  still takes up a slot in the top k.
- Every passage needs an id, so it can be matched.

An example labelled with no relevant passages (an empty
reference_doc_ids, as for an unanswerable question) has nothing to
retrieve: the result is "not applicable", not a pass or fail. An
unlabelled example (no reference_doc_ids) is an evaluator error.
"""

import math
from dataclasses import dataclass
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
from app.evaluation.passages import context_passages


class RetrievalOptions(EvaluatorOptions):
    k: int = Field(default=5, ge=1, le=1000)
    threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    context_field: str = Field(default="context", min_length=1)


@dataclass(frozen=True)
class Ranking:
    """The top-k passages, reduced to what the metrics need."""

    k: int

    # Unique ids in the top k, in order, with the 1-based rank of
    # each one's first passage.
    ranked: list[tuple[str, int]]

    # {id: grade} for the relevant ids (grade > 0).
    relevance: dict[str, float]

    @property
    def retrieved_relevant(self) -> list[str]:
        return [
            doc_id
            for doc_id, _ in self.ranked
            if doc_id in self.relevance
        ]

    @property
    def missed(self) -> list[str]:
        retrieved = {doc_id for doc_id, _ in self.ranked}

        return [
            doc_id
            for doc_id in self.relevance
            if doc_id not in retrieved
        ]


class RetrievalEvaluator(BaseEvaluator):
    """Shared behaviour; subclasses define score()."""

    options_model = RetrievalOptions

    needs_output = False

    category = "retrieval"
    requirements = ("reference_doc_ids",)

    default_threshold = 0.5

    def __init__(
        self,
        k: int = 5,
        threshold: float | None = None,
        context_field: str = "context",
    ):
        self.k = k
        self.threshold = (
            self.default_threshold
            if threshold is None
            else threshold
        )
        self.context_field = context_field

    def score(self, ranking: Ranking) -> float:
        raise NotImplementedError

    def describe(self, ranking: Ranking, score: float) -> str:
        found = len(ranking.retrieved_relevant)
        total = len(ranking.relevance)

        return (
            f"{found} of {total} relevant passage(s) in the top "
            f"{ranking.k}; {self.name} {score:.2f}."
        )

    def check_example(self, data: EvaluationInput) -> None:
        self._ranking(data)

    def _ranking(self, data: EvaluationInput) -> Ranking | None:
        """The ranking, or None if no passage is relevant."""

        if data.relevant_doc_ids is None:
            raise ValueError(
                f"{self.name} requires reference_doc_ids on the "
                f"example: the ids of the relevant passages."
            )

        passages = context_passages(
            data,
            self.context_field,
            self.name,
        )

        unidentified = [
            passage.rank
            for passage in passages
            if passage.id is None
        ]

        if unidentified:
            raise ValueError(
                f"{self.name} needs an id on every passage in "
                f"input.{self.context_field}; passage(s) "
                f"{', '.join(map(str, unidentified))} have none."
            )

        if not data.relevant_doc_ids:
            return None

        ranked: list[tuple[str, int]] = []
        seen: set[str] = set()

        for passage in passages[: self.k]:
            if passage.id not in seen:
                seen.add(passage.id)
                ranked.append((passage.id, passage.rank))

        return Ranking(
            k=self.k,
            ranked=ranked,
            relevance=data.relevant_doc_ids,
        )

    def evaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        ranking = self._ranking(data)

        details: dict[str, Any] = {
            "k": self.k,
            "context_field": self.context_field,
        }

        if ranking is None:
            return EvaluationOutcome.not_applicable(
                self.name,
                "The example is labelled as having no relevant "
                "passages, so there is nothing to retrieve.",
                details,
            )

        score = self.score(ranking)

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=score,
            passed=score >= self.threshold,
            explanation=self.describe(ranking, score),
            details={
                **details,
                "threshold": self.threshold,
                "retrieved_ids": [
                    doc_id for doc_id, _ in ranking.ranked
                ],
                "relevant_retrieved": ranking.retrieved_relevant,
                "relevant_missed": ranking.missed,
            },
        )


class RetrievalHitRateEvaluator(RetrievalEvaluator):
    """1 if any relevant passage is in the top k, otherwise 0."""

    name = "retrieval_hit_rate"
    description = "At least one relevant passage is in the top k."

    default_threshold = 1.0

    def score(self, ranking: Ranking) -> float:
        return 1.0 if ranking.retrieved_relevant else 0.0


class RetrievalRecallEvaluator(RetrievalEvaluator):
    """Relevant ids in the top k / all relevant ids."""

    name = "retrieval_recall"
    description = "Share of the relevant passages found in the top k."

    default_threshold = 0.8

    def score(self, ranking: Ranking) -> float:
        return len(ranking.retrieved_relevant) / len(ranking.relevance)


class RetrievalPrecisionEvaluator(RetrievalEvaluator):
    """
    Relevant ids in the top k / ids in the top k.

    The denominator is what was returned, not k, so a retriever
    that returns fewer than k passages is not penalised for the
    empty slots.
    """

    name = "retrieval_precision"
    description = "Share of the top k passages that are relevant."

    default_threshold = 0.5

    def score(self, ranking: Ranking) -> float:
        if not ranking.ranked:
            return 0.0

        return len(ranking.retrieved_relevant) / len(ranking.ranked)


class RetrievalMRREvaluator(RetrievalEvaluator):
    """
    1 / the rank of the first relevant passage in the top k, or 0
    if there is none. Averaged over examples, this is the mean
    reciprocal rank.
    """

    name = "retrieval_mrr"
    description = "How near the top the first relevant passage is (1 / rank)."

    default_threshold = 0.5

    def score(self, ranking: Ranking) -> float:
        return next(
            (
                1.0 / rank
                for doc_id, rank in ranking.ranked
                if doc_id in ranking.relevance
            ),
            0.0,
        )

    def describe(self, ranking: Ranking, score: float) -> str:
        first = next(
            (
                rank
                for doc_id, rank in ranking.ranked
                if doc_id in ranking.relevance
            ),
            None,
        )

        if first is None:
            return f"No relevant passage in the top {ranking.k}."

        return f"The first relevant passage is at rank {first}."


class RetrievalNDCGEvaluator(RetrievalEvaluator):
    """
    Normalised discounted cumulative gain at k.

    Each relevant passage gains its grade (1 for a plain list of
    ids), discounted by log2(rank + 1). The total is divided by
    the gain of the best possible top k, so 1 means the most
    relevant passages came first.
    """

    name = "retrieval_ndcg"
    description = (
        "Whether the most relevant passages are ranked first "
        "(nDCG, graded relevance)."
    )

    default_threshold = 0.7

    def score(self, ranking: Ranking) -> float:
        dcg = sum(
            ranking.relevance[doc_id] / math.log2(rank + 1)
            for doc_id, rank in ranking.ranked
            if doc_id in ranking.relevance
        )

        ideal_grades = sorted(
            ranking.relevance.values(),
            reverse=True,
        )[: ranking.k]

        ideal = sum(
            grade / math.log2(position + 1)
            for position, grade in enumerate(ideal_grades, start=1)
        )

        return dcg / ideal


RETRIEVAL_EVALUATORS: tuple[type[RetrievalEvaluator], ...] = (
    RetrievalHitRateEvaluator,
    RetrievalRecallEvaluator,
    RetrievalPrecisionEvaluator,
    RetrievalMRREvaluator,
    RetrievalNDCGEvaluator,
)
