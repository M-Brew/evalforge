import { describe, expect, it, vi, afterEach } from "vitest";

import { api, ApiError, CSRF_HEADER, UNAUTHORIZED_EVENT } from "./api";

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
        error: {
          code: "PROJECT_NOT_FOUND",
          message: "Project not found.",
        },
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

  it("reads the message and code from the error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        json: async () => ({
          error: {
            code: "EXPERIMENT_NOT_PENDING",
            message: "Only pending experiments can be scheduled.",
          },
        }),
      })
    );

    const error = (await api
      .post("/experiments/1/run")
      .catch((err: unknown) => err)) as ApiError;

    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe(
      "Only pending experiments can be scheduled."
    );
    expect(error.code).toBe("EXPERIMENT_NOT_PENDING");
    expect(error.status).toBe(409);
  });

  it("lists validation errors field by field", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({
          error: {
            code: "VALIDATION_ERROR",
            message: "The request is invalid.",
            details: [
              { loc: ["body", "name"], msg: "Field required" },
            ],
          },
        }),
      })
    );

    await expect(api.post("/projects", {})).rejects.toThrow(
      "name: Field required"
    );
  });

  it("sends the session cookie and the CSRF header", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({}),
    });

    vi.stubGlobal("fetch", mockFetch);

    await api.get("/projects");

    const options = mockFetch.mock.calls[0][1];

    expect(options.credentials).toBe("include");
    expect(options.headers.get(CSRF_HEADER)).toBe("1");
  });

  it("announces a rejected session", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: async () => ({
          error: { code: "TOKEN_EXPIRED", message: "Expired." },
        }),
      })
    );

    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);

    await expect(api.get("/projects")).rejects.toThrow(ApiError);

    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
    expect(listener).toHaveBeenCalledOnce();
  });

  it("does not announce failed sign-ins as expired sessions", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: async () => ({
          error: {
            code: "INVALID_CREDENTIALS",
            message: "Invalid email or password.",
          },
        }),
      })
    );

    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);

    await expect(
      api.post("/auth/login", { email: "a", password: "b" })
    ).rejects.toThrow("Invalid email or password.");

    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
    expect(listener).not.toHaveBeenCalled();
  });
});
