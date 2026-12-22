import { describe, expect, it } from "vitest";

import { safeRedirectPath } from "./AuthProvider";

describe("safeRedirectPath", () => {
  it.each([
    ["/projects", "/projects"],
    ["/experiments/1?tab=results", "/experiments/1?tab=results"],
  ])("keeps the site path %s", (next, expected) => {
    expect(safeRedirectPath(next)).toBe(expected);
  });

  it.each([
    null,
    "",
    "https://evil.example.com",
    "//evil.example.com",
    "/\\evil.example.com",
    "javascript:alert(1)",
    "/login",
  ])("falls back to the dashboard for %s", (next) => {
    expect(safeRedirectPath(next)).toBe("/");
  });
});
