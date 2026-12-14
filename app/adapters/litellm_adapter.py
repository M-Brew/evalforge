from typing import Any

import litellm
from litellm import completion, completion_cost

from app.adapters.base import (
    ModelAdapter,
    ModelRequest,
    ModelResponse,
)

import logging
import time

from app.observability.metrics import (
    MODEL_REQUESTS,
    MODEL_LATENCY,
    MODEL_INPUT_TOKENS,
    MODEL_OUTPUT_TOKENS,
    MODEL_COST,
)

from app.observability.tracing import get_tracer
from opentelemetry import trace


logger = logging.getLogger(__name__)
tracer = get_tracer(__name__)


class LiteLLMAdapter(ModelAdapter):

    def generate(self, request: ModelRequest) -> ModelResponse:
        provider = request.model_provider
        model = request.model_name

        start = time.perf_counter()

        with tracer.start_as_current_span("model.generate") as span:
            span.set_attribute("llm.provider", provider)
            span.set_attribute("llm.model", model)

            try:
                # Keep your existing LiteLLM invocation here.
                response = completion(
                    model=f"{provider}/{model}",
                    messages=[
                        {
                            "role": "user",
                            "content": request.prompt,
                        }
                    ],
                    **self._filter_parameters(request.parameters),
                )

                # Keep your existing response extraction.
                output = self._extract_output(response)

                usage = response.usage

                input_tokens = (
                    usage.prompt_tokens
                    if usage else None
                )

                output_tokens = (
                    usage.completion_tokens
                    if usage else None
                )

                try:
                    estimated_cost = completion_cost(
                        completion_response=response
                    )
                except Exception:
                    estimated_cost = None

                latency_seconds = time.perf_counter() - start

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
                    estimated_cost=estimated_cost,
                )

            except Exception as exc:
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

                span.record_exception(exc)
                span.set_status(
                    trace.Status(
                        trace.StatusCode.ERROR,
                        str(exc),
                    )
                )

                logger.exception(
                    "Model execution failed",
                    extra={
                        "provider": provider,
                        "model": model,
                        "latency_seconds": latency_seconds,
                    },
                )

                raise

    # def generate(self, request: ModelRequest) -> ModelResponse:
        model_identifier = self._build_model_identifier(
            request.model_provider,
            request.model_name,
        )

        parameters = self._filter_parameters(
            request.parameters
        )

        response = completion(
            model=model_identifier,
            messages=[
                {
                    "role": "user",
                    "content": request.prompt,
                }
            ],
            **parameters,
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

        estimated_cost = self._estimate_cost(response)

        return ModelResponse(
            output=output,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost=estimated_cost,
        )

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
        allowed_parameters = {
            "temperature",
            "max_tokens",
            "top_p",
            "frequency_penalty",
            "presence_penalty",
            "stop",
            "seed",
            "timeout",
        }

        return {
            key: value
            for key, value in parameters.items()
            if key in allowed_parameters
        }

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

    @staticmethod
    def _estimate_cost(response: Any) -> float | None:
        try:
            cost = litellm.completion_cost(
                completion_response=response
            )

            return float(cost) if cost is not None else None

        except Exception:
            # Cost metadata is optional. Never invent a value.
            return None