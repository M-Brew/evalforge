from uuid import UUID

from pydantic import BaseModel, Field


class EvaluatorComparison(BaseModel):
    evaluator_name: str

    baseline_average: float | None
    candidate_average: float | None

    score_delta: float | None

    baseline_pass_rate: float | None
    candidate_pass_rate: float | None

    pass_rate_delta: float | None

    baseline_sample_count: int
    candidate_sample_count: int


class ExperimentSummaryComparison(BaseModel):
    baseline_success_rate: float
    candidate_success_rate: float
    success_rate_delta: float

    baseline_failed_examples: int
    candidate_failed_examples: int

    baseline_avg_latency_ms: float | None
    candidate_avg_latency_ms: float | None
    latency_change_percentage: float | None

    baseline_p95_latency_ms: float | None
    candidate_p95_latency_ms: float | None

    baseline_input_tokens: int
    candidate_input_tokens: int

    baseline_output_tokens: int
    candidate_output_tokens: int

    baseline_estimated_cost: float | None
    candidate_estimated_cost: float | None
    cost_change_percentage: float | None


class ExampleComparison(BaseModel):
    dataset_example_id: UUID

    baseline_status: str | None
    candidate_status: str | None

    baseline_output: str | None
    candidate_output: str | None

    baseline_latency_ms: int | None
    candidate_latency_ms: int | None

    baseline_cost: float | None
    candidate_cost: float | None


class RegressionItem(BaseModel):
    dataset_example_id: UUID
    evaluator_name: str

    baseline_score: float | None
    candidate_score: float | None

    score_delta: float | None

    baseline_passed: bool | None
    candidate_passed: bool | None

    reason: str

class OperationalRegressionItem(BaseModel):
    metric: str

    baseline_value: float
    candidate_value: float

    change_percentage: float

    threshold_percentage: float

    reason: str


class RegressionReport(BaseModel):
    total_regressions: int
    total_improvements: int
    total_unchanged: int

    regressions: list[RegressionItem]
    improvements: list[RegressionItem]

    operational_regressions: list[OperationalRegressionItem] = Field(
        default_factory=list
    )


class ExperimentComparisonRead(BaseModel):
    baseline_experiment_id: UUID
    candidate_experiment_id: UUID
    dataset_version_id: UUID

    summary: ExperimentSummaryComparison

    evaluators: list[EvaluatorComparison]

    examples: list[ExampleComparison]

    regression_report: RegressionReport

class ComparisonRequest(BaseModel):
    baseline_experiment_id: UUID
    candidate_experiment_id: UUID

    score_regression_threshold: float = Field(
        default=0.05,
        ge=0,
        le=1,
    )

    latency_regression_threshold_percentage: float = Field(
        default=20.0,
        ge=0,
    )

    cost_regression_threshold_percentage: float = Field(
        default=20.0,
        ge=0,
    )