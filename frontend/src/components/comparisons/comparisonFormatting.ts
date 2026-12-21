import {
  formatCost,
  formatLatency,
  formatNumber,
} from "@/components/experiments/experimentMetrics";
import {
  ComparisonSummary,
  OperationalRegressionItem,
  RegressionItem,
} from "@/lib/types";

export type ExampleChanges = {
  exampleId: string;
  items: RegressionItem[];
  /** The largest score change in the direction of the group. */
  worstDelta: number;
};

/**
 * Regressions (or improvements) grouped by example, so an example
 * that regressed on three evaluators is one entry, not three.
 * Examples that changed on the most evaluators come first, then
 * those with the largest score change.
 */
export function groupByExample(items: RegressionItem[]): ExampleChanges[] {
  const groups = new Map<string, RegressionItem[]>();

  for (const item of items) {
    const group = groups.get(item.dataset_example_id) ?? [];
    group.push(item);
    groups.set(item.dataset_example_id, group);
  }

  return [...groups.entries()]
    .map(([exampleId, group]) => ({
      exampleId,
      items: [...group].sort((a, b) =>
        a.evaluator_name.localeCompare(b.evaluator_name)
      ),
      worstDelta: Math.max(
        0,
        ...group.map((item) => Math.abs(item.score_delta ?? 0))
      ),
    }))
    .sort(
      (a, b) =>
        b.items.length - a.items.length || b.worstDelta - a.worstDelta
    );
}

export type Direction = "better" | "worse" | "same" | "unknown";

/**
 * Whether a change is good. `higherIsBetter` is true for scores and
 * success rates, false for latency, cost and failures.
 */
export function direction(
  delta: number | null,
  higherIsBetter: boolean
): Direction {
  if (delta === null || !Number.isFinite(delta)) return "unknown";
  if (Math.abs(delta) < 1e-9) return "same";

  return delta > 0 === higherIsBetter ? "better" : "worse";
}

export function formatSigned(
  value: number | null,
  format: (n: number) => string
): string {
  if (value === null || !Number.isFinite(value)) return "—";
  if (Math.abs(value) < 1e-9) return "no change";

  return `${value > 0 ? "+" : "−"}${format(Math.abs(value))}`;
}

/** Percentage change from a to b, or null when a is 0 or missing. */
export function percentChange(
  baseline: number | null,
  candidate: number | null
): number | null {
  if (baseline === null || candidate === null || baseline === 0) {
    return null;
  }

  return ((candidate - baseline) / baseline) * 100;
}

export type MetricRow = {
  key: string;
  label: string;
  baseline: string;
  candidate: string;
  /** "+54.3%", "+2 failed", ... */
  change: string;
  direction: Direction;
  /** Set when the API flagged this metric as an operational regression. */
  regression?: OperationalRegressionItem;
};

const OPERATIONAL_METRIC_KEYS: Record<string, string> = {
  average_latency: "latency",
  estimated_cost: "cost",
};

export function operationalMetricLabel(metric: string): string {
  return (
    {
      average_latency: "Average latency",
      estimated_cost: "Estimated cost",
    }[metric] ?? metric.replaceAll("_", " ")
  );
}

/** Format an operational regression value for its metric. */
export function formatOperationalValue(
  metric: string,
  value: number
): string {
  if (metric.includes("latency")) return formatLatency(value);
  if (metric.includes("cost")) return formatCost(value);

  return formatNumber(value);
}

const percent = (n: number) => `${Math.round(n * 10) / 10}%`;
const points = (n: number) => `${Math.round(n * 10) / 10} pts`;

/** Side-by-side run metrics, with operational regressions attached. */
export function summaryRows(
  summary: ComparisonSummary,
  operational: OperationalRegressionItem[]
): MetricRow[] {
  const flagged = new Map(
    operational.map((item) => [
      OPERATIONAL_METRIC_KEYS[item.metric] ?? item.metric,
      item,
    ])
  );

  const p95Change = percentChange(
    summary.baseline_p95_latency_ms,
    summary.candidate_p95_latency_ms
  );
  const inputChange = percentChange(
    summary.baseline_input_tokens,
    summary.candidate_input_tokens
  );
  const outputChange = percentChange(
    summary.baseline_output_tokens,
    summary.candidate_output_tokens
  );
  const failedDelta =
    summary.candidate_failed_examples - summary.baseline_failed_examples;

  return [
    {
      key: "success",
      label: "Success rate",
      baseline: percent(summary.baseline_success_rate),
      candidate: percent(summary.candidate_success_rate),
      change: formatSigned(summary.success_rate_delta, points),
      direction: direction(summary.success_rate_delta, true),
    },
    {
      key: "failed",
      label: "Failed examples",
      baseline: formatNumber(summary.baseline_failed_examples),
      candidate: formatNumber(summary.candidate_failed_examples),
      change: formatSigned(failedDelta, formatNumber),
      direction: direction(failedDelta, false),
    },
    {
      key: "latency",
      label: "Average latency",
      baseline: formatLatency(summary.baseline_avg_latency_ms),
      candidate: formatLatency(summary.candidate_avg_latency_ms),
      change: formatSigned(summary.latency_change_percentage, percent),
      direction: direction(summary.latency_change_percentage, false),
      regression: flagged.get("latency"),
    },
    {
      key: "p95",
      label: "p95 latency",
      baseline: formatLatency(summary.baseline_p95_latency_ms),
      candidate: formatLatency(summary.candidate_p95_latency_ms),
      change: formatSigned(p95Change, percent),
      direction: direction(p95Change, false),
    },
    {
      key: "cost",
      label: "Estimated cost",
      baseline: formatCost(summary.baseline_estimated_cost),
      candidate: formatCost(summary.candidate_estimated_cost),
      change: formatSigned(summary.cost_change_percentage, percent),
      direction: direction(summary.cost_change_percentage, false),
      regression: flagged.get("cost"),
    },
    {
      key: "input_tokens",
      label: "Input tokens",
      baseline: formatNumber(summary.baseline_input_tokens),
      candidate: formatNumber(summary.candidate_input_tokens),
      change: formatSigned(inputChange, percent),
      direction: direction(inputChange, false),
    },
    {
      key: "output_tokens",
      label: "Output tokens",
      baseline: formatNumber(summary.baseline_output_tokens),
      candidate: formatNumber(summary.candidate_output_tokens),
      change: formatSigned(outputChange, percent),
      direction: direction(outputChange, false),
    },
  ];
}

export type EvaluatorRow = RegressionItem & {
  /** False when the comparison counted this evaluator as unchanged. */
  changed: boolean;
};

type EvaluationScore = {
  score: number | null;
  passed: boolean | null;
};

/**
 * Every evaluator's result for one example. The comparison API only
 * lists evaluators that regressed or improved, so the rest are
 * filled in from each experiment's own evaluation results and
 * marked unchanged. Evaluators missing from both experiments are
 * left out.
 */
export function evaluatorRows(
  evaluatorNames: string[],
  changes: RegressionItem[],
  baseline: Map<string, EvaluationScore> | undefined,
  candidate: Map<string, EvaluationScore> | undefined
): EvaluatorRow[] {
  const changed = new Map(
    changes.map((item) => [item.evaluator_name, item])
  );
  const names = [
    ...evaluatorNames,
    ...[...changed.keys()].filter((name) => !evaluatorNames.includes(name)),
  ];

  return names.flatMap((name): EvaluatorRow[] => {
    const change = changed.get(name);
    if (change) return [{ ...change, changed: true }];

    const before = baseline?.get(name);
    const after = candidate?.get(name);
    if (!before && !after) return [];

    const delta =
      before?.score != null && after?.score != null
        ? after.score - before.score
        : null;

    return [
      {
        dataset_example_id: changes[0]?.dataset_example_id ?? "",
        evaluator_name: name,
        baseline_score: before?.score ?? null,
        candidate_score: after?.score ?? null,
        score_delta: delta,
        baseline_passed: before?.passed ?? null,
        candidate_passed: after?.passed ?? null,
        reason:
          before && after
            ? "Unchanged: same verdict, score within the threshold."
            : "Unchanged: not evaluated in both experiments.",
        changed: false,
      },
    ];
  });
}
