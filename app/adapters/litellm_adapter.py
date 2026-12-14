from typing import Any

import litellm
from litellm import completion

from app.adapters.base import (
    ModelAdapter,
    ModelRequest,
    ModelResponse,
)


class LiteLLMAdapter(ModelAdapter):

    def generate(self, request: ModelRequest) -> ModelResponse:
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