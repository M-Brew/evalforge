from app.evaluation.contracts import (
    EvaluationInput,
    EvaluationOutcome,
)
from app.evaluation.evaluators.base import (
    BaseEvaluator,
    EvaluatorOptions,
)


class ExactMatchOptions(EvaluatorOptions):
    case_sensitive: bool = False
    strip_whitespace: bool = True


class ExactMatchEvaluator(BaseEvaluator):

    name = "exact_match"

    category = "reference"
    description = "The answer is exactly the reference answer."
    requirements = ("reference_answer",)

    options_model = ExactMatchOptions

    def __init__(
        self,
        case_sensitive: bool = False,
        strip_whitespace: bool = True,
    ):
        self.case_sensitive = case_sensitive
        self.strip_whitespace = strip_whitespace

    def evaluate(
        self,
        data: EvaluationInput,
    ) -> EvaluationOutcome:

        if data.reference is None:
            raise ValueError(
                "Exact match requires a reference answer."
            )

        actual = data.output
        expected = data.reference

        if self.strip_whitespace:
            actual = actual.strip()
            expected = expected.strip()

        if not self.case_sensitive:
            actual = actual.casefold()
            expected = expected.casefold()

        matched = actual == expected

        return EvaluationOutcome(
            evaluator_name=self.name,
            score=1.0 if matched else 0.0,
            passed=matched,
            explanation=(
                "The generated answer exactly matched "
                "the reference."
                if matched
                else
                "The generated answer did not exactly "
                "match the reference."
            ),
            details={
                "expected": data.reference,
                "actual": data.output,
                "case_sensitive": self.case_sensitive,
                "strip_whitespace": self.strip_whitespace,
            },
        )