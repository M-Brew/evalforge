import math

import pytest

from app.evaluation import create_evaluation_engine
from app.evaluation.aggregation import aggregate_outcomes
from app.evaluation.contracts import EvaluationInput
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.retrieval import (
    RetrievalHitRateEvaluator,
    RetrievalMRREvaluator,
    RetrievalNDCGEvaluator,
    RetrievalPrecisionEvaluator,
    RetrievalRecallEvaluator,
)
from app.evaluation.passages import Passage
from app.evaluation.registry import EvaluatorRegistry


def passages(*ids):
    return [{"id": doc_id, "text": f"Passage {doc_id}."} for doc_id in ids]


def data(ids, relevant, field="context"):
    return EvaluationInput(
        input="q",
        output="a",
        input_variables={"question": "q", field: passages(*ids)},
        relevant_doc_ids=relevant,
    )


# Ranking used for the worked examples: relevant docs a and c
# are at ranks 2 and 4; b, d and e are not relevant; f is
# relevant but never retrieved.
RANKED = ["b", "a", "d", "c", "e"]
RELEVANT = {"a": 1.0, "c": 1.0, "f": 1.0}


@pytest.mark.parametrize(
    ("evaluator", "k", "expected"),
    [
        (RetrievalHitRateEvaluator, 5, 1.0),
        (RetrievalHitRateEvaluator, 1, 0.0),
        (RetrievalRecallEvaluator, 5, 2 / 3),
        (RetrievalRecallEvaluator, 2, 1 / 3),
        (RetrievalPrecisionEvaluator, 5, 2 / 5),
        (RetrievalPrecisionEvaluator, 2, 1 / 2),
        (RetrievalMRREvaluator, 5, 1 / 2),
        (RetrievalMRREvaluator, 1, 0.0),
    ],
)
def test_worked_examples(evaluator, k, expected):
    outcome = evaluator(k=k).evaluate(data(RANKED, RELEVANT))

    assert outcome.score == pytest.approx(expected)


def test_ndcg_binary():
    # DCG: 1/log2(3) + 1/log2(5); ideal: three relevant docs at
    # ranks 1-3.
    dcg = 1 / math.log2(3) + 1 / math.log2(5)
    ideal = 1 / math.log2(2) + 1 / math.log2(3) + 1 / math.log2(4)

    outcome = RetrievalNDCGEvaluator().evaluate(data(RANKED, RELEVANT))

    assert outcome.score == pytest.approx(dcg / ideal)


def test_ndcg_graded_rewards_putting_the_best_passage_first():
    relevant = {"a": 3.0, "c": 1.0}

    best = RetrievalNDCGEvaluator().evaluate(data(["a", "c"], relevant))
    swapped = RetrievalNDCGEvaluator().evaluate(data(["c", "a"], relevant))

    assert best.score == pytest.approx(1.0)
    assert swapped.score < best.score


def test_ndcg_ideal_is_limited_to_k():
    outcome = RetrievalNDCGEvaluator(k=1).evaluate(
        data(["a", "c"], {"a": 1.0, "c": 1.0})
    )

    assert outcome.score == pytest.approx(1.0)


def test_details_list_retrieved_and_missed_ids():
    outcome = RetrievalRecallEvaluator().evaluate(data(RANKED, RELEVANT))

    assert outcome.details["retrieved_ids"] == RANKED
    assert outcome.details["relevant_retrieved"] == ["a", "c"]
    assert outcome.details["relevant_missed"] == ["f"]
    assert outcome.passed is False  # 0.67 < default 0.8


def test_duplicate_ids_count_once_at_their_first_rank():
    item = data(["a", "a", "b"], {"a": 1.0})

    precision = RetrievalPrecisionEvaluator().evaluate(item)
    mrr = RetrievalMRREvaluator().evaluate(item)

    assert precision.score == pytest.approx(1 / 2)
    assert precision.details["retrieved_ids"] == ["a", "b"]
    assert mrr.score == 1.0


def test_duplicates_still_take_up_top_k_slots():
    outcome = RetrievalHitRateEvaluator(k=2).evaluate(
        data(["b", "b", "a"], {"a": 1.0})
    )

    assert outcome.score == 0.0


def test_precision_divides_by_passages_returned_not_k():
    outcome = RetrievalPrecisionEvaluator(k=10).evaluate(
        data(["a", "b"], {"a": 1.0})
    )

    assert outcome.score == pytest.approx(1 / 2)


def test_no_relevant_passages_is_not_applicable():
    outcome = RetrievalRecallEvaluator().evaluate(data(["a"], {}))

    assert outcome.is_not_applicable
    assert outcome.score is None
    assert outcome.passed is None


def test_unlabelled_example_is_an_error():
    with pytest.raises(ValueError, match="reference_doc_ids"):
        RetrievalRecallEvaluator().evaluate(data(["a"], None))


def test_passages_without_ids_are_an_error():
    item = EvaluationInput(
        input="q",
        output="a",
        input_variables={"context": [{"id": "a", "text": "x"}, "plain text"]},
        relevant_doc_ids={"a": 1.0},
    )

    with pytest.raises(ValueError, match="passage\\(s\\) 2 have none"):
        RetrievalRecallEvaluator().evaluate(item)


def test_plain_text_context_is_an_error():
    item = EvaluationInput(
        input="q",
        output="a",
        input_variables={"context": "One block of text."},
        relevant_doc_ids={"a": 1.0},
    )

    with pytest.raises(ValueError, match="needs an id"):
        RetrievalRecallEvaluator().evaluate(item)


def test_missing_context_names_the_field():
    with pytest.raises(ValueError, match="input.passages"):
        RetrievalRecallEvaluator(context_field="passages").evaluate(
            data(["a"], {"a": 1.0})
        )


def test_retrieved_contexts_take_precedence_over_input():
    item = data(["b"], {"a": 1.0}).model_copy(
        update={"retrieved_contexts": [Passage(id="a", text="x", rank=1)]}
    )

    assert RetrievalHitRateEvaluator().evaluate(item).score == 1.0


def test_numeric_passage_ids_match_string_labels():
    item = EvaluationInput(
        input="q",
        output="a",
        input_variables={"context": [{"id": 7, "text": "x"}]},
        relevant_doc_ids={"7": 1.0},
    )

    assert RetrievalHitRateEvaluator().evaluate(item).score == 1.0


@pytest.mark.asyncio
async def test_config_sets_k_threshold_and_context_field():
    registry = EvaluatorRegistry()
    registry.register(RetrievalRecallEvaluator())
    engine = EvaluationEngine(registry)

    [outcome] = await engine.run(
        data(RANKED, RELEVANT, field="passages"),
        ["retrieval_recall"],
        {"retrieval_recall": {"k": 2, "threshold": 0.3, "context_field": "passages"}},
    )

    assert outcome.score == pytest.approx(1 / 3)
    assert outcome.passed is True
    assert outcome.details["k"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("config", [{"k": 0}, {"threshold": 1.5}, {"bogus": 1}])
async def test_invalid_config_is_rejected(config):
    registry = EvaluatorRegistry()
    registry.register(RetrievalRecallEvaluator())
    engine = EvaluationEngine(registry)

    with pytest.raises(ValueError, match="Invalid config"):
        await engine.run(data(RANKED, RELEVANT), ["retrieval_recall"], {"retrieval_recall": config})


def test_all_retrieval_evaluators_are_registered_without_a_judge():
    names = create_evaluation_engine().registry.list_names()

    assert {
        "retrieval_hit_rate",
        "retrieval_recall",
        "retrieval_precision",
        "retrieval_mrr",
        "retrieval_ndcg",
    } <= set(names)


def test_aggregation_counts_not_applicable_apart_from_errors():
    applicable = RetrievalRecallEvaluator().evaluate(data(["a"], {"a": 1.0}))
    skipped = RetrievalRecallEvaluator().evaluate(data(["a"], {}))

    summary = aggregate_outcomes([applicable, skipped])

    assert summary["not_applicable"] == 1
    assert summary["evaluation_errors"] == 0
    assert summary["mean_score"] == 1.0
    assert summary["pass_rate"] == 1.0
