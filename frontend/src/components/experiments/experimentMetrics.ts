import {
  EvaluationResult,
  ExperimentResultDetail,
} from "@/lib/types";

export type EvaluatorSummary = {
  name: string;
  /** Results this evaluator produced an outcome for. */
  evaluated: number;
  passed: number;
  failed: number;
  /** Outcomes with no pass/fail verdict, other than not applicable. */
  unclassified: number;
  /** Outcomes for examples the metric does not apply to. */
  notApplicable: number;
  /** passed / (passed + failed), or null when nothing was classified. */
  passRate: number | null;
  averageScore: number | null;
};

export type ExperimentSummary = {
  total: number;
  completed: number;
  errored: number;
  /** Completed results that every evaluator passed. */
  allPassed: number;
  averageLatencyMs: number | null;
  p95LatencyMs: number | null;
  inputTokens: number;
  outputTokens: number;
  /** null when no result reported a cost. */
  totalCost: number | null;
  evaluators: EvaluatorSummary[];
};

/**
 * Nearest-rank percentile, the same method as the API's
 * comparison analytics, so the numbers agree across pages.
 */
export function percentile(
  values: number[],
  p: number
): number | null {
  if (values.length === 0) return null;

  const ordered = [...values].sort((a, b) => a - b);
  const index = Math.max(
    0,
    Math.ceil((p / 100) * ordered.length) - 1
  );

  return ordered[index];
}

function average(values: number[]): number | null {
  if (values.length === 0) return null;

  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

/**
 * The evaluator does not apply to this example (for example,
 * retrieval recall for a question with no relevant passages). It
 * is neither a pass, a fail nor an error.
 */
export function isNotApplicable(evaluation: EvaluationResult): boolean {
  return evaluation.details?.not_applicable === true;
}

function isNumber(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

/**
 * Evaluator names in configuration order, followed by any that
 * appear in results but not in the configuration.
 */
export function evaluatorNames(
  configured: string[],
  results: ExperimentResultDetail[]
): string[] {
  const names = [...configured];

  for (const result of results) {
    for (const evaluation of result.evaluations) {
      if (!names.includes(evaluation.evaluator_name)) {
        names.push(evaluation.evaluator_name);
      }
    }
  }

  return names;
}

export function summarizeResults(
  results: ExperimentResultDetail[],
  evaluators: string[]
): ExperimentSummary {
  const completed = results.filter((r) => r.status === "completed");
  const latencies = completed.map((r) => r.latency_ms).filter(isNumber);
  const costs = results.map((r) => r.estimated_cost).filter(isNumber);

  return {
    total: results.length,
    completed: completed.length,
    errored: results.filter((r) => r.status === "failed").length,
    allPassed: completed.filter(
      (r) => resultOutcome(r) === "passed"
    ).length,
    averageLatencyMs: average(latencies),
    p95LatencyMs: percentile(latencies, 95),
    inputTokens: results
      .map((r) => r.input_tokens)
      .filter(isNumber)
      .reduce((sum, value) => sum + value, 0),
    outputTokens: results
      .map((r) => r.output_tokens)
      .filter(isNumber)
      .reduce((sum, value) => sum + value, 0),
    totalCost:
      costs.length === 0
        ? null
        : costs.reduce((sum, value) => sum + value, 0),
    evaluators: evaluators.map((name) =>
      summarizeEvaluator(
        name,
        results.flatMap((r) =>
          r.evaluations.filter((e) => e.evaluator_name === name)
        )
      )
    ),
  };
}

function summarizeEvaluator(
  name: string,
  evaluations: EvaluationResult[]
): EvaluatorSummary {
  const passed = evaluations.filter((e) => e.passed === true).length;
  const failed = evaluations.filter((e) => e.passed === false).length;
  const notApplicable = evaluations.filter(isNotApplicable).length;

  return {
    name,
    evaluated: evaluations.length,
    passed,
    failed,
    unclassified: evaluations.length - passed - failed - notApplicable,
    notApplicable,
    passRate:
      passed + failed === 0 ? null : passed / (passed + failed),
    averageScore: average(
      evaluations.map((e) => e.score).filter(isNumber)
    ),
  };
}

export type ResultOutcome =
  | "error"
  | "failed"
  | "passed"
  | "pending";

/**
 * error: the model call failed. failed: at least one evaluator
 * failed. passed: every evaluator that applies passed. pending:
 * no verdict yet (still running, or no evaluator classified it).
 */
export function resultOutcome(
  result: ExperimentResultDetail
): ResultOutcome {
  if (result.status === "failed" || result.error) return "error";
  if (result.evaluations.some((e) => e.passed === false)) {
    return "failed";
  }
  const applicable = result.evaluations.filter((e) => !isNotApplicable(e));
  if (
    applicable.length > 0 &&
    applicable.every((e) => e.passed === true)
  ) {
    return "passed";
  }

  return "pending";
}

/**
 * Scores are 0-1. Embedding similarity can come back as
 * 1.0000001 from floating-point error, so it is clamped.
 */
export function formatScore(score: number | null): string {
  if (!isNumber(score)) return "—";

  return Math.min(1, Math.max(0, score)).toFixed(2);
}

export function formatPercent(value: number | null): string {
  if (!isNumber(value)) return "—";

  return `${Math.round(value * 1000) / 10}%`;
}

export function formatCost(cost: number | null): string {
  if (!isNumber(cost)) return "—";
  if (cost === 0) return "$0";
  if (cost >= 1) return `$${cost.toFixed(2)}`;

  // Under $1, keep three significant digits ($0.0142, $0.000340)
  // so that small but different costs don't round to the same value.
  return `$${cost.toPrecision(3)}`;
}

export function formatLatency(ms: number | null): string {
  if (!isNumber(ms)) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;

  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatDuration(
  start: string | null,
  end: string | null
): string | null {
  if (!start || !end) return null;

  const seconds = Math.max(
    0,
    (new Date(end).getTime() - new Date(start).getTime()) / 1000
  );

  if (seconds < 60) return `${seconds.toFixed(1)} s`;

  const minutes = Math.floor(seconds / 60);
  return `${minutes} min ${Math.round(seconds % 60)} s`;
}

export function formatNumber(value: number): string {
  return value.toLocaleString("en-US");
}
