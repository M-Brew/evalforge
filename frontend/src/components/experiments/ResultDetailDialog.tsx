"use client";

import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  IconButton,
  Stack,
  Typography,
} from "@mui/material";

import CloseIcon from "@mui/icons-material/Close";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";

import { ReactNode } from "react";

import {
  formatDetailValue,
  humanizeKey,
  isEmptyValue,
  sortInputKeys,
} from "@/components/datasets/exampleFormatting";
import { EvaluationResult, ExperimentResultDetail } from "@/lib/types";

import OutcomeChip from "./OutcomeChip";
import PassageList from "./PassageList";
import { relevanceGrades } from "./passages";
import {
  formatCost,
  formatLatency,
  formatNumber,
  formatScore,
  isNotApplicable,
  resultOutcome,
} from "./experimentMetrics";
import { fontMono } from "@/app/theme";

type Props = {
  result: ExperimentResultDetail | null;
  position?: number;
  total?: number;
  onClose: () => void;
  onPrevious?: () => void;
  onNext?: () => void;
};

export default function ResultDetailDialog({
  result,
  position,
  total,
  onClose,
  onPrevious,
  onNext,
}: Props) {
  return (
    <Dialog
      open={result !== null}
      onClose={onClose}
      fullWidth
      maxWidth="md"
      scroll="paper"
      aria-labelledby="result-detail-title"
    >
      {result && (
        <>
          <DialogTitle
            id="result-detail-title"
            sx={{ display: "flex", alignItems: "flex-start", gap: 2 }}
          >
            <Box sx={{ flexGrow: 1, minWidth: 0 }}>
              <Stack
                direction="row"
                spacing={1.5}
                sx={{ alignItems: "center", flexWrap: "wrap" }}
              >
                <Typography variant="h6" component="span">
                  {result.example.external_id
                    ? `Example ${result.example.external_id}`
                    : "Example"}
                </Typography>
                <OutcomeChip outcome={resultOutcome(result)} />
                {result.evaluation_status === "completed_with_errors" && (
                  <Chip
                    size="small"
                    variant="outlined"
                    color="warning"
                    label="Evaluator error"
                  />
                )}
                {(result.attempt_count ?? 1) > 1 && (
                  <Chip
                    size="small"
                    variant="outlined"
                    label={`Attempt ${result.attempt_count}`}
                  />
                )}
              </Stack>
              <Typography variant="body2" color="text.secondary">
                {position !== undefined && total !== undefined
                  ? `${position} of ${total} · `
                  : ""}
                {formatLatency(result.latency_ms)} ·{" "}
                {result.input_tokens === null
                  ? "—"
                  : formatNumber(result.input_tokens)}{" "}
                in /{" "}
                {result.output_tokens === null
                  ? "—"
                  : formatNumber(result.output_tokens)}{" "}
                out tokens · {formatCost(result.estimated_cost)}
              </Typography>
            </Box>
            <IconButton aria-label="Close" onClick={onClose} edge="end">
              <CloseIcon />
            </IconButton>
          </DialogTitle>

          <DialogContent dividers>
            <Stack spacing={3}>
              {result.error && (
                <Alert severity="error" sx={{ whiteSpace: "pre-wrap" }}>
                  {result.error}
                </Alert>
              )}

              <Box
                sx={{
                  display: "grid",
                  gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" },
                  gap: 2,
                }}
              >
                <TextPanel
                  label={
                    result.retrieved_contexts != null ? "Answer" : "Model output"
                  }
                  value={result.generated_output}
                />
                <TextPanel
                  label="Reference answer"
                  value={result.example.reference_answer}
                />
              </Box>

              <Section title="Evaluations">
                {result.evaluations.length === 0 ? (
                  <Muted>No evaluation results.</Muted>
                ) : (
                  <Stack spacing={1.5}>
                    {result.evaluations.map((evaluation) => (
                      <EvaluationCard
                        key={evaluation.id}
                        evaluation={evaluation}
                      />
                    ))}
                  </Stack>
                )}
              </Section>

              {result.retrieved_contexts != null && (
                <>
                  <Divider />
                  <Section
                    title="Retrieved passages"
                    note={`${result.retrieved_contexts.length} from the endpoint`}
                  >
                    <PassageList
                      passages={result.retrieved_contexts}
                      relevance={relevanceGrades(
                        result.example.reference_doc_ids
                      )}
                    />
                  </Section>
                </>
              )}

              <Divider />

              <Section
                title="Input"
                note={
                  result.retrieved_contexts != null
                    ? "Sent to the endpoint"
                    : "Sent to the model"
                }
              >
                <Stack spacing={1.5}>
                  {sortInputKeys(Object.keys(result.example.input)).map(
                    (key) => (
                      <Box key={key}>
                        <Typography
                          variant="caption"
                          color="text.secondary"
                        >
                          {humanizeKey(key)}{" "}
                          {result.retrieved_contexts == null && (
                            <code>{`{{ ${key} }}`}</code>
                          )}
                        </Typography>
                        <Typography sx={{ whiteSpace: "pre-wrap" }}>
                          {formatDetailValue(result.example.input[key])}
                        </Typography>
                      </Box>
                    )
                  )}
                </Stack>
              </Section>

              {!isEmptyValue(result.example.reference_context) && (
                <>
                  <Divider />
                  <Section
                    title="Reference context"
                    note="Evaluation only"
                  >
                    <Typography sx={{ whiteSpace: "pre-wrap" }}>
                      {result.example.reference_context}
                    </Typography>
                  </Section>
                </>
              )}
            </Stack>
          </DialogContent>

          <DialogActions sx={{ px: 3 }}>
            <Button
              startIcon={<ChevronLeftIcon />}
              onClick={onPrevious}
              disabled={!onPrevious}
            >
              Previous
            </Button>
            <Button
              endIcon={<ChevronRightIcon />}
              onClick={onNext}
              disabled={!onNext}
            >
              Next
            </Button>
          </DialogActions>
        </>
      )}
    </Dialog>
  );
}

function EvaluationCard({
  evaluation,
}: {
  evaluation: EvaluationResult;
}) {
  const details = Object.entries(evaluation.details ?? {});

  return (
    <Box
      sx={{
        border: 1,
        borderColor: "divider",
        borderRadius: 1,
        p: 1.5,
      }}
    >
      <Stack
        direction="row"
        spacing={1}
        sx={{ alignItems: "center", flexWrap: "wrap" }}
      >
        <Typography sx={{ fontWeight: 600 }}>
          {evaluation.evaluator_name}
        </Typography>
        <Chip
          size="small"
          label={
            isNotApplicable(evaluation)
              ? "Not applicable"
              : evaluation.passed === null
              ? "No verdict"
              : evaluation.passed
                ? "Passed"
                : "Failed"
          }
          color={
            evaluation.passed === null
              ? "default"
              : evaluation.passed
                ? "success"
                : "error"
          }
        />
        <Typography variant="body2" color="text.secondary">
          Score {formatScore(evaluation.score)}
        </Typography>
      </Stack>

      {evaluation.explanation && (
        <Typography variant="body2" sx={{ mt: 1 }}>
          {evaluation.explanation}
        </Typography>
      )}

      {details.length > 0 && (
        <Box
          component="dl"
          sx={{
            display: "grid",
            gridTemplateColumns: "max-content 1fr",
            columnGap: 2,
            rowGap: 0.5,
            m: 0,
            mt: 1,
          }}
        >
          {details.map(([key, value]) => (
            <Box key={key} sx={{ display: "contents" }}>
              <Typography
                component="dt"
                variant="caption"
                color="text.secondary"
              >
                {humanizeKey(key)}
              </Typography>
              <Typography
                component="dd"
                variant="caption"
                sx={{ m: 0, fontFamily: fontMono, wordBreak: "break-word" }}
              >
                {formatDetailValue(value) || "—"}
              </Typography>
            </Box>
          ))}
        </Box>
      )}
    </Box>
  );
}

function TextPanel({
  label,
  value,
}: {
  label: string;
  value: string | null;
}) {
  return (
    <Box
      sx={{
        border: 1,
        borderColor: "divider",
        borderRadius: 1,
        p: 1.5,
        minWidth: 0,
      }}
    >
      <Typography variant="caption" color="text.secondary">
        {label}
      </Typography>
      {isEmptyValue(value) ? (
        <Muted>None</Muted>
      ) : (
        <Typography sx={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
          {value}
        </Typography>
      )}
    </Box>
  );
}

function Section({
  title,
  note,
  children,
}: {
  title: string;
  note?: string;
  children: ReactNode;
}) {
  return (
    <Box component="section" aria-label={title}>
      <Stack
        direction="row"
        spacing={1.5}
        sx={{ alignItems: "center", mb: 1.5 }}
      >
        <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
          {title}
        </Typography>
        {note && <Chip label={note} size="small" variant="outlined" />}
      </Stack>
      {children}
    </Box>
  );
}

function Muted({ children }: { children: ReactNode }) {
  return (
    <Typography color="text.secondary" sx={{ fontStyle: "italic" }}>
      {children}
    </Typography>
  );
}
