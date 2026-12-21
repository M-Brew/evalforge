import { describe, expect, it } from "vitest";

import { ComparisonSummary, RegressionItem } from "@/lib/types";

import {
  direction,
  evaluatorRows,
  formatSigned,
  groupByExample,
  percentChange,
  summaryRows,
} from "./comparisonFormatting";

function item(
  exampleId: string,
  evaluator: string,
  delta: number
): RegressionItem {
  return {
    dataset_example_id: exampleId,
    evaluator_name: evaluator,
    baseline_score: 1,
    candidate_score: 1 + delta,
    score_delta: delta,
    baseline_passed: true,
    candidate_passed: false,
    reason: "Evaluator changed from pass to fail.",
  };
}

const SUMMARY: ComparisonSummary = {
  baseline_success_rate: 100,
  candidate_success_rate: 90,
  success_rate_delta: -10,
  baseline_failed_examples: 0,
  candidate_failed_examples: 1,
  baseline_avg_latency_ms: 796.8,
  candidate_avg_latency_ms: 1229.6,
  latency_change_percentage: 54.32,
  baseline_p95_latency_ms: 1260,
  candidate_p95_latency_ms: 1728,
  baseline_input_tokens: 648,
  candidate_input_tokens: 528,
  baseline_output_tokens: 105,
  candidate_output_tokens: 602,
  baseline_estimated_cost: 0.004692,
  candidate_estimated_cost: 0.014152,
  cost_change_percentage: 201.62,
};

describe("groupByExample", () => {
  it("groups by example, most evaluators and largest change first", () => {
    const groups = groupByExample([
      item("a", "semantic_similarity", -0.2),
      item("b", "semantic_similarity", -0.9),
      item("c", "exact_match", -1),
      item("c", "semantic_similarity", -0.5),
    ]);

    expect(groups.map((g) => g.exampleId)).toEqual(["c", "b", "a"]);
    expect(groups[0].items.map((i) => i.evaluator_name)).toEqual([
      "exact_match",
      "semantic_similarity",
    ]);
    expect(groups[0].worstDelta).toBe(1);
  });
});

describe("direction", () => {
  it("knows which way is better", () => {
    expect(direction(5, true)).toBe("better");
    expect(direction(5, false)).toBe("worse");
    expect(direction(-5, false)).toBe("better");
    expect(direction(0, true)).toBe("same");
    expect(direction(null, true)).toBe("unknown");
  });
});

describe("formatSigned / percentChange", () => {
  it("formats signed changes", () => {
    expect(formatSigned(54.32, (n) => `${n}%`)).toBe("+54.32%");
    expect(formatSigned(-0.9, (n) => n.toFixed(2))).toBe("−0.90");
    expect(formatSigned(0, String)).toBe("no change");
    expect(formatSigned(null, String)).toBe("—");
  });

  it("returns null when the baseline is zero", () => {
    expect(percentChange(0, 5)).toBeNull();
    expect(percentChange(100, 150)).toBe(50);
  });
});

describe("summaryRows", () => {
  it("formats both runs and marks flagged operational metrics", () => {
    const rows = summaryRows(SUMMARY, [
      {
        metric: "estimated_cost",
        baseline_value: 0.004692,
        candidate_value: 0.014152,
        change_percentage: 201.62,
        threshold_percentage: 20,
        reason: "Cost increased.",
      },
    ]);
    const byKey = Object.fromEntries(rows.map((row) => [row.key, row]));

    expect(byKey.success).toMatchObject({
      baseline: "100%",
      candidate: "90%",
      change: "−10 pts",
      direction: "worse",
    });
    expect(byKey.failed).toMatchObject({ change: "+1", direction: "worse" });
    expect(byKey.latency).toMatchObject({
      baseline: "797 ms",
      candidate: "1.23 s",
      change: "+54.3%",
      direction: "worse",
    });
    expect(byKey.latency.regression).toBeUndefined();
    expect(byKey.cost.regression?.threshold_percentage).toBe(20);
    expect(byKey.input_tokens.direction).toBe("better");
  });
});

describe("evaluatorRows", () => {
  it("adds unchanged evaluators from each experiment's results", () => {
    const rows = evaluatorRows(
      ["exact_match", "semantic_similarity", "token_f1"],
      [item("geo-003", "semantic_similarity", -0.47)],
      new Map([["exact_match", { score: 0, passed: false }]]),
      new Map([["exact_match", { score: 0, passed: false }]])
    );

    expect(rows.map((r) => [r.evaluator_name, r.changed])).toEqual([
      ["exact_match", false],
      ["semantic_similarity", true],
    ]);
    expect(rows[0]).toMatchObject({
      baseline_score: 0,
      candidate_score: 0,
      score_delta: 0,
      baseline_passed: false,
      candidate_passed: false,
      reason: "Unchanged: same verdict, score within the threshold.",
    });
  });

  it("notes evaluators that ran in only one experiment", () => {
    const [row] = evaluatorRows(
      ["token_f1"],
      [],
      new Map([["token_f1", { score: 0.5, passed: true }]]),
      new Map()
    );

    expect(row).toMatchObject({
      changed: false,
      candidate_score: null,
      score_delta: null,
      reason: "Unchanged: not evaluated in both experiments.",
    });
  });
});
