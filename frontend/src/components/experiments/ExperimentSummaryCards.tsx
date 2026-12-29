import {
  Box,
  Card,
  CardContent,
  LinearProgress,
  Typography,
} from "@mui/material";

import { ReactNode } from "react";

import {
  ExperimentSummary,
  formatCost,
  formatLatency,
  formatNumber,
  formatPercent,
  formatScore,
} from "./experimentMetrics";

export default function ExperimentSummaryCards({
  summary,
}: {
  summary: ExperimentSummary;
}) {
  const perExampleCost =
    summary.totalCost !== null && summary.total > 0
      ? summary.totalCost / summary.total
      : null;

  return (
    <Box
      sx={{
        display: "grid",
        gap: 2,
        // Fills each row, however many evaluators there are.
        gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
      }}
    >
      <Tile
        label="Passed every evaluator"
        value={`${summary.allPassed} / ${summary.total}`}
        progress={
          summary.total > 0 ? summary.allPassed / summary.total : null
        }
        caption={
          summary.errored > 0
            ? `${summary.errored} model call${
                summary.errored === 1 ? "" : "s"
              } failed`
            : "No model errors"
        }
      />

      {summary.evaluators.map((evaluator) => (
        <Tile
          key={evaluator.name}
          label={evaluator.name}
          value={formatPercent(evaluator.passRate)}
          progress={evaluator.passRate}
          caption={`${evaluator.passed} passed · ${evaluator.failed} failed${
            evaluator.unclassified
              ? ` · ${evaluator.unclassified} no verdict`
              : ""
          }${
            evaluator.notApplicable
              ? ` · ${evaluator.notApplicable} n/a`
              : ""
          } · avg score ${formatScore(evaluator.averageScore)}`}
        />
      ))}

      <Tile
        label="Latency"
        value={formatLatency(summary.averageLatencyMs)}
        caption={`average · p95 ${formatLatency(summary.p95LatencyMs)}`}
      />

      <Tile
        label="Cost"
        value={formatCost(summary.totalCost)}
        caption={
          <>
            {formatCost(perExampleCost)} per example ·{" "}
            {formatNumber(summary.inputTokens)} in /{" "}
            {formatNumber(summary.outputTokens)} out tokens
          </>
        }
      />
    </Box>
  );
}

function Tile({
  label,
  value,
  caption,
  progress,
}: {
  label: string;
  value: string;
  caption: ReactNode;
  progress?: number | null;
}) {
  return (
    <Card>
      <CardContent>
        <Typography color="text.secondary" variant="body2">
          {label}
        </Typography>
        <Typography variant="h4" sx={{ my: 1, fontWeight: 700 }}>
          {value}
        </Typography>
        {progress !== undefined && (
          <LinearProgress
            variant="determinate"
            value={(progress ?? 0) * 100}
            color={
              progress === null
                ? "inherit"
                : progress >= 0.9
                  ? "success"
                  : progress >= 0.6
                    ? "warning"
                    : "error"
            }
            sx={{ mb: 1, height: 6, borderRadius: 3 }}
            aria-label={`${label} rate`}
          />
        )}
        <Typography variant="caption" color="text.secondary">
          {caption}
        </Typography>
      </CardContent>
    </Card>
  );
}
