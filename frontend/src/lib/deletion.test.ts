import { describe, expect, it } from "vitest";

import { ApiError } from "./api";
import {
  describeDeleteFailure,
  experimentDeleteBlocker,
  projectDeleteBlocker,
} from "./deletion";

function conflict(code: string, details: unknown) {
  return new ApiError("server message", 409, {
    error: { code, message: "server message", details },
  }, code);
}

describe("describeDeleteFailure", () => {
  it("lists the experiments that use a dataset", () => {
    const failure = describeDeleteFailure(
      conflict("DATASET_IN_USE", {
        experiment_count: 7,
        experiments: [
          { id: "e1", name: "top 1", status: "completed" },
          { id: "e2", name: "top 3", status: "pending" },
        ],
      })
    );

    expect(failure.message).toBe(
      "This dataset is used by 7 experiments. Delete them first."
    );
    expect(failure.experiments.map((e) => e.id)).toEqual(["e1", "e2"]);
    expect(failure.moreExperiments).toBe(5);
  });

  it("says what a project still contains, without mentioning force", () => {
    const failure = describeDeleteFailure(
      conflict("PROJECT_NOT_EMPTY", { dataset_count: 1, experiment_count: 2 })
    );

    expect(failure.message).toBe(
      "This project still has 2 experiments and 1 dataset. Delete its experiments, then its datasets, first."
    );
    expect(failure.message).not.toMatch(/force/);
  });

  it("explains active experiments", () => {
    expect(
      describeDeleteFailure(
        conflict("PROJECT_HAS_ACTIVE_EXPERIMENTS", {
          active_experiment_count: 1,
        })
      ).message
    ).toBe(
      "This project has 1 queued or running experiment. Wait for them to finish."
    );

    expect(
      describeDeleteFailure(conflict("EXPERIMENT_ACTIVE", { status: "queued" }))
        .message
    ).toBe("This experiment is queued. Wait for it to finish before deleting it.");
  });

  it("keeps other errors' messages", () => {
    expect(
      describeDeleteFailure(new ApiError("Dataset not found.", 404)).message
    ).toBe("Dataset not found.");
    expect(describeDeleteFailure("boom").message).toBe("The delete failed.");
  });
});

describe("blockers", () => {
  it("blocks active experiments only", () => {
    expect(experimentDeleteBlocker("running")).toMatch(/running/);
    expect(experimentDeleteBlocker("queued")).toMatch(/queued/);
    expect(experimentDeleteBlocker("pending")).toBeNull();
    expect(experimentDeleteBlocker("failed")).toBeNull();
  });

  it("blocks projects that still contain anything", () => {
    expect(projectDeleteBlocker(0, 0)).toBeNull();
    expect(projectDeleteBlocker(2, 0)).toBe(
      "Delete the project's 2 datasets first."
    );
    expect(projectDeleteBlocker(1, 1)).toBe(
      "Delete the project's 1 experiment and 1 dataset first."
    );
  });
});
