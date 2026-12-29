"""
Endpoint experiments: the schema, the runner calling the target
and saving what it returned, and the checks at creation.
"""

import json
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.adapters.base import ModelAdapter
from app.adapters.http_target import TargetAdapter, TargetError, TargetResponse
from app.datasets.parser import parse_dataset_file
from app.evaluation import create_evaluation_engine
from app.experiments.evaluation_bridge import ExperimentEvaluationBridge
from app.experiments.runner import ExperimentRunner
from app.models.entities import DatasetExample, Experiment
from app.schemas.experiments import ExperimentCreate
from app.services.experiment_service import (
    InvalidExperimentConfigurationError,
    validate_evaluator_requirements,
    validate_target_evaluators,
)
from app.adapters.target_config import HttpTarget
from tests.fakes import InMemoryExecutionStore


URL = "https://rag.example.com/query"

CONTEXTS = [
    {"id": "bundles-03", "text": "The 10GB bundle ...", "rank": 1, "score": 0.7},
    {"id": "bundles-01", "text": "The 1GB bundle is valid for 7 days.", "rank": 2, "score": 0.6},
]

ROW = {
    "external_id": "tel-002",
    "input": {"question": "How long is the 1GB bundle valid?"},
    "reference_answer": "The 1GB bundle is valid for 7 days.",
    "reference_doc_ids": ["bundles-01"],
    "metadata": {"answerable": True},
}

REGISTRY = create_evaluation_engine(judge_model="judge").registry


# --- Schema ----------------------------------------------------------

def base_payload(**overrides):
    payload = {
        "project_id": str(uuid.uuid4()),
        "dataset_version_id": str(uuid.uuid4()),
        "name": "endpoint",
        "evaluators": [{"name": "retrieval_recall"}],
    }
    payload.update(overrides)
    return payload


def test_model_experiment_still_needs_model_and_prompt():
    with pytest.raises(ValidationError, match="prompt_template required"):
        ExperimentCreate(**base_payload(model_provider="openai", model_name="gpt"))


def test_endpoint_experiment_needs_no_model():
    payload = ExperimentCreate(**base_payload(target={"type": "http", "url": URL}))

    assert payload.target_type == "http"
    assert payload.target.mode == "rag"
    assert payload.target.timeout_seconds == 30


def test_endpoint_experiment_rejects_model_fields():
    with pytest.raises(ValidationError, match="prompt_template, model_parameters cannot be used"):
        ExperimentCreate(**base_payload(
            target={"url": URL},
            prompt_template="{{ question }}",
            model_parameters={"temperature": 0},
        ))


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ({"url": "ftp://x"}, "http:// or https://"),
        ({"url": "https://u:p@x.example/"}, "credentials"),
        ({"url": URL, "mode": "generate"}, "mode"),
        ({"url": URL, "timeout_seconds": 0}, "timeout_seconds"),
        ({"url": URL, "headers": {"Authorization": "x"}}, "headers"),
        ({"url": URL, "response": {"answer_path": "data..reply"}}, "not a valid path"),
    ],
)
def test_invalid_targets_are_rejected(target, message):
    with pytest.raises(ValidationError, match=message):
        ExperimentCreate(**base_payload(target=target))


# --- Runner ----------------------------------------------------------

class RecordingTarget(TargetAdapter):

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.requests = []

    def call(self, request):
        self.requests.append(request)

        if self.error:
            raise self.error

        return self.response


class NoModel(ModelAdapter):

    def generate(self, request):
        raise AssertionError("an endpoint experiment called the model")


def load(row=ROW):
    [parsed] = parse_dataset_file("d.jsonl", json.dumps(row).encode())

    return DatasetExample(
        id=uuid.uuid4(),
        dataset_version_id=uuid.uuid4(),
        external_id=parsed.external_id,
        input=parsed.input,
        reference_answer=parsed.reference_answer,
        reference_context=parsed.reference_context,
        reference_doc_ids=parsed.reference_doc_ids,
        metadata_=parsed.metadata,
    )


def endpoint_experiment(**target):
    return Experiment(
        id=uuid.uuid4(),
        target_type="http",
        target_config=HttpTarget(url=URL, **target).model_dump(),
        model_parameters={},
        evaluator_config={"evaluators": []},
    )


def run(target_adapter, experiment, example, evaluators, store=None):
    store = store or InMemoryExecutionStore(experiment)
    runner = ExperimentRunner(
        db=Mock(),
        model_adapter=NoModel(),
        target_adapter=target_adapter,
        evaluation_bridge=ExperimentEvaluationBridge(
            create_evaluation_engine(judge_model="judge")
        ),
        store=store,
    )

    lease = store.acquire(experiment.id, example.id)
    runner._execute_example(
        experiment=experiment,
        example=example,
        lease=lease,
        evaluator_names=list(evaluators),
        evaluator_configs={},
    )

    return store


def scores(store):
    return {e.evaluator_name: e.score for e in store.evaluations}


def test_runner_sends_input_only_and_evaluates_returned_passages():
    example = load()
    target = RecordingTarget(TargetResponse(
        answer="The 1GB bundle is valid for 7 days.",
        contexts=CONTEXTS,
        latency_ms=120,
        input_tokens=50,
    ))
    experiment = endpoint_experiment(parameters={"top_k": 2})

    store = run(target, experiment, example, ["retrieval_mrr", "exact_match"])

    [request] = target.requests
    assert request.input == {"question": "How long is the 1GB bundle valid?"}
    assert request.example_id == "tel-002"
    assert request.target.parameters == {"top_k": 2}

    result = store.result_for(example)
    assert request.idempotency_key == str(result.id)
    assert result.generated_output == "The 1GB bundle is valid for 7 days."
    assert result.retrieved_contexts == CONTEXTS
    assert result.latency_ms == 120
    assert result.input_tokens == 50

    # The relevant passage is at rank 2.
    assert scores(store) == {"retrieval_mrr": 0.5, "exact_match": 1.0}


def test_retrieval_mode_saves_no_answer():
    example = load()
    target = RecordingTarget(TargetResponse(answer=None, contexts=CONTEXTS, latency_ms=5))

    store = run(target, endpoint_experiment(mode="retrieval"), example, ["retrieval_hit_rate"])

    result = store.result_for(example)
    assert result.generated_output is None
    assert scores(store) == {"retrieval_hit_rate": 1.0}


def test_no_passages_returned_scores_zero_not_an_error():
    example = load()
    target = RecordingTarget(TargetResponse(answer="?", contexts=[], latency_ms=5))

    store = run(target, endpoint_experiment(), example, ["retrieval_recall", "context_precision"])

    [recall, precision] = store.evaluations
    assert (recall.score, precision.score) == (0.0, 0.0)
    assert not recall.details.get("evaluation_failed")
    assert precision.explanation == "No passages were retrieved."


def test_resumed_example_reuses_saved_passages_without_calling_again():
    example = load()
    experiment = endpoint_experiment()
    store = InMemoryExecutionStore(experiment)

    # An earlier attempt saved the answer and passages, then the
    # worker died before evaluating.
    lease = store.acquire(experiment.id, example.id)
    store.save_output(
        lease,
        output="Seven days.",
        latency_ms=90,
        input_tokens=None,
        output_tokens=None,
        estimated_cost=None,
        retrieved_contexts=CONTEXTS,
    )
    store.result_for(example).lease_expires_at = store.now

    target = RecordingTarget(error=AssertionError("called again"))
    store.now = store.now.replace(year=store.now.year + 1)

    run(target, experiment, example, ["retrieval_mrr"], store=store)

    assert target.requests == []
    assert scores(store) == {"retrieval_mrr": 0.5}


def test_endpoint_failure_fails_the_example():
    example = load()
    experiment = endpoint_experiment()
    store = InMemoryExecutionStore(experiment)
    runner = ExperimentRunner(
        db=Mock(),
        model_adapter=NoModel(),
        target_adapter=RecordingTarget(error=TargetError("The endpoint returned HTTP 404: nope")),
        evaluation_bridge=ExperimentEvaluationBridge(create_evaluation_engine()),
        store=store,
    )

    runner._process(
        experiment=experiment,
        example=example,
        evaluator_names=["retrieval_recall"],
        evaluator_configs={},
    )

    result = store.result_for(example)
    assert result.status == "failed"
    assert result.error == "The endpoint returned HTTP 404: nope"


# --- Checks at creation ----------------------------------------------

def entries(*names):
    return [{"name": name, "config": {}} for name in names]


def test_retrieval_mode_rejects_evaluators_that_need_an_answer():
    target = HttpTarget(url=URL, mode="retrieval")

    with pytest.raises(InvalidExperimentConfigurationError) as exc_info:
        validate_target_evaluators(
            target,
            entries("retrieval_recall", "exact_match", "faithfulness", "context_recall"),
            REGISTRY,
        )

    message = str(exc_info.value)
    assert "exact_match, faithfulness evaluate(s) the answer" in message
    assert "retrieval_recall" not in message.split("evaluate")[0]


def test_rag_mode_accepts_any_evaluator():
    validate_target_evaluators(
        HttpTarget(url=URL, mode="rag"),
        entries("exact_match", "retrieval_recall"),
        REGISTRY,
    )


def example_row(**fields):
    values = {
        "external_id": "tel-002",
        "input": {"question": "Q?"},
        "reference_answer": "A.",
        "reference_context": None,
        "reference_doc_ids": ["bundles-01"],
        "metadata": {"answerable": True},
    }
    values.update(fields)
    return SimpleNamespace(**values)


def test_passages_from_the_endpoint_are_not_required_in_the_dataset():
    validate_evaluator_requirements(
        entries("retrieval_ndcg", "context_recall", "faithfulness", "abstention"),
        [example_row()],
        REGISTRY,
        passages_at_runtime=True,
    )


def test_labels_are_still_required_with_an_endpoint():
    with pytest.raises(InvalidExperimentConfigurationError, match="reference_doc_ids"):
        validate_evaluator_requirements(
            entries("retrieval_recall"),
            [example_row(reference_doc_ids=None)],
            REGISTRY,
            passages_at_runtime=True,
        )
