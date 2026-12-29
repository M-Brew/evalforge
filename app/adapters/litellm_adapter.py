import logging
import time
from collections.abc import Callable
from typing import Any

import litellm
from litellm import completion, completion_cost
from opentelemetry import trace

from app.adapters.base import (
    ModelAdapter,
    ModelRequest,
    ModelResponse,
)
from app.adapters.retry import backoff_delay
from app.core.config import settings
from app.observability.metrics import (
    MODEL_COST,
    MODEL_INPUT_TOKENS,
    MODEL_LATENCY,
    MODEL_OUTPUT_TOKENS,
    MODEL_REQUESTS,
    MODEL_RETRIES,
)
from app.observability.tracing import get_tracer


logger = logging.getLogger(__name__)
tracer = get_tracer(__name__)


# Provider errors worth retrying: the same request may succeed
# shortly. Everything else (invalid request, bad credentials,
# unknown model, context window exceeded, content policy) fails
# the same way every time, so it is raised at once.
TRANSIENT_PROVIDER_ERRORS: tuple[type[BaseException], ...] = (
    litellm.Timeout,
    litellm.RateLimitError,
    litellm.APIConnectionError,
    litellm.ServiceUnavailableError,
    litellm.InternalServerError,
    litellm.BadGatewayError,
    TimeoutError,
    ConnectionError,
)

ALLOWED_PARAMETERS = frozenset({
    "temperature",
    "max_tokens",
    "top_p",
    "frequency_penalty",
    "presence_penalty",
    "stop",
    "seed",
    "timeout",
})


def is_transient_error(exc: BaseException) -> bool:
    return isinstance(exc, TRANSIENT_PROVIDER_ERRORS)


class LiteLLMAdapter(ModelAdapter):
    """
    Calls models through LiteLLM, with a timeout and an output
    token limit on every request and bounded retries for
    transient provider errors.
    """

    def __init__(
        self,
        *,
        max_retries: int | None = None,
        backoff_seconds: float | None = None,
        backoff_max_seconds: float | None = None,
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
        self.sleep = sleep

    def generate(self, request: ModelRequest) -> ModelResponse:
        provider = request.model_provider
        model = request.model_name

        with tracer.start_as_current_span("model.generate") as span:
            span.set_attribute("llm.provider", provider)
            span.set_attribute("llm.model", model)

            for attempt in range(1, self.max_attempts + 1):
                try:
                    response = self._generate_once(request)
                    span.set_attribute("llm.attempts", attempt)
                    return response

                except Exception as exc:
                    retry = (
                        is_transient_error(exc)
                        and attempt < self.max_attempts
                    )

                    if not retry:
                        span.set_attribute("llm.attempts", attempt)
                        span.record_exception(exc)
                        span.set_status(
                            trace.Status(
                                trace.StatusCode.ERROR,
                                type(exc).__name__,
                            )
                        )
                        raise

                    delay = self._backoff(attempt)

                    MODEL_RETRIES.labels(provider=provider).inc()

                    logger.warning(
                        "Transient model error; retrying",
                        extra={
                            "provider": provider,
                            "model": model,
                            "attempt": attempt,
                            "max_attempts": self.max_attempts,
                            "retry_in_seconds": round(delay, 2),
                            "error_type": type(exc).__name__,
                        },
                    )

                    self.sleep(delay)

        raise AssertionError("unreachable")

    def _backoff(self, attempt: int) -> float:
        """Exponential backoff with jitter: about 1s, 2s, 4s..."""

        return backoff_delay(
            attempt,
            base_seconds=self.backoff_seconds,
            max_seconds=self.backoff_max_seconds,
        )

    def _generate_once(self, request: ModelRequest) -> ModelResponse:
        """One provider call, with its metrics and logging."""

        provider = request.model_provider
        model = request.model_name

        start = time.perf_counter()

        try:
            response = completion(
                model=self._build_model_identifier(provider, model),
                messages=[
                    {
                        "role": "user",
                        "content": request.prompt,
                    }
                ],
                # Providers differ in the parameters they accept;
                # LiteLLM drops the ones a provider does not
                # support instead of failing the request.
                drop_params=True,
                **self._build_parameters(request.parameters),
            )

            output = self._extract_output(response)

            usage = getattr(response, "usage", None)

            input_tokens = (
                getattr(usage, "prompt_tokens", None)
                if usage else None
            )

            output_tokens = (
                getattr(usage, "completion_tokens", None)
                if usage else None
            )

            try:
                estimated_cost = completion_cost(
                    completion_response=response
                )
            except Exception:
                # Cost metadata is optional. Never invent a value.
                estimated_cost = None

            latency_seconds = time.perf_counter() - start

            span = trace.get_current_span()

            span.set_attribute(
                "llm.usage.input_tokens",
                input_tokens or 0,
            )

            span.set_attribute(
                "llm.usage.output_tokens",
                output_tokens or 0,
            )

            span.set_attribute(
                "llm.request.duration_seconds",
                latency_seconds,
            )

            MODEL_REQUESTS.labels(
                provider=provider,
                model=model,
                status="success",
            ).inc()

            MODEL_LATENCY.labels(
                provider=provider,
                model=model,
            ).observe(latency_seconds)

            if input_tokens is not None:
                MODEL_INPUT_TOKENS.labels(
                    provider=provider,
                    model=model,
                ).inc(input_tokens)

            if output_tokens is not None:
                MODEL_OUTPUT_TOKENS.labels(
                    provider=provider,
                    model=model,
                ).inc(output_tokens)

            if estimated_cost is not None:
                MODEL_COST.labels(
                    provider=provider,
                    model=model,
                    currency="USD",
                ).inc(float(estimated_cost))

            # Metadata only: prompts and outputs are never logged.
            logger.info(
                "Model execution completed",
                extra={
                    "provider": provider,
                    "model": model,
                    "latency_seconds": latency_seconds,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                },
            )

            return ModelResponse(
                output=output,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost=(
                    float(estimated_cost)
                    if estimated_cost is not None
                    else None
                ),
            )

        except Exception:
            latency_seconds = time.perf_counter() - start

            MODEL_REQUESTS.labels(
                provider=provider,
                model=model,
                status="error",
            ).inc()

            MODEL_LATENCY.labels(
                provider=provider,
                model=model,
            ).observe(latency_seconds)

            logger.exception(
                "Model execution failed",
                extra={
                    "provider": provider,
                    "model": model,
                    "latency_seconds": latency_seconds,
                },
            )

            raise

    @staticmethod
    def _build_model_identifier(
        provider: str,
        model_name: str,
    ) -> str:
        provider = provider.strip().lower()
        model_name = model_name.strip()

        if not provider or not model_name:
            raise ValueError(
                "Model provider and model name are required."
            )

        return f"{provider}/{model_name}"

    @staticmethod
    def _filter_parameters(
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            key: value
            for key, value in parameters.items()
            if key in ALLOWED_PARAMETERS
        }

    @classmethod
    def _build_parameters(
        cls,
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        """
        The experiment's parameters, with a timeout and an output
        token limit always set: a request must never wait or
        generate without bound. Values above the platform's
        limits are lowered to them.
        """

        built = cls._filter_parameters(parameters)

        timeout = built.get("timeout") or settings.model_timeout_seconds
        built["timeout"] = min(
            float(timeout),
            settings.model_max_timeout_seconds,
        )

        max_tokens = (
            built.get("max_tokens")
            or settings.model_default_max_output_tokens
        )
        built["max_tokens"] = min(
            int(max_tokens),
            settings.model_max_output_tokens,
        )

        return built

    @staticmethod
    def _extract_output(response: Any) -> str:
        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise RuntimeError(
                "The model provider returned an invalid response."
            ) from exc

        if isinstance(content, str):
            return content

        if content is None:
            return ""

        # Some providers return structured content blocks.
        if isinstance(content, list):
            text_parts = []

            for item in content:
                if isinstance(item, dict) and item.get("text"):
                    text_parts.append(item["text"])

            return "\n".join(text_parts)

        return str(content)
