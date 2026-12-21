import { afterEach, describe, expect, it, vi } from "vitest";

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DatasetExample } from "@/lib/types";

import DatasetExamplesGrid from "./DatasetExamplesGrid";

const ROWS: DatasetExample[] = [
  {
    id: "id-1",
    external_id: "q001",
    input: { context: "Bundle prices.", question: "Price of 5GB?" },
    reference_answer: "GHS 50.",
    metadata: { category: "data-bundles", difficulty: "easy", tier: "a" },
  },
  {
    id: "id-2",
    external_id: "q002",
    input: { context: "Roaming rules.", question: "Is roaming free?" },
    reference_answer: "No.",
    metadata: {},
  },
];

afterEach(cleanup);

function renderGrid(rows = ROWS) {
  return render(
    <DatasetExamplesGrid
      rows={rows}
      rowCount={30}
      loading={false}
      paginationModel={{ page: 1, pageSize: 10 }}
      onPaginationModelChange={vi.fn()}
      pageSizeOptions={[10, 25]}
    />
  );
}

describe("DatasetExamplesGrid", () => {
  it("has a column per input field, question before context", () => {
    renderGrid();

    const headers = screen
      .getAllByRole("columnheader")
      .map((header) => header.textContent);

    expect(headers).toEqual([
      "ID",
      "Question",
      "Context",
      "Reference answer",
      "Metadata",
    ]);
  });

  it("shows input values as text, not JSON", () => {
    renderGrid();

    expect(screen.getByText("Price of 5GB?")).toBeInTheDocument();
    expect(screen.queryByText(/\{"question"/)).toBeNull();
  });

  it("summarises metadata as tags", () => {
    renderGrid();

    expect(screen.getByText("Category: data-bundles")).toBeInTheDocument();
    expect(screen.getByText("+1")).toBeInTheDocument();
  });

  it("opens the clicked example and moves between examples", async () => {
    const user = userEvent.setup();
    renderGrid();

    await user.click(screen.getByText("Price of 5GB?"));

    let dialog = within(await screen.findByRole("dialog"));
    expect(dialog.getByText(/Example q001/)).toBeInTheDocument();
    // Page 2 of 10 rows: the first row is example 11 of 30.
    expect(dialog.getByText(/11 of 30/)).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Previous" })).toBeDisabled();

    await user.click(dialog.getByRole("button", { name: "Next" }));

    dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText(/Example q002/)).toBeInTheDocument();
    expect(dialog.getByText(/12 of 30/)).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("puts extra input fields in a single column", () => {
    renderGrid([
      {
        id: "id-3",
        input: { question: "q", a: "1", b: "2", c: "3" },
      },
    ]);

    const headers = screen
      .getAllByRole("columnheader")
      .map((header) => header.textContent);

    expect(headers).toContain("More inputs");
    expect(screen.getByText("+1 field")).toBeInTheDocument();
  });
});
