import pytest

from app.services.experiment_service import (
    InvalidExperimentConfigurationError,
    validate_prompt_template,
)


EXAMPLES = [
    ("q001", {"question": "A?", "context": "Facts A."}),
    ("q002", {"question": "B?", "context": "Facts B."}),
]


def test_accepts_template_using_available_inputs():
    validate_prompt_template(
        "{{ context }}\n{{ question }}",
        EXAMPLES,
    )


def test_rejects_template_missing_a_variable_and_names_examples():
    with pytest.raises(InvalidExperimentConfigurationError) as exc_info:
        validate_prompt_template(
            "{{ question }} ({{ language }})",
            EXAMPLES,
        )

    message = str(exc_info.value)
    assert "2 example(s)" in message
    assert "example 'q001'" in message
    assert "'language' is undefined" in message


def test_rejects_template_when_only_some_examples_lack_a_variable():
    examples = [
        *EXAMPLES,
        (None, {"question": "C?"}),
    ]

    with pytest.raises(
        InvalidExperimentConfigurationError,
        match=r"1 example\(s\).*example 3:",
    ):
        validate_prompt_template(
            "{{ context }}\n{{ question }}",
            examples,
        )


def test_accepts_guarded_optional_variable():
    validate_prompt_template(
        "{% if context is defined %}{{ context }}\n{% endif %}"
        "{{ question }}",
        [*EXAMPLES, ("q003", {"question": "C?"})],
    )


def test_rejects_reference_fields_in_template():
    with pytest.raises(
        InvalidExperimentConfigurationError,
        match="'reference_answer' is undefined",
    ):
        validate_prompt_template(
            "{{ question }} {{ reference_answer }}",
            EXAMPLES,
        )


def test_reports_at_most_three_failures():
    examples = [
        (f"q{i}", {"question": "?"}) for i in range(5)
    ]

    with pytest.raises(InvalidExperimentConfigurationError) as exc_info:
        validate_prompt_template("{{ context }}", examples)

    message = str(exc_info.value)
    assert "5 example(s)" in message
    assert "(2 more not shown)" in message
    assert "example 'q3'" not in message


def test_rejects_template_syntax_errors():
    with pytest.raises(
        InvalidExperimentConfigurationError,
        match="Could not render prompt",
    ):
        validate_prompt_template("{{ question ", EXAMPLES)
