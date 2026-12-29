import { afterEach, describe, expect, it, vi } from "vitest";

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { EvaluatorInfo } from "@/lib/types";

import EvaluatorPicker from "./EvaluatorPicker";

afterEach(cleanup);

const EVALUATORS: EvaluatorInfo[] = [
  {
    name: "token_f1",
    category: "reference",
    description: "Word overlap.",
    needs_output: true,
    needs_judge: false,
    available: true,
    requirements: ["reference_answer"],
    options: [],
  },
  {
    name: "context_precision",
    category: "retrieval",
    description: "Judge marks passages.",
    needs_output: false,
    needs_judge: true,
    available: false,
    requirements: ["passages"],
    options: [],
  },
  {
    name: "retrieval_recall",
    category: "retrieval",
    description: "Share of relevant passages found.",
    needs_output: false,
    needs_judge: false,
    available: true,
    requirements: ["reference_doc_ids"],
    options: [
      { name: "k", type: "integer", default: 5, minimum: 1, maximum: 1000 },
      {
        name: "context_field",
        type: "string",
        default: "context",
        minimum: null,
        maximum: null,
      },
    ],
  },
];

function renderPicker(
  props: Partial<Parameters<typeof EvaluatorPicker>[0]> = {}
) {
  const onSelectedChange = vi.fn();
  const onOptionChange = vi.fn();

  render(
    <EvaluatorPicker
      evaluators={EVALUATORS}
      judgeConfigured={false}
      mode="retrieval"
      selected={["retrieval_recall"]}
      onSelectedChange={onSelectedChange}
      optionTexts={{}}
      onOptionChange={onOptionChange}
      optionErrors={{}}
      evaluatorErrors={{}}
      {...props}
    />
  );

  return { onSelectedChange, onOptionChange };
}

describe("EvaluatorPicker", () => {
  it("offers only passage evaluators in retrieval mode", () => {
    renderPicker();

    expect(screen.queryByText("token_f1")).toBeNull();
    expect(screen.getByText("retrieval_recall")).toBeTruthy();
    expect(screen.getByText(/passages \(from the endpoint\)/)).toBeTruthy();
  });

  it("disables judge evaluators without a judge model", () => {
    renderPicker();

    const checkbox = screen.getByRole("checkbox", {
      name: /context_precision/,
    }) as HTMLInputElement;

    expect(checkbox.disabled).toBe(true);
    expect(screen.getByText("Needs JUDGE_MODEL")).toBeTruthy();
  });

  it("shows options of selected evaluators, without context_field for endpoints", async () => {
    const { onOptionChange } = renderPicker();

    const input = screen.getByLabelText("K");
    expect(screen.queryByLabelText("Context Field")).toBeNull();

    // The value stays "5" until the page stores the new text.
    await userEvent.type(input, "3");

    expect(onOptionChange).toHaveBeenLastCalledWith(
      "retrieval_recall",
      "k",
      "53"
    );
  });

  it("toggles selection", async () => {
    const { onSelectedChange } = renderPicker({ mode: "rag" });

    await userEvent.click(screen.getByRole("checkbox", { name: /token_f1/ }));

    expect(onSelectedChange).toHaveBeenCalledWith([
      "retrieval_recall",
      "token_f1",
    ]);
  });

  it("shows why the dataset does not suit an evaluator", () => {
    renderPicker({
      evaluatorErrors: {
        retrieval_recall: "cannot evaluate 2 example(s): no ids",
      },
    });

    expect(screen.getByText("cannot evaluate 2 example(s): no ids")).toBeTruthy();
  });
});
