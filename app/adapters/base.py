from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class ModelRequest:
    model_provider: str
    model_name: str
    prompt: str
    parameters: dict[str, Any]


@dataclass
class ModelResponse:
    output: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost: float | None = None
    raw_response: dict[str, Any] | None = None


class ModelAdapter(ABC):

    @abstractmethod
    def generate(self, request: ModelRequest) -> ModelResponse:
        """
        Generate a response from a language model.

        Implementations must raise an exception if generation
        fails. They should not silently return an empty response.
        """
        raise NotImplementedError