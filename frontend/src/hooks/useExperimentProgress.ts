"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import {
  ExperimentProgress,
  ExperimentStatus,
} from "@/lib/types";

const terminalStatuses: ExperimentStatus[] = [
  "completed",
  "completed_with_errors",
  "failed",
];

export function useExperimentProgress(
  experimentId: string
) {
  const [progress, setProgress] =
    useState<ExperimentProgress | null>(null);

  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      try {
        const data = await api.get<ExperimentProgress>(
          `/experiments/${experimentId}/progress`
        );

        if (!active) return;

        setProgress(data);
        setError(null);

        if (!terminalStatuses.includes(data.status)) {
          timer = setTimeout(poll, 2500);
        }
      } catch (err) {
        if (!active) return;

        setError(
          err instanceof Error
            ? err.message
            : "Unable to retrieve progress"
        );

        // Avoid an aggressive retry loop if the API
        // is temporarily unavailable.
        timer = setTimeout(poll, 5000);
      }
    }

    poll();

    return () => {
      active = false;

      if (timer) {
        clearTimeout(timer);
      }
    };
  }, [experimentId]);

  return { progress, error };
}