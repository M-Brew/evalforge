import type { StatusTone } from "@/components/common/StatusBadge";
import type { ExperimentProgress } from "@/lib/types";

/** Badge tone for each experiment status. */
export const experimentStatusTone: Record<
  ExperimentProgress["status"],
  StatusTone
> = {
  pending: "default",
  queued: "info",
  running: "warning",
  completed: "success",
  completed_with_errors: "warning",
  failed: "error",
};
