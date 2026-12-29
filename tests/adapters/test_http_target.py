import json

import httpx
import pytest

from app.adapters.http_target import (
    HttpTargetAdapter,
    TargetError,
    TargetRequest,
)
from app.adapters.target_config import HttpTarget


PUBLIC = "93.184.216.34"

CONTEXTS = [
    {"id": "bundles-01", "text": "The 1GB bundle is valid for 7 days.", "score": 0.9},
    {"id": "bundles-02", "text": "The 5GB bundle costs GHS 50.", "score": 0.4},
]


def public_resolver(host, port):
    return [PUBLIC]


class Endpoint:
    """A mock transport replaying responses and recording requests."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.responses.pop(0)

        if isinstance(response, Exception):
            raise response

        return response


def ok(body, status=200):
    return httpx.Response(status, json=body)


def adapter(endpoint, **overrides):
    options = {
        "max_retries": 3,
        "backoff_seconds": 0.01,
        "backoff_max_seconds": 0.01,
        "resolver": public_resolver,
        "transport": httpx.MockTransport(endpoint),
        "sleep": lambda seconds: None,
    }
    options.update(overrides)
    return HttpTargetAdapter(**options)


def request(**target):
    config = {"url": "https://rag.example.com/query", **target}

    return TargetRequest(
        target=HttpTarget(**config),
        input={"question": "How long is the 1GB bundle valid?"},
        example_id="tel-002",
        idempotency_key="result-123",
    )


def test_sends_input_parameters_and_example_id():
    endpoint = Endpoint(ok({"answer": "7 days.", "contexts": CONTEXTS}))

    adapter(endpoint).call(request(parameters={"top_k": 3}))

    [sent] = endpoint.requests
    assert sent.method == "POST"
    assert json.loads(sent.content) == {
        "input": {"question": "How long is the 1GB bundle valid?"},
        "parameters": {"top_k": 3},
        "example_id": "tel-002",
    }
    assert sent.headers["idempotency-key"] == "result-123"
    assert sent.headers["user-agent"] == "EvalForge"


def test_connects_to_the_checked_address_with_the_real_host():
    endpoint = Endpoint(ok({"answer": "a", "contexts": []}))

    adapter(endpoint).call(request(url="https://rag.example.com:8443/v1/query"))

    [sent] = endpoint.requests
    assert sent.url.host == PUBLIC
    assert sent.url.port == 8443
    assert sent.url.path == "/v1/query"
    assert sent.headers["host"] == "rag.example.com:8443"
    assert sent.extensions["sni_hostname"] == "rag.example.com"


def test_reads_answer_contexts_and_usage():
    endpoint = Endpoint(ok({
        "answer": "It is valid for 7 days.",
        "contexts": CONTEXTS,
        "usage": {"input_tokens": 410, "output_tokens": 12, "cost": 0.0003},
    }))

    response = adapter(endpoint).call(request())

    assert response.answer == "It is valid for 7 days."
    assert response.contexts == [
        {"id": "bundles-01", "text": CONTEXTS[0]["text"], "rank": 1, "score": 0.9},
        {"id": "bundles-02", "text": CONTEXTS[1]["text"], "rank": 2, "score": 0.4},
    ]
    assert (response.input_tokens, response.output_tokens, response.estimated_cost) == (410, 12, 0.0003)
    assert response.latency_ms >= 0


def test_response_mapping_reads_nested_values_and_custom_keys():
    endpoint = Endpoint(ok({
        "data": {
            "reply": "7 days.",
            "sources": [{"doc_id": 7, "content": "The 1GB bundle ...", "relevance": 0.8}],
        }
    }))

    response = adapter(endpoint).call(request(response={
        "answer_path": "data.reply",
        "contexts_path": "data.sources",
        "id_key": "doc_id",
        "text_key": "content",
        "score_key": "relevance",
        "usage_path": None,
    }))

    assert response.answer == "7 days."
    assert response.contexts == [
        {"id": "7", "text": "The 1GB bundle ...", "rank": 1, "score": 0.8}
    ]


def test_list_indexes_in_paths_and_plain_text_contexts():
    endpoint = Endpoint(ok({"results": [{"answer": "a", "passages": ["One.", "Two."]}]}))

    response = adapter(endpoint).call(request(response={
        "answer_path": "results.0.answer",
        "contexts_path": "results.0.passages",
    }))

    assert [c["text"] for c in response.contexts] == ["One.", "Two."]
    assert response.contexts[0]["id"] is None


def test_retrieval_mode_needs_no_answer():
    endpoint = Endpoint(ok({"contexts": CONTEXTS}))

    response = adapter(endpoint).call(request(mode="retrieval"))

    assert response.answer is None
    assert len(response.contexts) == 2


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"contexts": []}, "no answer at 'answer'"),
        ({"answer": 7, "contexts": []}, "not text"),
        ({"answer": "a"}, "no contexts at 'contexts'"),
        ({"answer": "a", "contexts": "text"}, "not a list"),
        ({"answer": "a", "contexts": [{"id": "x"}]}, "Context 1 .* invalid"),
    ],
)
def test_unreadable_responses_fail_without_retry_and_keep_the_body(body, message):
    endpoint = Endpoint(ok(body))

    with pytest.raises(TargetError, match=message) as exc_info:
        adapter(endpoint).call(request())

    assert len(endpoint.requests) == 1
    assert exc_info.value.body == body


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_retries_transient_statuses(status):
    endpoint = Endpoint(
        httpx.Response(status, text="busy"),
        ok({"answer": "a", "contexts": []}),
    )

    response = adapter(endpoint).call(request())

    assert response.answer == "a"
    assert len(endpoint.requests) == 2


def test_retries_timeouts_and_connection_errors():
    endpoint = Endpoint(
        httpx.ReadTimeout("slow"),
        httpx.ConnectError("refused"),
        ok({"answer": "a", "contexts": []}),
    )

    adapter(endpoint).call(request())

    assert len(endpoint.requests) == 3


def test_gives_up_after_max_attempts():
    endpoint = Endpoint(*[httpx.Response(503, text="down")] * 3)

    with pytest.raises(TargetError, match="HTTP 503: down \\(after 3 attempts\\)"):
        adapter(endpoint).call(request())


@pytest.mark.parametrize("status", [400, 401, 404, 422])
def test_client_errors_fail_at_once_with_an_excerpt(status):
    endpoint = Endpoint(httpx.Response(status, text="x" * 1000))

    with pytest.raises(TargetError, match=f"HTTP {status}") as exc_info:
        adapter(endpoint).call(request())

    assert len(endpoint.requests) == 1
    assert len(str(exc_info.value)) < 400


def test_redirects_are_not_followed():
    endpoint = Endpoint(httpx.Response(302, headers={"location": "http://169.254.169.254/"}))

    with pytest.raises(TargetError, match="redirected .* Redirects are not followed"):
        adapter(endpoint).call(request())

    assert len(endpoint.requests) == 1


def test_non_json_response_is_an_error():
    endpoint = Endpoint(httpx.Response(200, text="<html>Login</html>"))

    with pytest.raises(TargetError, match="not JSON: <html>Login</html>"):
        adapter(endpoint).call(request())


def test_response_size_is_capped():
    endpoint = Endpoint(ok({"answer": "x" * 5000, "contexts": []}))

    with pytest.raises(TargetError, match="larger than 1000 bytes"):
        adapter(endpoint, max_response_bytes=1000).call(request())


def test_blocked_address_is_never_requested(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "target_allow_private_networks", False)
    endpoint = Endpoint()

    with pytest.raises(TargetError, match="not public"):
        adapter(endpoint, resolver=lambda host, port: ["10.0.0.7"]).call(request())

    assert endpoint.requests == []
