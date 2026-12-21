import { describe, expect, it, vi, afterEach } from "vitest";

import { api, ApiError } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("API client", () => {
  it("returns parsed JSON for successful requests", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        id: "project-1",
        name: "Support Assistant",
      }),
    });

    vi.stubGlobal("fetch", mockFetch);

    const result = await api.get<{
      id: string;
      name: string;
    }>("/projects/project-1");

    expect(result.name).toBe("Support Assistant");
  });

  it("throws ApiError for failed requests", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({
        detail: "Project not found",
      }),
    });

    vi.stubGlobal("fetch", mockFetch);

    await expect(
      api.get("/projects/missing")
    ).rejects.toThrow(ApiError);
  });

  it("sends JSON request bodies", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 201,
      json: async () => ({ id: "project-1" }),
    });

    vi.stubGlobal("fetch", mockFetch);

    await api.post("/projects", {
      name: "Support Assistant",
    });

    const options = mockFetch.mock.calls[0][1];

    expect(options.method).toBe("POST");

    expect(options.headers.get("Content-Type")).toBe(
      "application/json"
    );

    expect(options.body).toBe(
      JSON.stringify({
        name: "Support Assistant",
      })
    );
  });
});