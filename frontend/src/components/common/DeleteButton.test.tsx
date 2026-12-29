import { afterEach, describe, expect, it, vi } from "vitest";

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ApiError, api } from "@/lib/api";

import DeleteButton from "./DeleteButton";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function renderButton(props: Partial<Parameters<typeof DeleteButton>[0]> = {}) {
  const onDeleted = vi.fn();

  render(
    <DeleteButton
      noun="dataset"
      name="Support"
      path="/datasets/d1"
      onDeleted={onDeleted}
      {...props}
    />
  );

  return { onDeleted };
}

describe("DeleteButton", () => {
  it("deletes after confirmation", async () => {
    const remove = vi.spyOn(api, "delete").mockResolvedValue(undefined);
    const { onDeleted } = renderButton();

    await userEvent.click(screen.getByRole("button", { name: "Delete dataset" }));
    expect(screen.getByText(/Delete dataset “Support”\?/)).toBeTruthy();
    expect(remove).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Delete" }));

    expect(remove).toHaveBeenCalledWith("/datasets/d1");
    expect(onDeleted).toHaveBeenCalled();
  });

  it("shows why the server refused, with links to the experiments", async () => {
    vi.spyOn(api, "delete").mockRejectedValue(
      new ApiError(
        "in use",
        409,
        {
          error: {
            code: "DATASET_IN_USE",
            message: "in use",
            details: {
              experiment_count: 1,
              experiments: [{ id: "e1", name: "top 3", status: "completed" }],
            },
          },
        },
        "DATASET_IN_USE"
      )
    );
    const { onDeleted } = renderButton();

    await userEvent.click(screen.getByRole("button", { name: "Delete dataset" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));

    expect(
      screen.getByText(/This dataset is used by 1 experiment\. Delete it first\./)
    ).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "top 3" }).getAttribute("href")
    ).toBe("/experiments/e1");
    expect(onDeleted).not.toHaveBeenCalled();
  });

  it("is disabled while blocked", () => {
    renderButton({ blockedReason: "The experiment is running." });

    expect(
      (screen.getByRole("button", { name: "Delete dataset" }) as HTMLButtonElement)
        .disabled
    ).toBe(true);
  });
});
