import { afterEach, describe, expect, it, vi } from "vitest";

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DatasetExample } from "@/lib/types";

import ExampleDetailDialog from "./ExampleDetailDialog";

const EXAMPLE: DatasetExample = {
  id: "35fce31f-3153-4bbc-ba61-818492803d4d",
  external_id: "q001",
  input: {
    context: "The 5GB data bundle costs GHS 50 and is valid for 30 days.",
    question: "What is the price of the 5GB bundle?",
  },
  reference_answer: "The 5GB bundle costs GHS 50.",
  reference_context: null,
  metadata: { category: "data-bundles", difficulty: "easy" },
  created_at: "2026-12-14T10:32:43.230675+00:00",
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function section(name: string) {
  return within(screen.getByRole("region", { name }));
}

describe("ExampleDetailDialog", () => {
  it("is closed when no example is selected", () => {
    render(<ExampleDetailDialog example={null} onClose={vi.fn()} />);

    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows every field of the example", () => {
    render(
      <ExampleDetailDialog
        example={EXAMPLE}
        position={3}
        total={40}
        onClose={vi.fn()}
      />
    );

    expect(
      screen.getByRole("dialog", { name: /Example q001/ })
    ).toBeInTheDocument();
    expect(screen.getByText(/3 of 40/)).toBeInTheDocument();

    const input = section("Input");
    expect(input.getByText("Question")).toBeInTheDocument();
    expect(input.getByText("{{ question }}")).toBeInTheDocument();
    expect(
      input.getByText("What is the price of the 5GB bundle?")
    ).toBeInTheDocument();
    expect(
      input.getByText(/costs GHS 50 and is valid for 30 days/)
    ).toBeInTheDocument();

    const reference = section("Reference");
    expect(
      reference.getByText("The 5GB bundle costs GHS 50.")
    ).toBeInTheDocument();
    // reference_context is null.
    expect(reference.getByText("Not provided")).toBeInTheDocument();

    const metadata = section("Metadata");
    expect(metadata.getByText("Category")).toBeInTheDocument();
    expect(metadata.getByText("data-bundles")).toBeInTheDocument();
  });

  it("lists the question before the context", () => {
    render(<ExampleDetailDialog example={EXAMPLE} onClose={vi.fn()} />);

    const labels = section("Input")
      .getAllByText(/^(Question|Context)$/)
      .map((element) => element.textContent);

    expect(labels).toEqual(["Question", "Context"]);
  });

  it("says how each part of the example is used", () => {
    render(<ExampleDetailDialog example={EXAMPLE} onClose={vi.fn()} />);

    expect(screen.getByText(/Sent to the model/)).toBeInTheDocument();
    expect(
      screen.getByText(/Evaluation only: never sent to the model/)
    ).toBeInTheDocument();
    expect(screen.getByText(/Not used in prompts/)).toBeInTheDocument();
  });

  it("shows structured input values as JSON", () => {
    render(
      <ExampleDetailDialog
        example={{ ...EXAMPLE, input: { filters: { region: "GH" } } }}
        onClose={vi.fn()}
      />
    );

    expect(
      section("Input").getByText(/"region": "GH"/)
    ).toBeInTheDocument();
  });

  it("navigates and closes", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const onNext = vi.fn();

    render(
      <ExampleDetailDialog
        example={EXAMPLE}
        onClose={onClose}
        onNext={onNext}
      />
    );

    // No onPrevious: this is the first example on the page.
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(onNext).toHaveBeenCalledOnce();

    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("copies the example as JSON", async () => {
    const user = userEvent.setup();
    const writeText = vi
      .spyOn(navigator.clipboard, "writeText")
      .mockResolvedValue();

    render(<ExampleDetailDialog example={EXAMPLE} onClose={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Copy JSON" }));

    expect(JSON.parse(writeText.mock.calls[0][0])).toEqual(EXAMPLE);
    expect(
      await screen.findByRole("button", { name: "Copied" })
    ).toBeInTheDocument();
  });
});
