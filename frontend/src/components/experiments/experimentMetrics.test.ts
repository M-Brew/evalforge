import { describe, expect, it } from "vitest";

import { EvaluationResult, ExperimentResultDetail } from "@/lib/types";

import {
  evaluatorNames,
  formatCost,
  formatDuration,
  formatLatency,
  formatScore,
  percentile,
  resultOutcome,
  summarizeResults,
} from "./experimentMetrics";

function evaluation(
  name: string,
  passed: boolean | null,
  score: number | null = passed ? 1 : 0
): EvaluationResult {
  return {
    id: `${name}-${Math.random()}`,
    experiment_result_id: "r",
    evaluator_name: name,
    score,
    passed,
    explanation: null,
    details: null,
    created_at: "2026-12-21T10:00:00Z",
  };
}

function notApplicable(name: string): EvaluationResult {
  return {
    ...evaluation(name, null, null),
    details: { not_applicable: true },
  };
}

function result(
  overrides: Partial<ExperimentResultDetail> = {}
): ExperimentResultDetail {
  return {
    id: `r-${Math.random()}`,
    experiment_id: "e",
    dataset_example_id: "x",
    status: "completed",
    generated_output: "Accra",
    latency_ms: 1000,
    input_tokens: 60,
    output_tokens: 4,
    estimated_cost: 0.001,
    error: null,
    created_at: "2026-12-21T10:00:00Z",
    example: {
      id: "x",
      external_id: "geo-001",
      input: { question: "Capital of Ghana?" },
      reference_answer: "Accra",
      reference_context: null,
      metadata: {},
    },
    evaluations: [],
    ...overrides,
  };
}

describe("percentile", () => {
  it("uses nearest rank, like the API", () => {
    const values = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000];

    expect(percentile(values, 95)).toBe(1000);
    expect(percentile(values, 50)).toBe(500);
    expect(percentile([], 95)).toBeNull();
  });
});

describe("summarizeResults", () => {
  it("summarises outcomes, latency, tokens, cost and evaluators", () => {
    const results = [
      result({
        latency_ms: 800,
        evaluations: [
          evaluation("exact_match", true),
          evaluation("semantic_similarity", true, 1),
        ],
      }),
      result({
        latency_ms: 1200,
        evaluations: [
          evaluation("exact_match", false),
          evaluation("semantic_similarity", true, 0.9),
        ],
      }),
      result({
        status: "failed",
        generated_output: null,
        error: "Rate limited",
        latency_ms: null,
        input_tokens: null,
        output_tokens: null,
        estimated_cost: null,
      }),
    ];

    const summary = summarizeResults(results, [
      "exact_match",
      "semantic_similarity",
    ]);

    expect(summary).toMatchObject({
      total: 3,
      completed: 2,
      errored: 1,
      allPassed: 1,
      averageLatencyMs: 1000,
      p95LatencyMs: 1200,
      inputTokens: 120,
      outputTokens: 8,
    });
    expect(summary.totalCost).toBeCloseTo(0.002);

    const [exact, similarity] = summary.evaluators;
    expect(exact).toMatchObject({
      name: "exact_match",
      evaluated: 2,
      passed: 1,
      failed: 1,
      passRate: 0.5,
      averageScore: 0.5,
    });
    expect(similarity.passRate).toBe(1);
    expect(similarity.averageScore).toBeCloseTo(0.95);
  });

  it("reports no cost when no result has one", () => {
    const summary = summarizeResults(
      [result({ estimated_cost: null })],
      []
    );

    expect(summary.totalCost).toBeNull();
  });

  it("excludes unclassified outcomes from the pass rate", () => {
    const summary = summarizeResults(
      [
        result({ evaluations: [evaluation("judge", null, null)] }),
        result({ evaluations: [evaluation("judge", true)] }),
      ],
      ["judge"]
    );

    expect(summary.evaluators[0]).toMatchObject({
      evaluated: 2,
      unclassified: 1,
      passRate: 1,
    });
  });

  it("counts not-applicable outcomes apart from unclassified ones", () => {
    const summary = summarizeResults(
      [
        result({ evaluations: [notApplicable("retrieval_recall")] }),
        result({ evaluations: [evaluation("retrieval_recall", false)] }),
      ],
      ["retrieval_recall"]
    );

    expect(summary.evaluators[0]).toMatchObject({
      evaluated: 2,
      unclassified: 0,
      notApplicable: 1,
      passRate: 0,
      averageScore: 0,
    });
  });
});

describe("evaluatorNames", () => {
  it("keeps configuration order and appends unconfigured ones", () => {
    const names = evaluatorNames(
      ["semantic_similarity", "exact_match"],
      [result({ evaluations: [evaluation("token_f1", true)] })]
    );

    expect(names).toEqual([
      "semantic_similarity",
      "exact_match",
      "token_f1",
    ]);
  });
});

describe("resultOutcome", () => {
  it("classifies errors, failures, passes and pending results", () => {
    expect(resultOutcome(result({ status: "failed" }))).toBe("error");
    expect(
      resultOutcome(
        result({
          evaluations: [
            evaluation("a", true),
            evaluation("b", false),
          ],
        })
      )
    ).toBe("failed");
    expect(
      resultOutcome(result({ evaluations: [evaluation("a", true)] }))
    ).toBe("passed");
    expect(resultOutcome(result())).toBe("pending");
  });

  it("ignores not-applicable outcomes when deciding a pass", () => {
    expect(
      resultOutcome(
        result({
          evaluations: [evaluation("a", true), notApplicable("b")],
        })
      )
    ).toBe("passed");
    expect(
      resultOutcome(result({ evaluations: [notApplicable("b")] }))
    ).toBe("pending");
  });
});

describe("formatters", () => {
  it("clamps floating-point scores above 1", () => {
    expect(formatScore(1.0000001192092896)).toBe("1.00");
    expect(formatScore(0.8923)).toBe("0.89");
    expect(formatScore(null)).toBe("—");
  });

  it("keeps small costs readable", () => {
    expect(formatCost(0.00033999999999999997)).toBe("$0.000340");
    expect(formatCost(1.234)).toBe("$1.23");
    expect(formatCost(0.014152)).toBe("$0.0142");
    expect(formatCost(null)).toBe("—");
  });

  it("formats latency and duration", () => {
    expect(formatLatency(873)).toBe("873 ms");
    expect(formatLatency(1260)).toBe("1.26 s");
    expect(
      formatDuration(
        "2026-12-21T10:53:22.277Z",
        "2026-12-21T10:53:54.157Z"
      )
    ).toBe("31.9 s");
    expect(formatDuration(null, "2026-12-21T10:53:54Z")).toBeNull();
  });
});
