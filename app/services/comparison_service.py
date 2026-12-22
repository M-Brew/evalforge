from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, func

from app.core.exceptions import NotFoundError, ValidationError

from app.models.entities import (
    Project,
    Experiment,
    ExperimentResult,
    EvaluationResult,
    DatasetExample,
)

from app.analytics.comparison import (
    average,
    percentile,
    percentage_change,
    aggregate_evaluations,
)

from app.analytics.regression import detect_regressions

from app.schemas.comparisons import (
    ExperimentComparisonRead,
    ExperimentSummaryComparison,
    EvaluatorComparison,
    ExampleComparison,
)

from app.analytics.operational_regression import (
    detect_operational_regressions,
)

class ComparisonError(ValidationError):
    """The experiments cannot be compared (422)."""

    code = "INVALID_COMPARISON"


class ComparisonExperimentNotFoundError(NotFoundError):
    code = "EXPERIMENT_NOT_FOUND"


class ComparisonService:
    """
    Compares two experiments. With ``owner_id`` set, both must
    belong to that user's projects; otherwise they are reported
    as not found.
    """

    def __init__(self, db, owner_id: UUID | None = None):
        self.db = db
        self.owner_id = owner_id

    def compare(
        self,
        baseline_experiment_id: UUID,
        candidate_experiment_id: UUID,
        score_regression_threshold: float = 0.05,
        latency_regression_threshold_percentage: float = 20.0,
        cost_regression_threshold_percentage: float = 20.0,
    ) -> ExperimentComparisonRead:

        baseline = self._get_experiment(
            baseline_experiment_id
        )

        candidate = self._get_experiment(
            candidate_experiment_id
        )

        self._validate_experiments(
            baseline,
            candidate,
        )

        baseline_results = self._get_results(
            baseline.id
        )

        candidate_results = self._get_results(
            candidate.id
        )

        baseline_evaluations = self._get_evaluations(
            baseline_results
        )

        candidate_evaluations = self._get_evaluations(
            candidate_results
        )

        summary = self._build_summary(
            baseline_results,
            candidate_results,
            baseline,
            candidate,
        )

        evaluator_comparisons = self._compare_evaluators(
            baseline_evaluations,
            candidate_evaluations,
        )

        example_comparisons, paired_results = (
            self._compare_examples(
                baseline_results,
                candidate_results,
                baseline_evaluations,
                candidate_evaluations,
            )
        )

        regression_report = detect_regressions(
            paired_results,
            threshold=score_regression_threshold,
        )

        regression_report.operational_regressions = (
            detect_operational_regressions(
                summary,
                latency_threshold=(
                    latency_regression_threshold_percentage
                ),
                cost_threshold=(
                    cost_regression_threshold_percentage
                ),
            )
        )

        return ExperimentComparisonRead(
            baseline_experiment_id=baseline.id,
            candidate_experiment_id=candidate.id,
            dataset_version_id=baseline.dataset_version_id,
            summary=summary,
            evaluators=evaluator_comparisons,
            examples=example_comparisons,
            regression_report=regression_report,
        )

    def _get_experiment(self, experiment_id):
        statement = select(Experiment).where(
            Experiment.id == experiment_id
        )

        if self.owner_id is not None:
            statement = statement.join(
                Project,
                Experiment.project_id == Project.id,
            ).where(Project.owner_id == self.owner_id)

        return self.db.execute(statement).scalar_one_or_none()

    def _validate_experiments(
        self,
        baseline,
        candidate,
    ):
        if baseline is None or candidate is None:
            raise ComparisonExperimentNotFoundError(
                "One or both experiments were not found."
            )

        if baseline.id == candidate.id:
            raise ComparisonError(
                "An experiment cannot be compared with itself."
            )

        if baseline.project_id != candidate.project_id:
            raise ComparisonError(
                "Experiments must belong to the same project."
            )

        if (
            baseline.dataset_version_id
            != candidate.dataset_version_id
        ):
            raise ComparisonError(
                "Experiments must use the same dataset version."
            )

        allowed_statuses = {
            "completed",
            "completed_with_errors",
        }

        if baseline.status not in allowed_statuses:
            raise ComparisonError(
                "Baseline experiment has not completed."
            )

        if candidate.status not in allowed_statuses:
            raise ComparisonError(
                "Candidate experiment has not completed."
            )

    def _get_results(self, experiment_id):
        return self.db.execute(
            select(ExperimentResult).where(
                ExperimentResult.experiment_id == experiment_id
            )
        ).scalars().all()

    def _get_evaluations(self, results):
        result_ids = [
            result.id for result in results
        ]

        if not result_ids:
            return []

        return self.db.execute(
            select(EvaluationResult).where(
                EvaluationResult.experiment_result_id.in_(
                    result_ids
                )
            )
        ).scalars().all()

    def _build_summary(
        self,
        baseline_results,
        candidate_results,
        baseline,
        candidate,
    ):
        baseline_completed = [
            result for result in baseline_results
            if result.status == "completed"
        ]

        candidate_completed = [
            result for result in candidate_results
            if result.status == "completed"
        ]

        baseline_failed = sum(
            result.status == "failed"
            for result in baseline_results
        )

        candidate_failed = sum(
            result.status == "failed"
            for result in candidate_results
        )

        total_examples = self.db.execute(
            select(func.count(DatasetExample.id)).where(
                DatasetExample.dataset_version_id
                == baseline.dataset_version_id
            )
        ).scalar_one()

        baseline_success_rate = (
            len(baseline_completed) / total_examples * 100
            if total_examples else 0.0
        )

        candidate_success_rate = (
            len(candidate_completed) / total_examples * 100
            if total_examples else 0.0
        )

        baseline_latencies = [
            result.latency_ms
            for result in baseline_completed
            if result.latency_ms is not None
        ]

        candidate_latencies = [
            result.latency_ms
            for result in candidate_completed
            if result.latency_ms is not None
        ]

        baseline_input_tokens = sum(
            result.input_tokens or 0
            for result in baseline_completed
        )

        candidate_input_tokens = sum(
            result.input_tokens or 0
            for result in candidate_completed
        )

        baseline_output_tokens = sum(
            result.output_tokens or 0
            for result in baseline_completed
        )

        candidate_output_tokens = sum(
            result.output_tokens or 0
            for result in candidate_completed
        )

        baseline_costs = [
            result.estimated_cost
            for result in baseline_completed
        ]

        candidate_costs = [
            result.estimated_cost
            for result in candidate_completed
        ]

        # Only report a complete total when every
        # completed result has a known cost.
        baseline_cost = (
            sum(
                (Decimal(str(cost)) for cost in baseline_costs),
                Decimal("0"),
            )
            if baseline_costs
            and all(cost is not None for cost in baseline_costs)
            else None
        )

        candidate_cost = (
            sum(
                (Decimal(str(cost)) for cost in candidate_costs),
                Decimal("0"),
            )
            if candidate_costs
            and all(cost is not None for cost in candidate_costs)
            else None
        )

        baseline_average_latency = average(
            baseline_latencies
        )

        candidate_average_latency = average(
            candidate_latencies
        )

        return ExperimentSummaryComparison(
            baseline_success_rate=round(
                baseline_success_rate, 2
            ),
            candidate_success_rate=round(
                candidate_success_rate, 2
            ),
            success_rate_delta=round(
                candidate_success_rate
                - baseline_success_rate,
                2,
            ),
            baseline_failed_examples=baseline_failed,
            candidate_failed_examples=candidate_failed,
            baseline_avg_latency_ms=baseline_average_latency,
            candidate_avg_latency_ms=candidate_average_latency,
            latency_change_percentage=percentage_change(
                baseline_average_latency,
                candidate_average_latency,
            ),
            baseline_p95_latency_ms=percentile(
                baseline_latencies, 95
            ),
            candidate_p95_latency_ms=percentile(
                candidate_latencies, 95
            ),
            baseline_input_tokens=baseline_input_tokens,
            candidate_input_tokens=candidate_input_tokens,
            baseline_output_tokens=baseline_output_tokens,
            candidate_output_tokens=candidate_output_tokens,
            baseline_estimated_cost=(
                float(baseline_cost)
                if baseline_cost is not None
                else None
            ),
            candidate_estimated_cost=(
                float(candidate_cost)
                if candidate_cost is not None
                else None
            ),
            cost_change_percentage=percentage_change(
                baseline_cost,
                candidate_cost,
            ),
        )

    def _compare_evaluators(
        self,
        baseline_evaluations,
        candidate_evaluations,
    ):
        baseline_aggregated = aggregate_evaluations(
            baseline_evaluations
        )

        candidate_aggregated = aggregate_evaluations(
            candidate_evaluations
        )

        evaluator_names = sorted(
            set(baseline_aggregated)
            | set(candidate_aggregated)
        )

        comparisons = []

        for name in evaluator_names:
            baseline = baseline_aggregated.get(name, {})
            candidate = candidate_aggregated.get(name, {})

            baseline_average = baseline.get("average")
            candidate_average = candidate.get("average")

            baseline_pass_rate = baseline.get("pass_rate")
            candidate_pass_rate = candidate.get("pass_rate")

            comparisons.append(
                EvaluatorComparison(
                    evaluator_name=name,
                    baseline_average=baseline_average,
                    candidate_average=candidate_average,
                    score_delta=(
                        None
                        if (
                            baseline_average is None
                            or candidate_average is None
                        )
                        else round(
                            candidate_average
                            - baseline_average,
                            4,
                        )
                    ),
                    baseline_pass_rate=baseline_pass_rate,
                    candidate_pass_rate=candidate_pass_rate,
                    pass_rate_delta=(
                        None
                        if (
                            baseline_pass_rate is None
                            or candidate_pass_rate is None
                        )
                        else round(
                            candidate_pass_rate
                            - baseline_pass_rate,
                            2,
                        )
                    ),
                    baseline_sample_count=baseline.get(
                        "sample_count", 0
                    ),
                    candidate_sample_count=candidate.get(
                        "sample_count", 0
                    ),
                )
            )

        return comparisons

    def _compare_examples(
        self,
        baseline_results,
        candidate_results,
        baseline_evaluations,
        candidate_evaluations,
    ):
        baseline_by_example = {
            result.dataset_example_id: result
            for result in baseline_results
        }

        candidate_by_example = {
            result.dataset_example_id: result
            for result in candidate_results
        }

        baseline_eval_by_result = defaultdict(dict)
        candidate_eval_by_result = defaultdict(dict)

        for evaluation in baseline_evaluations:
            baseline_eval_by_result[
                evaluation.experiment_result_id
            ][evaluation.evaluator_name] = evaluation

        for evaluation in candidate_evaluations:
            candidate_eval_by_result[
                evaluation.experiment_result_id
            ][evaluation.evaluator_name] = evaluation

        example_ids = sorted(
            set(baseline_by_example)
            | set(candidate_by_example),
            key=str,
        )

        comparisons = []
        paired_results = []

        for example_id in example_ids:
            baseline = baseline_by_example.get(example_id)
            candidate = candidate_by_example.get(example_id)

            comparisons.append(
                ExampleComparison(
                    dataset_example_id=example_id,
                    baseline_status=(
                        baseline.status if baseline else None
                    ),
                    candidate_status=(
                        candidate.status if candidate else None
                    ),
                    baseline_output=(
                        baseline.generated_output if baseline else None
                    ),
                    candidate_output=(
                        candidate.generated_output if candidate else None
                    ),
                    baseline_latency_ms=(
                        baseline.latency_ms if baseline else None
                    ),
                    candidate_latency_ms=(
                        candidate.latency_ms if candidate else None
                    ),
                    baseline_cost=(
                        float(baseline.estimated_cost)
                        if (
                            baseline
                            and baseline.estimated_cost is not None
                        )
                        else None
                    ),
                    candidate_cost=(
                        float(candidate.estimated_cost)
                        if (
                            candidate
                            and candidate.estimated_cost is not None
                        )
                        else None
                    ),
                )
            )

            if (
                baseline is None
                or candidate is None
                or baseline.status != "completed"
                or candidate.status != "completed"
            ):
                continue

            baseline_eval = baseline_eval_by_result.get(
                baseline.id, {}
            )

            candidate_eval = candidate_eval_by_result.get(
                candidate.id, {}
            )

            common_evaluators = (
                set(baseline_eval)
                & set(candidate_eval)
            )

            for evaluator_name in common_evaluators:
                before = baseline_eval[evaluator_name]
                after = candidate_eval[evaluator_name]

                paired_results.append(
                    {
                        "dataset_example_id": example_id,
                        "evaluator_name": evaluator_name,
                        "baseline_score": (
                            float(before.score)
                            if before.score is not None
                            else None
                        ),
                        "candidate_score": (
                            float(after.score)
                            if after.score is not None
                            else None
                        ),
                        "baseline_passed": before.passed,
                        "candidate_passed": after.passed,
                    }
                )

        return comparisons, paired_results