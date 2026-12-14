from app.observability.metrics import (
    MODEL_REQUESTS,
    MODEL_LATENCY,
)


def test_model_request_counter_can_be_incremented():
    before = MODEL_REQUESTS.labels(
        provider="test-provider",
        model="test-model",
        status="success",
    )._value.get()

    MODEL_REQUESTS.labels(
        provider="test-provider",
        model="test-model",
        status="success",
    ).inc()

    after = MODEL_REQUESTS.labels(
        provider="test-provider",
        model="test-model",
        status="success",
    )._value.get()

    assert after == before + 1


def test_model_latency_histogram_records_observation():
    histogram = MODEL_LATENCY.labels(
        provider="test-provider",
        model="test-model",
    )

    before = histogram._sum.get()

    histogram.observe(1.5)

    after = histogram._sum.get()

    assert after == before + 1.5