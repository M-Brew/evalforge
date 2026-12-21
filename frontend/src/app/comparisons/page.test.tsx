import { afterEach, describe, expect, it, vi } from "vitest";

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { api } from "@/lib/api";
import { Experiment, ExperimentComparison } from "@/lib/types";

import ComparisonsPage from "./page";

vi.mock("@/lib/api", () => ({
  api: { get: vi.fn(), post: vi.fn() },
}));


afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function experiment(
  id: string,
  name: string,
  overrides: Partial<Experiment> = {}
): Experiment {
  return {
    id,
    project_id: "p1",
    dataset_version_id: "v1",
    name,
    status: "completed",
    model_provider: "anthropic",
    model_name: "claude-opus-5-5",
    model_parameters: {},
    prompt_template: "{{ question }}",
    evaluator_config: { evaluators: [] },
    total_examples: 10,
    processed_examples: 10,
    successful_examples: 10,
    failed_examples: 0,
    started_at: null,
    completed_at: null,
    created_at: "2026-12-21T10:00:00Z",
    ...overrides,
  };
}

const EXPERIMENTS = [
  experiment("e1", "short-answer-exact-3"),
  experiment("e2", "short-answer-sentence"),
  experiment("e3", "other-dataset", { dataset_version_id: "v2" }),
  experiment("e4", "still-running", { status: "running" }),
];

const COMPARISON: ExperimentComparison = {
  baseline_experiment_id: "e1",
  candidate_experiment_id: "e2",
  dataset_version_id: "v1",
  summary: {
    baseline_success_rate: 100,
    candidate_success_rate: 100,
    success_rate_delta: 0,
    baseline_failed_examples: 0,
    candidate_failed_examples: 0,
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
  },
  evaluators: [
    {
      evaluator_name: "semantic_similarity",
      baseline_average: 0.9,
      candidate_average: 0.88,
      score_delta: -0.02,
      baseline_pass_rate: 100,
      candidate_pass_rate: 100,
      pass_rate_delta: 0,
      baseline_sample_count: 1,
      candidate_sample_count: 1,
    },
    {
      evaluator_name: "exact_match",
      baseline_average: 0.9,
      candidate_average: 0,
      score_delta: -0.9,
      baseline_pass_rate: 90,
      candidate_pass_rate: 0,
      pass_rate_delta: -90,
      baseline_sample_count: 10,
      candidate_sample_count: 10,
    },
  ],
  examples: [
    {
      dataset_example_id: "x1",
      baseline_status: "completed",
      candidate_status: "completed",
      baseline_output: "Au",
      candidate_output: "The chemical symbol for gold is Au.",
      baseline_latency_ms: 1260,
      candidate_latency_ms: 1389,
      baseline_cost: 0.00034,
      candidate_cost: 0.001332,
    },
  ],
  regression_report: {
    total_regressions: 1,
    total_improvements: 0,
    total_unchanged: 0,
    regressions: [
      {
        dataset_example_id: "x1",
        evaluator_name: "exact_match",
        baseline_score: 1,
        candidate_score: 0,
        score_delta: -1,
        baseline_passed: true,
        candidate_passed: false,
        reason: "Evaluator changed from pass to fail.",
      },
    ],
    improvements: [],
    operational_regressions: [
      {
        metric: "estimated_cost",
        baseline_value: 0.004692,
        candidate_value: 0.014152,
        change_percentage: 201.62,
        threshold_percentage: 20,
        reason: "Candidate estimated cost increased beyond the configured threshold.",
      },
    ],
  },
};

function detailedResults(exactMatch: number, similarity: number) {
  return [
    {
      id: "r1",
      example: {
        id: "x1",
        external_id: "sci-001",
        input: { question: "What is the chemical symbol for gold?" },
        reference_answer: "Au",
        reference_context: null,
        metadata: {},
      },
      evaluations: [
        { evaluator_name: "exact_match", score: exactMatch, passed: exactMatch === 1 },
        // Within the threshold: the comparison does not list it.
        { evaluator_name: "semantic_similarity", score: similarity, passed: true },
      ],
    },
  ];
}

function mockApi() {
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.startsWith("/projects")) {
      return [{ id: "p1", name: "General QA", created_at: "" }];
    }
    if (path === "/experiments?project_id=p1") return EXPERIMENTS;
    if (path === "/experiments/e1/results/detailed") return detailedResults(1, 0.9);
    if (path === "/experiments/e2/results/detailed") return detailedResults(0, 0.88);
    throw new Error(`Unexpected GET ${path}`);
  });
  vi.mocked(api.post).mockResolvedValue(COMPARISON);
}

async function choose(label: string, option: string) {
  await userEvent.click(screen.getByRole("combobox", { name: label }));
  await userEvent.click(
    await screen.findByRole("option", { name: new RegExp(`^${option}`) })
  );
}

describe("ComparisonsPage", () => {
  it("picks experiments by name and sends their IDs", async () => {
    mockApi();
    render(<ComparisonsPage />);

    // A single project is selected automatically.
    await waitFor(() =>
      expect(api.get).toHaveBeenCalledWith("/experiments?project_id=p1")
    );

    await choose("Baseline experiment", "short-answer-exact-3");

    // Candidates: same dataset version, not the baseline itself.
    await userEvent.click(
      screen.getByRole("combobox", { name: "Candidate experiment" })
    );
    const names = (await screen.findAllByRole("option")).map(
      (option) => option.textContent
    );
    expect(names.some((n) => n?.startsWith("short-answer-sentence"))).toBe(
      true
    );
    expect(names.some((n) => n?.startsWith("other-dataset"))).toBe(false);
    expect(names.some((n) => n?.startsWith("short-answer-exact-3"))).toBe(
      false
    );
    await userEvent.click(
      screen.getByRole("option", { name: /^short-answer-sentence/ })
    );

    await userEvent.click(
      screen.getByRole("button", { name: "Compare experiments" })
    );

    expect(api.post).toHaveBeenCalledWith(
      "/experiments/comparisons",
      expect.objectContaining({
        baseline_experiment_id: "e1",
        candidate_experiment_id: "e2",
      })
    );
    expect(
      await screen.findByText("The candidate regressed against the baseline")
    ).toBeInTheDocument();
    expect(screen.getByText("Candidate: short-answer-sentence")).toBeInTheDocument();

    // Operational regression card with before/after and threshold.
    expect(screen.getByText("$0.00469 → $0.0142")).toBeInTheDocument();
    expect(screen.getByText("threshold 20%")).toBeInTheDocument();

    // Quality regressions are labelled with the example's own ID.
    expect(await screen.findByText("sci-001")).toBeInTheDocument();
    expect(screen.getByText("exact_match 1.00 → 0.00")).toBeInTheDocument();

    // The unchanged evaluator is shown too, marked as unchanged.
    expect(
      await screen.findByText("semantic_similarity 0.90 → 0.88")
    ).toBeInTheDocument();

    await userEvent.click(screen.getByText("sci-001"));
    expect(
      await screen.findByText("The chemical symbol for gold is Au.")
    ).toBeInTheDocument();
    expect(
      screen.getByText("Unchanged: same verdict, score within the threshold.")
    ).toBeInTheDocument();
  });

  it("does not allow unfinished experiments to be chosen", async () => {
    mockApi();
    render(<ComparisonsPage />);

    await waitFor(() =>
      expect(api.get).toHaveBeenCalledWith("/experiments?project_id=p1")
    );
    await userEvent.click(
      screen.getByRole("combobox", { name: "Baseline experiment" })
    );

    expect(
      await screen.findByRole("option", { name: /^still-running/ })
    ).toHaveAttribute("aria-disabled", "true");
  });

  it("disables comparing until both experiments are chosen", async () => {
    mockApi();
    render(<ComparisonsPage />);

    expect(
      screen.getByRole("button", { name: "Compare experiments" })
    ).toBeDisabled();
    expect(
      screen.getByRole("combobox", { name: "Candidate experiment" })
    ).toBeDisabled();
  });
});
