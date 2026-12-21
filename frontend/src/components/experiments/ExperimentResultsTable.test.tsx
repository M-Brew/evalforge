import { afterEach, describe, expect, it } from "vitest";

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { EvaluationResult, ExperimentResultDetail } from "@/lib/types";

import ExperimentResultsTable from "./ExperimentResultsTable";

afterEach(cleanup);

function evaluation(
  name: string,
  passed: boolean,
  score: number,
  explanation: string
): EvaluationResult {
  return {
    id: `${name}-${score}-${explanation}`,
    experiment_result_id: "r",
    evaluator_name: name,
    score,
    passed,
    explanation,
    details: { expected: "Atlantic" },
    created_at: "2026-12-21T10:00:00Z",
  };
}

function result(
  id: string,
  externalId: string,
  output: string | null,
  evaluations: EvaluationResult[],
  error: string | null = null
): ExperimentResultDetail {
  return {
    id,
    experiment_id: "e",
    dataset_example_id: `x-${id}`,
    status: error ? "failed" : "completed",
    generated_output: output,
    latency_ms: 873,
    input_tokens: 64,
    output_tokens: 3,
    estimated_cost: 0.000316,
    error,
    created_at: "2026-12-21T10:00:00Z",
    example: {
      id: `x-${id}`,
      external_id: externalId,
      input: { question: `Question ${externalId}?` },
      reference_answer: "Atlantic",
      reference_context: null,
      metadata: {},
    },
    evaluations,
  };
}

const RESULTS = [
  result("1", "geo-001", "Atlantic", [
    evaluation("exact_match", true, 1, "Matched."),
  ]),
  result("2", "geo-003", "Atlantic Ocean", [
    evaluation("exact_match", false, 0, "Did not match the reference."),
  ]),
  result("3", "geo-004", null, [], "Rate limit exceeded"),
];

function renderTable() {
  return render(
    <ExperimentResultsTable results={RESULTS} evaluators={["exact_match"]} />
  );
}

describe("ExperimentResultsTable", () => {
  it("shows question, reference, output, error and evaluator verdicts", () => {
    renderTable();

    expect(screen.getByText("Question geo-003?")).toBeTruthy();
    expect(screen.getByText("Atlantic Ocean")).toBeTruthy();
    expect(screen.getByText("Rate limit exceeded")).toBeTruthy();
    expect(screen.getByText("Pass · 1.00")).toBeTruthy();
    expect(screen.getByText("Fail · 0.00")).toBeTruthy();
    expect(screen.getAllByText("873 ms")).toHaveLength(RESULTS.length);
  });

  it("filters by outcome with counts", async () => {
    renderTable();

    await userEvent.click(
      screen.getByRole("button", { name: "Failed evaluation (1)" })
    );

    expect(screen.queryByText("geo-001")).toBeNull();
    expect(screen.getByText("geo-003")).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "Errors (1)" }));

    expect(screen.getByText("geo-004")).toBeTruthy();
    expect(screen.queryByText("geo-003")).toBeNull();
  });

  it("opens a result with evaluator explanations and steps within the filter", async () => {
    renderTable();

    await userEvent.click(screen.getByText("Atlantic Ocean"));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Example geo-003")).toBeTruthy();
    expect(
      within(dialog).getByText("Did not match the reference.")
    ).toBeTruthy();
    expect(within(dialog).getByText("2 of 3", { exact: false })).toBeTruthy();

    await userEvent.click(within(dialog).getByRole("button", { name: "Next" }));

    expect(within(dialog).getByText("Example geo-004")).toBeTruthy();
    expect(within(dialog).getByText("Rate limit exceeded")).toBeTruthy();
    expect(
      (within(dialog).getByRole("button", { name: "Next" }) as HTMLButtonElement)
        .disabled
    ).toBe(true);
  });
});
