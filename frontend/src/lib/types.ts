export type Project = {
  id: string;
  name: string;
  description?: string | null;
  created_at: string;
};

export type Dataset = {
  id: string;
  project_id: string;
  name: string;
  description?: string | null;
  created_at: string;
};

export type DatasetVersion = {
  id: string;
  dataset_id: string;
  version: number;
  created_at: string;
  example_count?: number;
};

export type DatasetExample = {
  id: string;
  external_id?: string | null;
  input: Record<string, unknown>;
  reference_answer?: string | null;
  reference_context?: string | null;
  /** Relevant passage ids, or {id: grade}. */
  reference_doc_ids?: string[] | Record<string, number> | null;
  metadata?: Record<string, unknown> | null;
  created_at?: string;
};

/** A page of results from a paginated API endpoint. */
export type Paginated<T> = {
  items: T[];
  pagination: {
    /** 1-based page number. */
    page: number;
    page_size: number;
    total: number;
    total_pages: number;
  };
};

export type ExperimentStatus =
  | "pending"
  | "queued"
  | "running"
  | "completed"
  | "completed_with_errors"
  | "failed";

export type EvaluatorConfig = {
  name: string;
  config: Record<string, unknown>;
};

/** An endpoint target: the API's HttpTarget. */
export type HttpTargetConfig = {
  type: "http";
  url: string;
  /** rag: retrieves and answers. retrieval: returns passages only. */
  mode: "rag" | "retrieval";
  parameters: Record<string, unknown>;
  timeout_seconds: number;
  response: Record<string, unknown>;
};

/** One option an evaluator accepts (GET /evaluators). */
export type EvaluatorOption = {
  name: string;
  type: "number" | "integer" | "boolean" | "string" | "string_list";
  default: unknown;
  minimum: number | null;
  maximum: number | null;
};

/** The API's EvaluatorRead. */
export type EvaluatorInfo = {
  name: string;
  category: "reference" | "generation" | "retrieval";
  description: string;
  /** False for evaluators that only score the retrieved passages. */
  needs_output: boolean;
  needs_judge: boolean;
  /** False for judge evaluators when the server has no judge model. */
  available: boolean;
  /** Dataset fields each example needs, e.g. "reference_answer". */
  requirements: string[];
  options: EvaluatorOption[];
};

export type EvaluatorListing = {
  judge_configured: boolean;
  evaluators: EvaluatorInfo[];
};

/** A passage an endpoint returned, as stored on the result. */
export type Passage = {
  id: string | null;
  text: string;
  rank: number | null;
  score: number | null;
};

/** The API's TargetTestRead: one call to an endpoint target. */
export type TargetTestResult = {
  ok: boolean;
  example_id: string;
  external_id: string | null;
  latency_ms: number | null;
  answer: string | null;
  contexts: Passage[];
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost: number | null;
  error: string | null;
  response_excerpt: string | null;
};

/** Matches the API's ExperimentRead. */
export type Experiment = {
  id: string;
  project_id: string;
  dataset_version_id: string;
  name: string;
  status: ExperimentStatus;
  /** "model" (prompt + LiteLLM model) or "http" (an application endpoint). */
  target_type?: "model" | "http";
  /** Set for endpoint experiments, which have no model or prompt. */
  target_config?: HttpTargetConfig | null;
  model_provider: string | null;
  model_name: string | null;
  model_parameters: Record<string, unknown>;
  prompt_template: string | null;
  evaluator_config: { evaluators?: EvaluatorConfig[] };
  total_examples: number;
  processed_examples: number;
  successful_examples: number;
  failed_examples: number;
  celery_task_id?: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
};

/** Matches the API's ExperimentProgressRead. */
export type ExperimentProgress = {
  status: ExperimentStatus;
  total_examples: number;
  processed_examples: number;
  successful_examples: number;
  failed_examples: number;
  progress_percentage: number;
};

export type EvaluationResult = {
  id: string;
  experiment_result_id: string;
  evaluator_name: string;
  score: number | null;
  passed: boolean | null;
  explanation: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
};

export type ExperimentResult = {
  id: string;
  experiment_id: string;
  dataset_example_id: string;
  status: string;
  generated_output: string | null;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost: number | null;
  error: string | null;
  /**
   * "completed_with_errors" when an evaluator failed but the
   * model output is valid; null until evaluated.
   */
  evaluation_status?: string | null;
  /** More than 1 means a worker stopped mid-example and it was retried. */
  attempt_count?: number;
  /**
   * The passages an endpoint target returned; null for model
   * experiments, [] if it retrieved nothing.
   */
  retrieved_contexts?: Passage[] | null;
  created_at: string;
};

/** From /experiments/{id}/results/detailed. */
export type ExperimentResultDetail = ExperimentResult & {
  example: {
    id: string;
    external_id: string | null;
    input: Record<string, unknown>;
    reference_answer: string | null;
    reference_context: string | null;
    reference_doc_ids?: string[] | Record<string, number> | null;
    metadata: Record<string, unknown>;
  };
  evaluations: EvaluationResult[];
};

export type ComparisonRequest = {
  baseline_experiment_id: string;
  candidate_experiment_id: string;
  score_regression_threshold: number;
  latency_regression_threshold_percentage: number;
  cost_regression_threshold_percentage: number;
};
/** The API's ExperimentComparisonRead. Pass rates are percentages (0-100); scores are 0-1. */
export type ComparisonSummary = {
  baseline_success_rate: number;
  candidate_success_rate: number;
  success_rate_delta: number;
  baseline_failed_examples: number;
  candidate_failed_examples: number;
  baseline_avg_latency_ms: number | null;
  candidate_avg_latency_ms: number | null;
  latency_change_percentage: number | null;
  baseline_p95_latency_ms: number | null;
  candidate_p95_latency_ms: number | null;
  baseline_input_tokens: number;
  candidate_input_tokens: number;
  baseline_output_tokens: number;
  candidate_output_tokens: number;
  baseline_estimated_cost: number | null;
  candidate_estimated_cost: number | null;
  cost_change_percentage: number | null;
};

export type EvaluatorComparison = {
  evaluator_name: string;
  baseline_average: number | null;
  candidate_average: number | null;
  score_delta: number | null;
  baseline_pass_rate: number | null;
  candidate_pass_rate: number | null;
  pass_rate_delta: number | null;
  baseline_sample_count: number;
  candidate_sample_count: number;
};

export type ExampleComparison = {
  dataset_example_id: string;
  baseline_status: string | null;
  candidate_status: string | null;
  baseline_output: string | null;
  candidate_output: string | null;
  baseline_latency_ms: number | null;
  candidate_latency_ms: number | null;
  baseline_cost: number | null;
  candidate_cost: number | null;
};

export type RegressionItem = {
  dataset_example_id: string;
  evaluator_name: string;
  baseline_score: number | null;
  candidate_score: number | null;
  score_delta: number | null;
  baseline_passed: boolean | null;
  candidate_passed: boolean | null;
  reason: string;
};

export type OperationalRegressionItem = {
  metric: string;
  baseline_value: number;
  candidate_value: number;
  change_percentage: number;
  threshold_percentage: number;
  reason: string;
};

export type ExperimentComparison = {
  baseline_experiment_id: string;
  candidate_experiment_id: string;
  dataset_version_id: string;
  summary: ComparisonSummary;
  evaluators: EvaluatorComparison[];
  examples: ExampleComparison[];
  regression_report: {
    total_regressions: number;
    total_improvements: number;
    total_unchanged: number;
    regressions: RegressionItem[];
    improvements: RegressionItem[];
    operational_regressions: OperationalRegressionItem[];
  };
};

export type User = {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
};
