"""
Calls an application's HTTP endpoint for an endpoint experiment.

For each example the endpoint receives a POST with a JSON body

    {"input": {...}, "parameters": {...}, "example_id": "..."}

and an Idempotency-Key header that stays the same if the request
is retried, and replies with JSON holding the retrieved contexts
and, in "rag" mode, the answer. Where those are in the reply is set
by the target's response mapping.

Requests are checked by url_safety before they are sent and go to
the address that was checked, never through a proxy, and redirects
are not followed. Timeouts, connection errors, 408, 425, 429 and
500/502/503/504 responses are retried with backoff; other errors
fail at once.
"""

import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from opentelemetry import trace

from app.adapters.retry import backoff_delay
from app.adapters.target_config import HttpTarget
from app.adapters.url_safety import (
    Resolver,
    UnsafeTargetURLError,
    resolve_target_url,
    system_resolver,
)
from app.core.config import settings
from app.evaluation.passages import to_passage
from app.observability.metrics import (
    TARGET_LATENCY,
    TARGET_REQUESTS,
    TARGET_RETRIES,
)
from app.observability.tracing import get_tracer


logger = logging.getLogger(__name__)
tracer = get_tracer(__name__)

USER_AGENT = "EvalForge"

TRANSIENT_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})

TRANSIENT_ERRORS: tuple[type[BaseException], ...] = (
    httpx.TimeoutException,
    httpx.NetworkError,
    httpx.RemoteProtocolError,
)

# Longest piece of an error response quoted in a result's error.
MAX_ERROR_BODY_CHARACTERS = 300

_MISSING = object()


class TargetError(Exception):
    """The endpoint call failed and retrying would not help."""

    def __init__(self, message: str, *, body: Any = None):
        super().__init__(message)
        # The decoded response, when it arrived but could not be
        # read with the response mapping. Shown by the target
        # test endpoint, never stored.
        self.body = body


class TransientTargetError(TargetError):
    """The endpoint call failed in a way that may not recur."""


@dataclass(frozen=True)
class TargetRequest:
    target: HttpTarget
    input: dict[str, Any]
    # The example's external_id, if it has one.
    example_id: str | None
    # The same for every attempt at one example.
    idempotency_key: str


@dataclass
class TargetResponse:
    # None in retrieval mode.
    answer: str | None
    # Passages as {id, text, rank, score}, in the order returned.
    contexts: list[dict[str, Any]]
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost: float | None = None
    raw: dict[str, Any] | list[Any] | None = field(default=None, repr=False)


class TargetAdapter(ABC):

    @abstractmethod
    def call(self, request: TargetRequest) -> TargetResponse:
        """
        Call the endpoint for one example. Raises TargetError if
        it fails; never returns a partial response.
        """
        raise NotImplementedError


class HttpTargetAdapter(TargetAdapter):

    def __init__(
        self,
        *,
        max_retries: int | None = None,
        backoff_seconds: float | None = None,
        backoff_max_seconds: float | None = None,
        max_response_bytes: int | None = None,
        resolver: Resolver = system_resolver,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.max_attempts = max(
            1,
            max_retries if max_retries is not None
            else settings.model_max_retries,
        )
        self.backoff_seconds = (
            backoff_seconds if backoff_seconds is not None
            else settings.model_retry_backoff_seconds
        )
        self.backoff_max_seconds = (
            backoff_max_seconds if backoff_max_seconds is not None
            else settings.model_retry_backoff_max_seconds
        )
        self.max_response_bytes = (
            max_response_bytes or settings.target_max_response_bytes
        )
        self.resolver = resolver
        self.transport = transport
        self.sleep = sleep

    def call(self, request: TargetRequest) -> TargetResponse:
        mode = request.target.mode

        with tracer.start_as_current_span("target.call") as span:
            span.set_attribute("target.mode", mode)

            for attempt in range(1, self.max_attempts + 1):
                try:
                    response = self._call_once(request)
                    span.set_attribute("target.attempts", attempt)
                    return response

                except TransientTargetError as exc:
                    if attempt == self.max_attempts:
                        span.record_exception(exc)
                        span.set_status(
                            trace.Status(trace.StatusCode.ERROR)
                        )
                        raise TargetError(
                            f"{exc} (after {attempt} attempts)"
                        ) from exc

                    delay = backoff_delay(
                        attempt,
                        base_seconds=self.backoff_seconds,
                        max_seconds=self.backoff_max_seconds,
                    )

                    TARGET_RETRIES.labels(mode=mode).inc()

                    logger.warning(
                        "Transient endpoint error; retrying",
                        extra={
                            "attempt": attempt,
                            "max_attempts": self.max_attempts,
                            "retry_in_seconds": round(delay, 2),
                            "error": str(exc),
                        },
                    )

                    self.sleep(delay)

                except TargetError as exc:
                    span.record_exception(exc)
                    span.set_status(trace.Status(trace.StatusCode.ERROR))
                    raise

        raise AssertionError("unreachable")

    def _call_once(self, request: TargetRequest) -> TargetResponse:
        target = request.target
        mode = target.mode
        start = time.perf_counter()

        try:
            body = self._send(request)

            try:
                response = parse_response(body, target)

            except TargetError as exc:
                exc.body = body
                raise

        except TargetError:
            TARGET_REQUESTS.labels(mode=mode, status="error").inc()
            TARGET_LATENCY.labels(mode=mode).observe(
                time.perf_counter() - start
            )
            raise

        latency_seconds = time.perf_counter() - start

        TARGET_REQUESTS.labels(mode=mode, status="success").inc()
        TARGET_LATENCY.labels(mode=mode).observe(latency_seconds)

        response.latency_ms = int(latency_seconds * 1000)

        # Metadata only: inputs and responses are never logged.
        logger.info(
            "Endpoint call completed",
            extra={
                "mode": mode,
                "latency_seconds": latency_seconds,
                "contexts": len(response.contexts),
            },
        )

        return response

    def _send(self, request: TargetRequest) -> Any:
        """POST the request; return the decoded JSON body."""

        target = request.target

        try:
            url, address = resolve_target_url(
                target.url,
                resolver=self.resolver,
            )

        except UnsafeTargetURLError as exc:
            raise TargetError(str(exc)) from exc

        headers = {
            # The connection goes to the checked address; the Host
            # header and TLS server name keep the real host, so
            # virtual hosting and certificate checks work.
            "Host": url.host_header,
            "Idempotency-Key": request.idempotency_key,
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }

        extensions = (
            {"sni_hostname": url.host}
            if url.scheme == "https"
            else {}
        )

        payload = {
            "input": request.input,
            "parameters": target.parameters,
            "example_id": request.example_id,
        }

        try:
            with httpx.Client(
                timeout=target.timeout_seconds,
                follow_redirects=False,
                # Never through HTTP(S)_PROXY: the request must go
                # to the address that was checked.
                trust_env=False,
                transport=self.transport,
            ) as client:
                with client.stream(
                    "POST",
                    url.with_address(address),
                    json=payload,
                    headers=headers,
                    extensions=extensions,
                ) as response:
                    content = self._read(response)
                    status = response.status_code
                    location = response.headers.get("location")

        except TRANSIENT_ERRORS as exc:
            raise TransientTargetError(
                f"The endpoint request failed: "
                f"{type(exc).__name__}"
                + (f": {exc}" if str(exc) else "")
            ) from exc

        except httpx.HTTPError as exc:
            raise TargetError(
                f"The endpoint request failed: {type(exc).__name__}: {exc}"
            ) from exc

        if 300 <= status < 400:
            raise TargetError(
                f"The endpoint redirected (HTTP {status}"
                + (f" to {location}" if location else "")
                + "). Redirects are not followed: use the final URL."
            )

        if status >= 400:
            message = (
                f"The endpoint returned HTTP {status}: "
                f"{error_excerpt(content)}"
            )

            if status in TRANSIENT_STATUSES:
                raise TransientTargetError(message)

            raise TargetError(message)

        try:
            return json.loads(content)

        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise TargetError(
                f"The endpoint's response is not JSON: "
                f"{error_excerpt(content)}"
            ) from exc

    def _read(self, response: httpx.Response) -> bytes:
        chunks = []
        size = 0

        for chunk in response.iter_bytes():
            size += len(chunk)

            if size > self.max_response_bytes:
                raise TargetError(
                    f"The endpoint's response is larger than "
                    f"{self.max_response_bytes} bytes "
                    f"(TARGET_MAX_RESPONSE_BYTES)."
                )

            chunks.append(chunk)

        return b"".join(chunks)


def error_excerpt(content: bytes) -> str:
    text = content.decode("utf-8", errors="replace").strip()

    if not text:
        return "(empty body)"

    if len(text) > MAX_ERROR_BODY_CHARACTERS:
        return text[:MAX_ERROR_BODY_CHARACTERS] + "..."

    return text


def get_path(value: Any, path: str) -> Any:
    """Follow a dot-separated path of keys and list indexes."""

    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]

        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]

        else:
            return _MISSING

    return value


def parse_response(body: Any, target: HttpTarget) -> TargetResponse:
    """Read the answer, contexts and usage the mapping points to."""

    mapping = target.response

    answer = None

    if target.mode == "rag":
        answer = get_path(body, mapping.answer_path)

        if answer is _MISSING:
            raise TargetError(
                f"The endpoint's response has no answer at "
                f"{mapping.answer_path!r}. Set the target's "
                f"response.answer_path."
            )

        if not isinstance(answer, str):
            raise TargetError(
                f"The answer at {mapping.answer_path!r} is not text."
            )

    contexts = get_path(body, mapping.contexts_path)

    if contexts is _MISSING:
        raise TargetError(
            f"The endpoint's response has no contexts at "
            f"{mapping.contexts_path!r}. Set the target's "
            f"response.contexts_path."
        )

    if not isinstance(contexts, list):
        raise TargetError(
            f"The contexts at {mapping.contexts_path!r} are not a list."
        )

    passages = []

    for rank, item in enumerate(contexts, start=1):
        if isinstance(item, dict):
            text = item.get(mapping.text_key)

            if text is None and mapping.text_key == "text":
                text = item.get("content")

            item = {
                "text": text,
                "id": item.get(mapping.id_key),
                "score": item.get(mapping.score_key),
            }

        try:
            passages.append(to_passage(item, rank).model_dump())

        except ValueError as exc:
            raise TargetError(
                f"Context {rank} in the endpoint's response is "
                f"invalid: {exc} (text is read from "
                f"{mapping.text_key!r}, the id from "
                f"{mapping.id_key!r})."
            ) from exc

    usage = (
        get_path(body, mapping.usage_path)
        if mapping.usage_path
        else _MISSING
    )

    if not isinstance(usage, dict):
        usage = {}

    return TargetResponse(
        answer=answer,
        contexts=passages,
        latency_ms=0,
        input_tokens=count(usage.get("input_tokens")),
        output_tokens=count(usage.get("output_tokens")),
        estimated_cost=amount(usage.get("cost")),
        raw=body,
    )


def count(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value

    return None


def amount(value: Any) -> float | None:
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value >= 0
    ):
        return float(value)

    return None
