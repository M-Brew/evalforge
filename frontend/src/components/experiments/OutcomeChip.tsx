import StatusBadge, { StatusTone } from "@/components/common/StatusBadge";

import { ResultOutcome } from "./experimentMetrics";

const appearance: Record<ResultOutcome, { label: string; tone: StatusTone }> = {
  passed: { label: "Passed", tone: "success" },
  failed: { label: "Failed evaluation", tone: "error" },
  error: { label: "Error", tone: "warning" },
  pending: { label: "No verdict", tone: "default" },
};

export default function OutcomeChip({
  outcome,
}: {
  outcome: ResultOutcome;
}) {
  const { label, tone } = appearance[outcome];

  return <StatusBadge label={label} tone={tone} />;
}
