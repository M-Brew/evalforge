import { Chip } from "@mui/material";

import { ResultOutcome } from "./experimentMetrics";

const appearance = {
  passed: { label: "Passed", color: "success" },
  failed: { label: "Failed evaluation", color: "error" },
  error: { label: "Error", color: "warning" },
  pending: { label: "No verdict", color: "default" },
} as const;

export default function OutcomeChip({
  outcome,
}: {
  outcome: ResultOutcome;
}) {
  const { label, color } = appearance[outcome];

  return <Chip size="small" label={label} color={color} />;
}
