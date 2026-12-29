import pytest

from app.experiments.prompt_renderer import (
    PromptRenderer,
    PromptRenderingError,
)


def test_renders_simple_variable():
    renderer = PromptRenderer()

    result = renderer.render(
        "Answer this: {{ question }}",
        {"question": "What is the price of the 5GB bundle?"},
    )

    assert result == (
        "Answer this: What is the price of the 5GB bundle?"
    )


def test_renders_multiple_variables():
    renderer = PromptRenderer()

    result = renderer.render(
        "Customer type: {{ customer_type }}. "
        "Question: {{ question }}",
        {
            "customer_type": "prepaid",
            "question": "How do I buy data?",
        },
    )

    assert "prepaid" in result
    assert "How do I buy data?" in result


def test_missing_variable_raises_error():
    renderer = PromptRenderer()

    with pytest.raises(PromptRenderingError):
        renderer.render(
            "Answer this: {{ question }}",
            {"query": "How do I buy data?"},
        )


def test_empty_template_raises_error():
    renderer = PromptRenderer()

    with pytest.raises(PromptRenderingError):
        renderer.render(
            " ",
            {"question": "Hello"},
        )


def test_non_dictionary_variables_raise_error():
    renderer = PromptRenderer()

    with pytest.raises(PromptRenderingError):
        renderer.render(
            "Hello {{ name }}",
            "not a dictionary",
        )

def test_renders_question_and_context_from_input():
    renderer = PromptRenderer()

    result = renderer.render(
        "Context:\n{{ context }}\n\nQuestion:\n{{ question }}",
        {
            "question": "What is the price of the 5GB bundle?",
            "context": "The 5GB bundle costs GHS 50.",
        },
    )

    assert result == (
        "Context:\nThe 5GB bundle costs GHS 50.\n\n"
        "Question:\nWhat is the price of the 5GB bundle?"
    )


def test_missing_variable_error_names_variable_and_available_inputs():
    renderer = PromptRenderer()

    with pytest.raises(PromptRenderingError) as exc_info:
        renderer.render(
            "{{ context }}\n{{ question }}",
            {"question": "How do I buy data?"},
        )

    message = str(exc_info.value)

    assert "'context' is undefined" in message
    assert "available from the example input: question" in message


def test_missing_nested_value_raises_error():
    renderer = PromptRenderer()

    with pytest.raises(PromptRenderingError):
        renderer.render(
            "Plan: {{ customer.plan }}",
            {"customer": {"name": "Ama"}},
        )


def test_optional_variable_can_be_guarded():
    renderer = PromptRenderer()
    template = (
        "{% if context is defined %}Context: {{ context }}\n"
        "{% endif %}Question: {{ question }}"
    )

    without_context = renderer.render(
        template,
        {"question": "Hi?"},
    )
    with_context = renderer.render(
        template,
        {"question": "Hi?", "context": "Facts."},
    )

    assert without_context == "Question: Hi?"
    assert with_context == "Context: Facts.\nQuestion: Hi?"


def test_input_keys_that_clash_with_python_arguments_render():
    # Passing variables as **kwargs made a "self" key raise
    # TypeError for every template.
    renderer = PromptRenderer()

    result = renderer.render(
        "{{ question }} / {{ fields['user-id'] }}",
        {
            "question": "a",
            "self": "unused",
            "fields": {"user-id": "b"},
        },
    )

    assert result == "a / b"


@pytest.mark.parametrize(
    "template",
    [
        "{{ ''.__class__.__mro__ }}",
        "{{ question.__class__.__init__.__globals__ }}",
        "{{ cycler.__init__.__globals__.os }}",
    ],
)
def test_templates_cannot_reach_python_internals(template):
    renderer = PromptRenderer()

    with pytest.raises(PromptRenderingError):
        renderer.render(
            template,
            {"question": "Hello"},
        )


def test_passages_filter_numbers_retrieved_passages():
    renderer = PromptRenderer()

    result = renderer.render(
        "Context:\n{{ context | passages }}",
        {"context": [{"id": "d1", "text": "First."}, "Second."]},
    )

    assert result == "Context:\n[1] First.\n\n[2] Second."


def test_passages_filter_leaves_text_unchanged():
    renderer = PromptRenderer()

    result = renderer.render(
        "{{ context | passages }}",
        {"context": "Plain context."},
    )

    assert result == "Plain context."


def test_passages_filter_reports_a_passage_without_text():
    renderer = PromptRenderer()

    with pytest.raises(PromptRenderingError, match="Passage 1 has no text"):
        renderer.render(
            "{{ context | passages }}",
            {"context": [{"id": "d1"}]},
        )
