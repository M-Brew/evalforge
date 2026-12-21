import {
  Chip,
  LinearProgress,
  Stack,
  Typography,
} from "@mui/material";

import { ExperimentProgress } from "@/lib/types";

const colors = {
  pending: "default",
  queued: "info",
  running: "warning",
  completed: "success",
  completed_with_errors: "warning",
  failed: "error",
} as const;

export default function ExperimentStatus({
  progress,
}: {
  progress: ExperimentProgress;
}) {
  const color = colors[progress.status];

  const percentage =
    progress.total_examples > 0
      ? (
          progress.processed_examples /
          progress.total_examples
        ) * 100
      : 0;

  return (
    <Stack spacing={2}>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Typography sx={{ fontWeight: 600 }}>
          Execution progress
        </Typography>

        <Chip
          label={progress.status.replaceAll("_", " ")}
          color={color}
        />
      </Stack>

      <LinearProgress
        variant="determinate"
        value={percentage}
      />

      <Typography variant="body2" color="text.secondary">
        {progress.processed_examples} of{" "}
        {progress.total_examples} processed ·{" "}
        {progress.failed_examples} failed
      </Typography>
    </Stack>
  );
}