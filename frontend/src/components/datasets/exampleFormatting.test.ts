import { describe, expect, it } from "vitest";

import { DatasetExample } from "@/lib/types";

import {
  collectInputKeys,
  formatCellValue,
  formatDetailValue,
  humanizeKey,
  isEmptyValue,
  sortInputKeys,
} from "./exampleFormatting";

function example(input: Record<string, unknown>): DatasetExample {
  return { id: crypto.randomUUID(), input };
}

describe("sortInputKeys", () => {
  it("puts the question first and context last, whatever the API order", () => {
    // PostgreSQL JSONB returns "context" before "question".
    expect(sortInputKeys(["context", "question"])).toEqual([
      "question",
      "context",
    ]);
  });

  it("orders other keys alphabetically between them", () => {
    expect(
      sortInputKeys(["documents", "tone", "query", "language"])
    ).toEqual(["query", "language", "tone", "documents"]);
  });

  it("removes duplicates", () => {
    expect(sortInputKeys(["a", "b", "a"])).toEqual(["a", "b"]);
  });
});

describe("collectInputKeys", () => {
  it("combines the input keys of all examples", () => {
    expect(
      collectInputKeys([
        example({ context: "c", question: "q" }),
        example({ question: "q", locale: "en" }),
      ])
    ).toEqual(["question", "locale", "context"]);
  });

  it("returns nothing for no examples", () => {
    expect(collectInputKeys([])).toEqual([]);
  });
});

describe("humanizeKey", () => {
  it.each([
    ["question", "Question"],
    ["reference_context", "Reference context"],
    ["user-name", "User name"],
    ["userId", "User id"],
  ])("%s -> %s", (key, label) => {
    expect(humanizeKey(key)).toBe(label);
  });
});

describe("value formatting", () => {
  it.each([null, undefined, "", "   "])("treats %j as empty", (value) => {
    expect(isEmptyValue(value)).toBe(true);
    expect(formatCellValue(value)).toBe("");
  });

  it("keeps zero and false", () => {
    expect(isEmptyValue(0)).toBe(false);
    expect(formatCellValue(false)).toBe("false");
  });

  it("shows strings as they are", () => {
    expect(formatCellValue("line 1\nline 2")).toBe("line 1\nline 2");
  });

  it("shows structured values as compact JSON in cells", () => {
    expect(formatCellValue({ a: [1, 2] })).toBe('{"a":[1,2]}');
  });

  it("shows structured values as indented JSON in the dialog", () => {
    expect(formatDetailValue({ a: 1 })).toBe('{\n  "a": 1\n}');
  });
});
