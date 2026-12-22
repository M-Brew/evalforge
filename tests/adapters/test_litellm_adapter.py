import logging
import uuid

import litellm
from unittest.mock import Mock, patch

import pytest
from prometheus_client import REGISTRY

from app.core.config import settings
from app.adapters.base import ModelRequest
from app.adapters.litellm_adapter import LiteLLMAdapter


def test_litellm_adapter_generates_response():

    adapter = LiteLLMAdapter()

    mock_response = Mock()

    mock_response.choices = [
        Mock(
            message=Mock(
                content="The bundle costs GHS 50."
            )
        )
    ]

    mock_response.usage = Mock(
        prompt_tokens=25,
        completion_tokens=10,
    )

    request = ModelRequest(
        model_provider="openai",
        model_name="gpt-4o-mini",
        prompt="What is the price of the 5GB bundle?",
        parameters={
            "temperature": 0,
            "max_tokens": 100,
        },
    )

    with patch(
        "app.adapters.litellm_adapter.completion",
        return_value=mock_response,
    ) as mocked_completion:

        with patch(
            "app.adapters.litellm_adapter.completion_cost",
            return_value=0.0001,
        ):

            response = adapter.generate(request)

    assert response.output == "The bundle costs GHS 50."
    assert response.input_tokens == 25
    assert response.output_tokens == 10
    assert response.estimated_cost == 0.0001

    mocked_completion.assert_called_once()

    call_args = mocked_completion.call_args

    assert call_args.kwargs["model"] == (
        "openai/gpt-4o-mini"
    )

    assert call_args.kwargs["temperature"] == 0


# Metric tests.
#
# The Prometheus metrics are process-wide, so each test uses its own
# model name as a label. Its samples then start from nothing and are
# not affected by other tests.

PROVIDER = "test-provider"

COMPLETION = "app.adapters.litellm_adapter.completion"
COMPLETION_COST = "app.adapters.litellm_adapter.completion_cost"
PERF_COUNTER = "app.adapters.litellm_adapter.time.perf_counter"


def unique_model() -> str:
    return f"test-model-{uuid.uuid4().hex}"


def metric(name: str, **labels: str) -> float:
    """Current value of a sample; 0.0 if it has never been recorded."""

    value = REGISTRY.get_sample_value(name, labels)
    return 0.0 if value is None else value


def requests_total(model: str, status: str) -> float:
    return metric(
        "evalforge_model_requests_total",
        provider=PROVIDER,
        model=model,
        status=status,
    )


def latency_count(model: str) -> float:
    return metric(
        "evalforge_model_request_duration_seconds_count",
        provider=PROVIDER,
        model=model,
    )


def latency_sum(model: str) -> float:
    return metric(
        "evalforge_model_request_duration_seconds_sum",
        provider=PROVIDER,
        model=model,
    )


def input_tokens_total(model: str) -> float:
    return metric(
        "evalforge_model_input_tokens_total",
        provider=PROVIDER,
        model=model,
    )


def output_tokens_total(model: str) -> float:
    return metric(
        "evalforge_model_output_tokens_total",
        provider=PROVIDER,
        model=model,
    )


def cost_total(model: str) -> float:
    return metric(
        "evalforge_model_estimated_cost_total",
        provider=PROVIDER,
        model=model,
        currency="USD",
    )


def make_response(
    content: str = "The bundle costs GHS 50.",
    usage: object = "default",
) -> Mock:
    response = Mock()
    response.choices = [Mock(message=Mock(content=content))]
    response.usage = (
        Mock(prompt_tokens=25, completion_tokens=10)
        if usage == "default"
        else usage
    )
    return response


def make_request(model: str) -> ModelRequest:
    return ModelRequest(
        model_provider=PROVIDER,
        model_name=model,
        prompt="What is the price of the 5GB bundle?",
        parameters={"max_tokens": 100},
    )


def fake_clock(*readings: float):
    """perf_counter stand-in: returns readings in order, then the last."""

    values = list(readings)

    def perf_counter() -> float:
        return values.pop(0) if len(values) > 1 else values[0]

    return perf_counter


def generate(model, response=None, cost=0.0001, error=None):
    """Run the adapter with LiteLLM's completion and cost mocked."""

    completion_kwargs = (
        {"side_effect": error}
        if error is not None
        else {"return_value": response or make_response()}
    )
    cost_kwargs = (
        {"side_effect": cost}
        if isinstance(cost, Exception)
        else {"return_value": cost}
    )

    with patch(COMPLETION, **completion_kwargs), patch(
        COMPLETION_COST,
        **cost_kwargs,
    ):
        # One attempt, so each test sees a single provider call;
        # retries are tested separately below.
        return LiteLLMAdapter(max_retries=1).generate(make_request(model))


def test_successful_call_increments_success_counter():
    model = unique_model()

    generate(model)

    assert requests_total(model, "success") == 1
    assert requests_total(model, "error") == 0


def test_failed_call_increments_error_counter():
    model = unique_model()

    with pytest.raises(RuntimeError):
        generate(model, error=RuntimeError("provider unavailable"))

    assert requests_total(model, "error") == 1
    assert requests_total(model, "success") == 0


def test_successful_call_records_latency():
    model = unique_model()

    with patch(PERF_COUNTER, fake_clock(10.0, 12.5)):
        generate(model)

    assert latency_count(model) == 1
    assert latency_sum(model) == pytest.approx(2.5)


def test_token_counters_increment_when_usage_is_available():
    model = unique_model()

    generate(
        model,
        response=make_response(
            usage=Mock(prompt_tokens=25, completion_tokens=10),
        ),
    )

    assert input_tokens_total(model) == 25
    assert output_tokens_total(model) == 10


def test_token_counters_unchanged_when_usage_is_missing():
    model = unique_model()

    response = generate(model, response=make_response(usage=None))

    assert response.input_tokens is None
    assert response.output_tokens is None
    assert input_tokens_total(model) == 0
    assert output_tokens_total(model) == 0
    assert requests_total(model, "success") == 1


def test_token_counters_only_count_the_reported_side():
    model = unique_model()

    generate(
        model,
        response=make_response(
            usage=Mock(prompt_tokens=None, completion_tokens=7),
        ),
    )

    assert input_tokens_total(model) == 0
    assert output_tokens_total(model) == 7


def test_known_cost_increments_cost_counter():
    model = unique_model()

    generate(model, cost=0.0025)

    assert cost_total(model) == pytest.approx(0.0025)


@pytest.mark.parametrize(
    "cost",
    [None, Exception("model not in LiteLLM's price list")],
    ids=["cost-is-none", "cost-lookup-raises"],
)
def test_unknown_cost_does_not_increment_cost_counter(cost):
    model = unique_model()

    response = generate(model, cost=cost)

    assert response.estimated_cost is None
    assert cost_total(model) == 0
    assert requests_total(model, "success") == 1


def test_exception_is_reraised_after_being_recorded(caplog):
    model = unique_model()
    error = TimeoutError("provider timed out")

    with caplog.at_level(
        logging.ERROR,
        logger="app.adapters.litellm_adapter",
    ):
        with patch(PERF_COUNTER, fake_clock(5.0, 5.75)):
            with pytest.raises(TimeoutError) as exc_info:
                generate(model, error=error)

    # The original exception reaches the caller unchanged...
    assert exc_info.value is error

    # ...after the failure was counted, timed and logged.
    assert requests_total(model, "error") == 1
    assert latency_count(model) == 1
    assert latency_sum(model) == pytest.approx(0.75)

    [record] = [
        r for r in caplog.records
        if r.getMessage() == "Model execution failed"
    ]
    assert record.exc_info[1] is error
    assert record.model == model



# Limits and retries.


def make_litellm_error(cls, message="provider error"):
    return cls(message=message, llm_provider=PROVIDER, model="m")


def test_timeout_and_output_limit_are_always_sent():
    request = ModelRequest(
        model_provider=PROVIDER,
        model_name=unique_model(),
        prompt="Hi",
        parameters={},
    )

    with patch(COMPLETION, return_value=make_response()) as completion, patch(
        COMPLETION_COST,
        return_value=0.0,
    ):
        LiteLLMAdapter(max_retries=1).generate(request)

    kwargs = completion.call_args.kwargs
    assert kwargs["timeout"] == settings.model_timeout_seconds
    assert kwargs["max_tokens"] == settings.model_default_max_output_tokens
    assert kwargs["drop_params"] is True


def test_limits_above_the_platform_maximum_are_lowered():
    request = ModelRequest(
        model_provider=PROVIDER,
        model_name=unique_model(),
        prompt="Hi",
        parameters={"timeout": 10_000, "max_tokens": 1_000_000},
    )

    with patch(COMPLETION, return_value=make_response()) as completion, patch(
        COMPLETION_COST,
        return_value=0.0,
    ):
        LiteLLMAdapter(max_retries=1).generate(request)

    kwargs = completion.call_args.kwargs
    assert kwargs["timeout"] == settings.model_max_timeout_seconds
    assert kwargs["max_tokens"] == settings.model_max_output_tokens


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timed out"),
        make_litellm_error(litellm.RateLimitError),
        make_litellm_error(litellm.ServiceUnavailableError),
        make_litellm_error(litellm.APIConnectionError),
    ],
)
def test_transient_errors_are_retried_with_backoff(error):
    model = unique_model()
    delays = []
    adapter = LiteLLMAdapter(max_retries=3, sleep=delays.append)

    with patch(
        COMPLETION,
        side_effect=[error, error, make_response()],
    ) as completion, patch(COMPLETION_COST, return_value=0.0):
        response = adapter.generate(make_request(model))

    assert response.output == "The bundle costs GHS 50."
    assert completion.call_count == 3
    assert len(delays) == 2
    # Exponential with jitter: the second wait's ceiling is
    # twice the first's.
    assert delays[0] <= settings.model_retry_backoff_seconds
    assert delays[1] <= settings.model_retry_backoff_seconds * 2
    assert requests_total(model, "error") == 2
    assert requests_total(model, "success") == 1


def test_retries_are_bounded():
    model = unique_model()
    error = TimeoutError("timed out")
    adapter = LiteLLMAdapter(max_retries=3, sleep=lambda _: None)

    with patch(COMPLETION, side_effect=error) as completion:
        with pytest.raises(TimeoutError):
            adapter.generate(make_request(model))

    assert completion.call_count == 3


@pytest.mark.parametrize(
    "error",
    [
        make_litellm_error(litellm.BadRequestError),
        make_litellm_error(litellm.AuthenticationError),
        make_litellm_error(litellm.NotFoundError),
        ValueError("invalid configuration"),
    ],
)
def test_permanent_errors_are_not_retried(error):
    adapter = LiteLLMAdapter(max_retries=3, sleep=lambda _: None)

    with patch(COMPLETION, side_effect=error) as completion:
        with pytest.raises(type(error)):
            adapter.generate(make_request(unique_model()))

    assert completion.call_count == 1
