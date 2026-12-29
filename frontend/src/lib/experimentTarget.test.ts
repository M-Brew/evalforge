import { describe, expect, it } from "vitest";

import { Experiment } from "@/lib/types";

import { endpointTarget, targetLabel } from "./experimentTarget";

function experiment(overrides: Partial<Experiment>): Experiment {
  return {
    id: "e",
    project_id: "p",
    dataset_version_id: "v",
    name: "run",
    status: "completed",
    model_provider: "openai",
    model_name: "gpt-4o-mini",
    model_parameters: {},
    prompt_template: "{{ question }}",
    evaluator_config: {},
    total_examples: 1,
    processed_examples: 1,
    successful_examples: 1,
    failed_examples: 0,
    started_at: null,
    completed_at: null,
    created_at: "2026-12-22T10:00:00Z",
    ...overrides,
  };
}

const endpoint = {
  target_type: "http" as const,
  target_config: {
    type: "http" as const,
    url: "https://rag.example.com:8443/query",
    mode: "retrieval" as const,
    parameters: { top_k: 3 },
    timeout_seconds: 30,
    response: {},
  },
  model_provider: null,
  model_name: null,
  prompt_template: null,
};

describe("targetLabel", () => {
  it("names the model for model experiments", () => {
    expect(targetLabel(experiment({}))).toBe("openai/gpt-4o-mini");
    expect(endpointTarget(experiment({}))).toBeNull();
  });

  it("names the endpoint host and mode for endpoint experiments", () => {
    const item = experiment(endpoint);

    expect(targetLabel(item)).toBe("Endpoint rag.example.com:8443 (retrieval)");
    expect(endpointTarget(item)?.parameters).toEqual({ top_k: 3 });
  });

  it("falls back to the URL when it cannot be parsed", () => {
    const item = experiment({
      ...endpoint,
      target_config: { ...endpoint.target_config, url: "not a url" },
    });

    expect(targetLabel(item)).toBe("Endpoint not a url (retrieval)");
  });
});
