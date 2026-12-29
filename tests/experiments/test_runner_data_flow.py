"""
Data flow from a dataset file to the model and the evaluators.

Examples are parsed from JSONL with the real import parser, run
through ExperimentRunner._execute_example with a recording model
adapter, and evaluated by the real evaluation bridge and engine.
Results go to an in-memory execution store: these tests need no
database, provider credentials or network.
"""

import json
import uuid
from unittest.mock import Mock, patch

import pytest

from app.adapters.base import (
    ModelAdapter,
    ModelRequest,
    ModelResponse,
)
from app.adapters.litellm_adapter import LiteLLMAdapter
from app.datasets.parser import parse_dataset_file
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.exact_match import (
    ExactMatchEvaluator,
)
from app.evaluation.evaluators.token_metrics import (
    TokenF1Evaluator,
)
from app.evaluation.registry import EvaluatorRegistry
from app.experiments.evaluation_bridge import (
    ExperimentEvaluationBridge,
)
from app.experiments.prompt_renderer import (
    PromptRenderer,
    PromptRenderingError,
)
from app.experiments.runner import ExperimentRunner
from app.models.entities import (
    DatasetExample,
    Experiment,
)
from tests.fakes import InMemoryExecutionStore


# Distinct strings make leaks detectable: none of the reference or
# metadata values below appear in the runtime input.
RAG_ROW = {
    "external_id": "rag-001",
    "input": {
        "question": "What is the price of the 5GB bundle?",
        "context": "The 5GB bundle costs GHS 50 and lasts 30 days.",
    },
    "reference_answer": "REFERENCE ANSWER: GHS 50.",
    "reference_context": "REFERENCE CONTEXT: price list 2026.",
    "reference_doc_ids": ["REFERENCE-DOC-ID"],
    "metadata": {"category": "METADATA-CATEGORY"},
}

PLAIN_ROW = {
    "external_id": "plain-001",
    "input": {"question": "What is the capital of Ghana?"},
    "reference_answer": "Accra",
    "metadata": {"difficulty": "easy"},
}

RAG_TEMPLATE = (
    "Answer using the context.\n\n"
    "Context:\n{{ context }}\n\n"
    "Question:\n{{ question }}"
)

PLAIN_TEMPLATE = "Answer the question:\n\n{{ question }}"


class RecordingAdapter(ModelAdapter):

    def __init__(self, output: str):
        self.output = output
        self.requests: list[ModelRequest] = []

    def generate(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        return ModelResponse(output=self.output)


def load_examples(*rows: dict) -> list[DatasetExample]:
    """Parse rows with the import parser, as an upload would be."""

    content = "\n".join(json.dumps(row) for row in rows)
    parsed = parse_dataset_file(
        "dataset.jsonl",
        content.encode(),
    )

    # Mirrors the record construction in import_dataset_version.
    return [
        DatasetExample(
            id=uuid.uuid4(),
            dataset_version_id=uuid.uuid4(),
            external_id=example.external_id,
            input=example.input,
            reference_answer=example.reference_answer,
            reference_context=example.reference_context,
            reference_doc_ids=example.reference_doc_ids,
            metadata_=example.metadata,
        )
        for example in parsed
    ]


def make_experiment(template: str) -> Experiment:
    return Experiment(
        id=uuid.uuid4(),
        prompt_template=template,
        model_provider="anthropic",
        model_name="claude-opus-5-5",
        model_parameters={"max_tokens": 4000},
        evaluator_config={"evaluators": []},
    )


def make_runner(adapter, bridge=None):
    store = InMemoryExecutionStore(Experiment(id=uuid.uuid4()))

    if bridge is None:
        registry = EvaluatorRegistry()
        registry.register(ExactMatchEvaluator())
        registry.register(TokenF1Evaluator())
        bridge = ExperimentEvaluationBridge(
            EvaluationEngine(registry)
        )

    runner = ExperimentRunner(
        db=Mock(),
        model_adapter=adapter,
        evaluation_bridge=bridge,
        store=store,
    )

    return runner, store


def execute(runner, template, example, evaluators=("exact_match",)):
    experiment = make_experiment(template)
    lease = runner.store.acquire(experiment.id, example.id)

    runner._execute_example(
        experiment=experiment,
        example=example,
        lease=lease,
        evaluator_names=list(evaluators),
        evaluator_configs={},
    )


def test_rag_example_sends_question_and_context_to_model():
    [example] = load_examples(RAG_ROW)
    adapter = RecordingAdapter(output="It costs GHS 50.")
    runner, _ = make_runner(adapter)

    execute(runner, RAG_TEMPLATE, example)

    [request] = adapter.requests
    assert request.prompt == (
        "Answer using the context.\n\n"
        "Context:\nThe 5GB bundle costs GHS 50 and lasts 30 days.\n\n"
        "Question:\nWhat is the price of the 5GB bundle?"
    )


def test_prompt_sent_to_model_is_the_rendered_template():
    [example] = load_examples(RAG_ROW)
    adapter = RecordingAdapter(output="It costs GHS 50.")
    runner, _ = make_runner(adapter)

    execute(runner, RAG_TEMPLATE, example)

    expected = PromptRenderer().render(RAG_TEMPLATE, RAG_ROW["input"])
    assert adapter.requests[0].prompt == expected
    assert adapter.requests[0].model_name == "claude-opus-5-5"
    assert adapter.requests[0].parameters == {"max_tokens": 4000}


def test_reference_fields_and_metadata_never_reach_the_prompt():
    [example] = load_examples(RAG_ROW)
    adapter = RecordingAdapter(output="It costs GHS 50.")
    runner, _ = make_runner(adapter)

    execute(runner, RAG_TEMPLATE, example)

    prompt = adapter.requests[0].prompt
    assert "REFERENCE ANSWER" not in prompt
    assert "REFERENCE CONTEXT" not in prompt
    assert "METADATA-CATEGORY" not in prompt
    assert "REFERENCE-DOC-ID" not in prompt


@pytest.mark.parametrize(
    "template, missing",
    [
        ("{{ question }} {{ reference_answer }}", "reference_answer"),
        ("{{ question }} {{ reference_context }}", "reference_context"),
        ("{{ question }} {{ metadata }}", "metadata"),
        ("{{ question }} {{ category }}", "category"),
        ("{{ question }} {{ metadata_ }}", "metadata_"),
    ],
)
def test_templates_cannot_reference_evaluation_only_fields(
    template,
    missing,
):
    [example] = load_examples(RAG_ROW)
    adapter = RecordingAdapter(output="unused")
    runner, _ = make_runner(adapter)

    with pytest.raises(PromptRenderingError, match=f"'{missing}'"):
        execute(runner, template, example)

    assert adapter.requests == []


def test_non_rag_example_with_only_a_question_still_works():
    [example] = load_examples(PLAIN_ROW)
    adapter = RecordingAdapter(output="Accra")
    runner, session = make_runner(adapter)

    execute(runner, PLAIN_TEMPLATE, example)

    assert adapter.requests[0].prompt == (
        "Answer the question:\n\nWhat is the capital of Ghana?"
    )

    [evaluation] = session.evaluations
    assert evaluation.evaluator_name == "exact_match"
    assert evaluation.passed is True


def test_context_template_fails_clearly_for_question_only_dataset():
    [example] = load_examples(PLAIN_ROW)
    adapter = RecordingAdapter(output="unused")
    runner, _ = make_runner(adapter)

    with pytest.raises(PromptRenderingError) as exc_info:
        execute(runner, RAG_TEMPLATE, example)

    assert "'context' is undefined" in str(exc_info.value)
    assert "example input: question" in str(exc_info.value)
    assert adapter.requests == []


def test_many_arbitrary_input_variables_reach_the_prompt():
    row = {
        "input": {
            "document_title": "Refund policy",
            "document": "Refunds are issued within 14 days.",
            "user_role": "customer",
            "language": "French",
            "question": "How long do refunds take?",
        },
        "reference_answer": "14 days",
    }
    [example] = load_examples(row)
    adapter = RecordingAdapter(output="14 jours")
    runner, _ = make_runner(adapter)

    execute(
        runner,
        "[{{ document_title }}] {{ document }}\n"
        "Role: {{ user_role }}. Reply in {{ language }}.\n"
        "{{ question }}",
        example,
    )

    assert adapter.requests[0].prompt == (
        "[Refund policy] Refunds are issued within 14 days.\n"
        "Role: customer. Reply in French.\n"
        "How long do refunds take?"
    )


def test_evaluation_receives_references_and_model_output():
    [example] = load_examples(RAG_ROW)
    adapter = RecordingAdapter(output="It costs GHS 50.")
    bridge = Mock(wraps=ExperimentEvaluationBridge(
        EvaluationEngine(EvaluatorRegistry())
    ))
    bridge.evaluate.return_value = []
    runner, _ = make_runner(adapter, bridge=bridge)

    execute(runner, RAG_TEMPLATE, example, evaluators=())

    bridge.evaluate.assert_called_once_with(
        dataset_input=RAG_ROW["input"],
        generated_output="It costs GHS 50.",
        reference_answer="REFERENCE ANSWER: GHS 50.",
        reference_context="REFERENCE CONTEXT: price list 2026.",
        reference_doc_ids=["REFERENCE-DOC-ID"],
        metadata={"category": "METADATA-CATEGORY"},
        retrieved_contexts=None,
        evaluator_names=[],
        evaluator_configs={},
    )


def test_bridge_maps_fields_onto_evaluation_input():
    engine = Mock(spec=EvaluationEngine)

    async def run(data, names, configs):
        engine.received = data
        return []

    engine.run = run
    bridge = ExperimentEvaluationBridge(engine)

    bridge.evaluate(
        dataset_input=RAG_ROW["input"],
        generated_output="It costs GHS 50.",
        reference_answer="REFERENCE ANSWER: GHS 50.",
        reference_context="REFERENCE CONTEXT: price list 2026.",
        reference_doc_ids=["REFERENCE-DOC-ID"],
        metadata={"category": "METADATA-CATEGORY"},
        evaluator_names=[],
    )

    data = engine.received
    assert json.loads(data.input) == RAG_ROW["input"]
    assert data.output == "It costs GHS 50."
    assert data.reference == "REFERENCE ANSWER: GHS 50."
    assert data.context == "REFERENCE CONTEXT: price list 2026."
    assert data.input_variables == RAG_ROW["input"]
    assert data.metadata == {"category": "METADATA-CATEGORY"}
    assert data.relevant_doc_ids == {"REFERENCE-DOC-ID": 1.0}


def test_rendered_prompt_is_the_message_litellm_sends():
    [example] = load_examples(RAG_ROW)

    response = Mock()
    response.choices = [Mock(message=Mock(content="GHS 50."))]
    response.usage = Mock(prompt_tokens=40, completion_tokens=5)

    runner, session = make_runner(LiteLLMAdapter())

    with patch(
        "app.adapters.litellm_adapter.completion",
        return_value=response,
    ) as completion, patch(
        "app.adapters.litellm_adapter.litellm.completion_cost",
        return_value=0.0,
    ):
        execute(runner, RAG_TEMPLATE, example)

    expected = PromptRenderer().render(RAG_TEMPLATE, RAG_ROW["input"])
    assert completion.call_args.kwargs["messages"] == [
        {"role": "user", "content": expected},
    ]
    assert completion.call_args.kwargs["model"] == (
        "anthropic/claude-opus-5-5"
    )

    [result] = session.results.values()
    assert result.generated_output == "GHS 50."
    assert result.status == "completed"
