import { describe, expect, it } from "vitest";

import {
  DEFAULT_ENDPOINT,
  buildEvaluatorConfigs,
  buildTarget,
  defaultSelection,
  evaluatorsForMode,
  parameterValue,
  parseOption,
  placeCreationError,
  visibleOptions,
} from "./experimentForm";
import { EvaluatorInfo, EvaluatorOption } from "./types";

const threshold: EvaluatorOption = {
  name: "threshold",
  type: "number",
  default: 0.8,
  minimum: 0,
  maximum: 1,
};

const k: EvaluatorOption = {
  name: "k",
  type: "integer",
  default: 5,
  minimum: 1,
  maximum: 1000,
};

const contextField: EvaluatorOption = {
  name: "context_field",
  type: "string",
  default: "context",
  minimum: null,
  maximum: null,
};

function evaluator(
  name: string,
  overrides: Partial<EvaluatorInfo> = {}
): EvaluatorInfo {
  return {
    name,
    category: "reference",
    description: name,
    needs_output: true,
    needs_judge: false,
    available: true,
    requirements: [],
    options: [threshold],
    ...overrides,
  };
}

const retrieval = (name: string) =>
  evaluator(name, {
    category: "retrieval",
    needs_output: false,
    options: [k, threshold, contextField],
  });

const CATALOGUE = [
  evaluator("exact_match", { options: [] }),
  evaluator("token_f1"),
  evaluator("semantic_similarity"),
  evaluator("faithfulness", {
    category: "generation",
    needs_judge: true,
    available: false,
  }),
  retrieval("retrieval_hit_rate"),
  retrieval("retrieval_recall"),
  retrieval("retrieval_mrr"),
  retrieval("retrieval_ndcg"),
];

describe("evaluatorsForMode", () => {
  it("offers only passage evaluators in retrieval mode", () => {
    expect(
      evaluatorsForMode(CATALOGUE, "retrieval").map((item) => item.name)
    ).toEqual([
      "retrieval_hit_rate",
      "retrieval_recall",
      "retrieval_mrr",
      "retrieval_ndcg",
    ]);
  });

  it("offers everything otherwise", () => {
    expect(evaluatorsForMode(CATALOGUE, "rag")).toHaveLength(CATALOGUE.length);
    expect(evaluatorsForMode(CATALOGUE, "generation")).toHaveLength(
      CATALOGUE.length
    );
  });
});

describe("defaultSelection", () => {
  it("keeps the existing generation defaults", () => {
    expect(defaultSelection(CATALOGUE, "generation")).toEqual([
      "exact_match",
      "token_f1",
      "semantic_similarity",
    ]);
  });

  it("leaves out unavailable judge evaluators", () => {
    expect(defaultSelection(CATALOGUE, "rag")).toEqual([
      "retrieval_recall",
      "retrieval_mrr",
      "token_f1",
      "semantic_similarity",
    ]);
  });

  it("includes faithfulness when a judge is configured", () => {
    const withJudge = CATALOGUE.map((item) => ({ ...item, available: true }));

    expect(defaultSelection(withJudge, "rag")).toContain("faithfulness");
  });
});

describe("visibleOptions", () => {
  it("hides context_field for endpoints, which supply the passages", () => {
    const item = retrieval("retrieval_recall");

    expect(visibleOptions(item, "rag").map((o) => o.name)).toEqual([
      "k",
      "threshold",
    ]);
    expect(visibleOptions(item, "generation")).toHaveLength(3);
  });
});

describe("parseOption", () => {
  it("checks numbers against the bounds", () => {
    expect(parseOption(threshold, "0.5")).toEqual({ ok: true, value: 0.5 });
    expect(parseOption(threshold, "1.5")).toEqual({
      ok: false,
      error: "Must be at most 1.",
    });
    expect(parseOption(threshold, "")).toMatchObject({ ok: false });
  });

  it("requires whole numbers for integers", () => {
    expect(parseOption(k, "2.5")).toEqual({
      ok: false,
      error: "Enter a whole number.",
    });
    expect(parseOption(k, "0")).toMatchObject({ ok: false });
  });

  it("splits lists by line", () => {
    const phrases: EvaluatorOption = {
      name: "phrases",
      type: "string_list",
      default: [],
      minimum: null,
      maximum: null,
    };

    expect(parseOption(phrases, "i don't know\n\n  no idea ")).toEqual({
      ok: true,
      value: ["i don't know", "no idea"],
    });
    expect(parseOption(phrases, "  ")).toMatchObject({ ok: false });
  });

  it("reads booleans", () => {
    const flag: EvaluatorOption = {
      name: "case_sensitive",
      type: "boolean",
      default: false,
      minimum: null,
      maximum: null,
    };

    expect(parseOption(flag, "true")).toEqual({ ok: true, value: true });
    expect(parseOption(flag, "false")).toEqual({ ok: true, value: false });
  });
});

describe("buildEvaluatorConfigs", () => {
  it("sends only options changed from the default", () => {
    const result = buildEvaluatorConfigs(
      CATALOGUE,
      ["token_f1", "retrieval_recall"],
      {
        token_f1: { threshold: "0.8" },
        retrieval_recall: { k: "3", threshold: "0.8" },
      },
      "rag"
    );

    expect(result.errors).toEqual({});
    expect(result.evaluators).toEqual([
      { name: "token_f1", config: {} },
      { name: "retrieval_recall", config: { k: 3 } },
    ]);
  });

  it("reports options that do not parse", () => {
    const result = buildEvaluatorConfigs(
      CATALOGUE,
      ["retrieval_recall"],
      { retrieval_recall: { k: "abc" } },
      "retrieval"
    );

    expect(result.errors).toEqual({
      "retrieval_recall.k": "Enter a number.",
    });
  });

  it("ignores options hidden in the mode", () => {
    const result = buildEvaluatorConfigs(
      CATALOGUE,
      ["retrieval_recall"],
      { retrieval_recall: { context_field: "docs" } },
      "retrieval"
    );

    expect(result.evaluators).toEqual([
      { name: "retrieval_recall", config: {} },
    ]);
  });
});

describe("parameterValue", () => {
  it("reads JSON and falls back to text", () => {
    expect(parameterValue("5")).toBe(5);
    expect(parameterValue("true")).toBe(true);
    expect(parameterValue('["a"]')).toEqual(["a"]);
    expect(parameterValue("hybrid")).toBe("hybrid");
  });
});

describe("buildTarget", () => {
  const form = {
    ...DEFAULT_ENDPOINT,
    url: " http://localhost:8100/query ",
    parameters: [
      { key: "top_k", value: "3" },
      { key: "", value: "" },
    ],
  };

  it("builds the target with only changed response paths", () => {
    expect(
      buildTarget({ ...form, contextsPath: "data.docs" }, "rag")
    ).toEqual({
      ok: true,
      target: {
        url: "http://localhost:8100/query",
        mode: "rag",
        parameters: { top_k: 3 },
        timeout_seconds: 30,
        response: { contexts_path: "data.docs" },
      },
    });
  });

  it("leaves out the answer path in retrieval mode", () => {
    const result = buildTarget({ ...form, answerPath: "output" }, "retrieval");

    expect(result.ok && result.target.response).toEqual({});
  });

  it("rejects missing URLs, unnamed or repeated parameters and bad timeouts", () => {
    expect(buildTarget({ ...form, url: " " }, "rag")).toMatchObject({
      ok: false,
    });
    expect(
      buildTarget({ ...form, parameters: [{ key: "", value: "1" }] }, "rag")
    ).toEqual({ ok: false, error: "Every parameter needs a name." });
    expect(
      buildTarget(
        {
          ...form,
          parameters: [
            { key: "top_k", value: "1" },
            { key: "top_k", value: "2" },
          ],
        },
        "rag"
      )
    ).toMatchObject({ ok: false });
    expect(buildTarget({ ...form, timeoutSeconds: "301" }, "rag")).toMatchObject(
      { ok: false }
    );
  });
});

describe("placeCreationError", () => {
  const names = ["retrieval_recall", "retrieval_mrr", "abstention"];

  it("places requirement failures on their evaluators", () => {
    const placed = placeCreationError(
      "The dataset version does not have what the evaluators need. " +
        "retrieval_recall cannot evaluate 2 example(s): example 'a': no ids | example 'b': no ids ; " +
        "abstention cannot evaluate 1 example(s): example 'c': no label",
      names
    );

    expect(placed.evaluators).toEqual({
      retrieval_recall:
        "cannot evaluate 2 example(s): example 'a': no ids | example 'b': no ids",
      abstention: "cannot evaluate 1 example(s): example 'c': no label",
    });
    expect(placed.general).toMatch(/see the evaluators below/);
  });

  it("does not confuse evaluators whose names share a prefix", () => {
    const placed = placeCreationError(
      "The dataset version does not have what the evaluators need. " +
        "retrieval_mrr cannot evaluate 1 example(s): example 'a': x",
      ["retrieval_m", ...names]
    );

    expect(Object.keys(placed.evaluators)).toEqual(["retrieval_mrr"]);
  });

  it("places template errors on the prompt", () => {
    const placed = placeCreationError(
      "The prompt template cannot be rendered for 1 example(s)",
      names
    );

    expect(placed.prompt).toMatch(/prompt template/);
    expect(placed.general).toBeNull();
  });

  it("keeps other errors general", () => {
    expect(placeCreationError("Dataset version not found", names)).toEqual({
      evaluators: {},
      prompt: null,
      general: "Dataset version not found",
    });
  });
});
