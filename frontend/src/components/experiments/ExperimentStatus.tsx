import { LinearProgress, Stack, Typography } from "@mui/material";

import { fontMono } from "@/app/theme";
import StatusBadge from "@/components/common/StatusBadge";
import { ExperimentProgress } from "@/lib/types";
import { experimentStatusTone } from "./experimentStatusTone";

export default function ExperimentStatus({
  progress,
}: {
  progress: ExperimentProgress;
}) {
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
        <Typography variant="h6" component="h2">
          Execution progress
        </Typography>

        <StatusBadge
          size="medium"
          label={progress.status.replaceAll("_", " ")}
          tone={experimentStatusTone[progress.status]}
        />
      </Stack>

      <LinearProgress
        variant="determinate"
        value={percentage}
        color={progress.status === "failed" ? "error" : "primary"}
        aria-label="Examples processed"
      />

      <Typography
        variant="body2"
        color="text.secondary"
        sx={{ fontFamily: fontMono, fontVariantNumeric: "tabular-nums" }}
      >
        {progress.processed_examples} / {progress.total_examples} processed
        · {progress.failed_examples} failed
      </Typography>
    </Stack>
  );
}
