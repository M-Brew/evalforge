from typing import Any

from jinja2 import (
    StrictUndefined,
    TemplateError,
    UndefinedError,
)
from jinja2.sandbox import SandboxedEnvironment

from app.evaluation.passages import format_context


class PromptRenderingError(Exception):
    pass


class PromptRenderer:
    """
    Render experiment prompt templates.

    The variables passed to render() are the only values a template
    can see. The experiment runner passes a dataset example's
    `input` object, so reference answers, reference context and
    metadata are never available to a prompt unless a dataset
    deliberately copies them into `input`.

    Templates come from API users, so they run in Jinja2's sandbox,
    which blocks access to Python internals. Undefined variables
    raise an error instead of rendering as empty strings.

    The `passages` filter renders a list of retrieved passages as
    numbered text (`{{ context | passages }}`); a string is left
    unchanged.
    """

    def __init__(self):
        self.environment = SandboxedEnvironment(
            undefined=StrictUndefined,
            autoescape=False,
        )

        self.environment.filters["passages"] = render_passages

    def render(
        self,
        template: str,
        variables: dict[str, Any],
    ) -> str:
        if not template or not template.strip():
            raise PromptRenderingError(
                "Prompt template cannot be empty."
            )

        if not isinstance(variables, dict):
            raise PromptRenderingError(
                "Prompt variables must be an object."
            )

        try:
            compiled = self.environment.from_string(template)

            # Pass the mapping positionally so that any key name,
            # including ones that are not valid Python argument
            # names, is available to the template.
            rendered = compiled.render(variables)

        except UndefinedError as exc:
            available = ", ".join(sorted(variables)) or "none"

            raise PromptRenderingError(
                f"Prompt template references a value that is "
                f"not defined: {exc}. Variables available from "
                f"the example input: {available}."
            ) from exc

        except TemplateError as exc:
            raise PromptRenderingError(
                f"Could not render prompt: {exc}"
            ) from exc

        if not rendered.strip():
            raise PromptRenderingError(
                "Rendered prompt cannot be empty."
            )

        return rendered


def render_passages(value: Any) -> str:
    try:
        return format_context(value)

    except ValueError as exc:
        # TemplateError is reported as a rendering error.
        raise TemplateError(str(exc)) from exc
