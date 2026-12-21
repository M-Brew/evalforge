import {
  afterEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  act,
  renderHook,
  waitFor,
} from "@testing-library/react";

import { api } from "@/lib/api";
import { useExperimentProgress } from "./useExperimentProgress";

vi.mock("@/lib/api", () => ({
  api: {
    get: vi.fn(),
  },
}));

afterEach(() => {
  vi.useRealTimers();
  vi.clearAllMocks();
});

describe("useExperimentProgress", () => {
  it("loads progress for an experiment", async () => {
    vi.mocked(api.get).mockResolvedValue({
      status: "running",
      total_examples: 10,
      processed_examples: 4,
      successful_examples: 4,
      failed_examples: 0,
      progress_percentage: 40,
    });

    const { result } = renderHook(() =>
      useExperimentProgress("experiment-1")
    );

    await waitFor(() => {
      expect(result.current.progress?.status).toBe(
        "running"
      );
    });

    expect(api.get).toHaveBeenCalledWith(
      "/experiments/experiment-1/progress"
    );
  });

  it("does not schedule another poll after completion", async () => {
    vi.useFakeTimers();

    vi.mocked(api.get).mockResolvedValue({
      status: "completed",
      total_examples: 10,
      processed_examples: 10,
      successful_examples: 10,
      failed_examples: 0,
      progress_percentage: 100,
    });

    const { result } = renderHook(() =>
      useExperimentProgress("experiment-1")
    );

    await act(async () => {
      await Promise.resolve();
    });

    expect(result.current.progress?.status).toBe(
      "completed"
    );

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });

    expect(api.get).toHaveBeenCalledTimes(1);
  });
});