import { describe, expect, it } from "vitest";

import { missedIds, relevanceGrades } from "./passages";

const passage = (id: string | null) => ({ id, text: "t", rank: 1, score: null });

describe("relevanceGrades", () => {
  it("grades a plain list 1 and drops zero grades", () => {
    expect(relevanceGrades(["a", "b"])).toEqual({ a: 1, b: 1 });
    expect(relevanceGrades({ a: 2, b: 0 })).toEqual({ a: 2 });
    expect(relevanceGrades(null)).toBeNull();
    expect(relevanceGrades(undefined)).toBeNull();
  });
});

describe("missedIds", () => {
  it("lists relevant ids that were not retrieved", () => {
    expect(
      missedIds([passage("a"), passage(null)], { a: 1, b: 1, c: 2 })
    ).toEqual(["b", "c"]);
    expect(missedIds([passage("a")], null)).toEqual([]);
  });
});
