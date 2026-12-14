from unittest.mock import Mock, patch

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
            "app.adapters.litellm_adapter.litellm.completion_cost",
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