from types import SimpleNamespace

import pytest

from app.evaluation import create_evaluation_engine
from app.services.experiment_service import (
    InvalidExperimentConfigurationError,
    validate_evaluator_requirements,
)


REGISTRY = create_evaluation_engine(judge_model="judge").registry


def example(external_id="q1", context=None, doc_ids=None, metadata=None, reference="A."):
    return SimpleNamespace(
        external_id=external_id,
        input={"question": "Q?", "context": context if context is not None else "Facts."},
        reference_answer=reference,
        reference_context=None,
        reference_doc_ids=doc_ids,
        metadata=metadata or {},
    )


RANKED = [{"id": "d1", "text": "Facts."}]


def check(evaluators, examples):
    validate_evaluator_requirements(
        [{"name": name, "config": config} for name, config in evaluators],
        examples,
        REGISTRY,
    )


def test_accepts_examples_that_have_what_evaluators_need():
    check(
        [
            ("retrieval_recall", {}),
            ("abstention", {}),
            ("context_recall", {}),
            ("faithfulness", {}),
            ("exact_match", {}),
        ],
        [
            example("q1", RANKED, ["d1"], {"answerable": True}),
            example("q2", RANKED, [], {"answerable": False}, reference=None),
        ],
    )


def test_rejects_retrieval_evaluator_on_unlabelled_dataset():
    with pytest.raises(InvalidExperimentConfigurationError) as exc_info:
        check([("retrieval_recall", {})], [example("q1", RANKED), example("q2", RANKED)])

    message = str(exc_info.value)
    assert "retrieval_recall cannot evaluate 2 example(s)" in message
    assert "example 'q1'" in message
    assert "reference_doc_ids" in message


def test_rejects_retrieval_evaluator_on_plain_text_context():
    with pytest.raises(InvalidExperimentConfigurationError, match="needs an id"):
        check([("retrieval_mrr", {})], [example(doc_ids=["d1"])])


def test_reports_each_evaluator_and_limits_examples_shown():
    examples = [example(f"q{n}", RANKED) for n in range(5)]

    with pytest.raises(InvalidExperimentConfigurationError) as exc_info:
        check([("retrieval_recall", {}), ("abstention", {})], examples)

    message = str(exc_info.value)
    assert "retrieval_recall cannot evaluate 5 example(s) (2 more not shown)" in message
    assert "abstention cannot evaluate 5 example(s)" in message
    assert "example 'q3'" not in message


def test_uses_the_evaluator_config():
    examples = [example(context="unused", doc_ids=["d1"])]
    examples[0].input["passages"] = RANKED

    check([("retrieval_recall", {"context_field": "passages"})], examples)


def test_names_examples_without_an_external_id_by_position():
    with pytest.raises(InvalidExperimentConfigurationError, match="example 2:"):
        check(
            [("abstention", {})],
            [example("q1", metadata={"answerable": True}), example(None)],
        )


def test_leaves_unknown_evaluators_and_bad_config_to_the_run():
    check(
        [("bleu", {}), ("retrieval_recall", {"k": "many"})],
        [example("q1", RANKED)],
    )


def test_evaluators_without_requirements_accept_anything():
    check([("token_f1", {}), ("semantic_similarity", {})], [example(reference=None)])
