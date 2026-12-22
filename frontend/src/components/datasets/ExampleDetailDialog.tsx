"use client";

import {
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
  Tooltip,
  Typography,
} from "@mui/material";

import CloseIcon from "@mui/icons-material/Close";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";

import { ReactNode, useEffect, useState } from "react";

import { DatasetExample } from "@/lib/types";

import {
  formatDetailValue,
  humanizeKey,
  isEmptyValue,
  sortInputKeys,
} from "./exampleFormatting";
import { fontMono } from "@/app/theme";

type Props = {
  example: DatasetExample | null;
  /** 1-based position of the example in the whole version. */
  position?: number;
  total?: number;
  onClose: () => void;
  onPrevious?: () => void;
  onNext?: () => void;
};

export default function ExampleDetailDialog({
  example,
  position,
  total,
  onClose,
  onPrevious,
  onNext,
}: Props) {
  return (
    <Dialog
      open={example !== null}
      onClose={onClose}
      fullWidth
      maxWidth="md"
      scroll="paper"
      aria-labelledby="example-detail-title"
    >
      {example && (
        <ExampleDetail
          // Remount per example so the "Copied" state resets.
          key={example.id}
          example={example}
          position={position}
          total={total}
          onClose={onClose}
          onPrevious={onPrevious}
          onNext={onNext}
        />
      )}
    </Dialog>
  );
}

function ExampleDetail({
  example,
  position,
  total,
  onClose,
  onPrevious,
  onNext,
}: Props & { example: DatasetExample }) {
  const [copyState, setCopyState] =
    useState<"idle" | "copied" | "failed">("idle");

  useEffect(() => {
    if (copyState === "idle") return;

    const timer = setTimeout(() => setCopyState("idle"), 2000);
    return () => clearTimeout(timer);
  }, [copyState]);

  async function copyJson() {
    try {
      await navigator.clipboard.writeText(
        JSON.stringify(example, null, 2)
      );
      setCopyState("copied");
    } catch {
      // The clipboard is unavailable outside secure contexts.
      setCopyState("failed");
    }
  }

  const inputKeys = sortInputKeys(Object.keys(example.input ?? {}));
  const metadata = example.metadata ?? {};
  const metadataKeys = Object.keys(metadata).sort();

  const title = example.external_id
    ? `Example ${example.external_id}`
    : "Example";

  return (
    <>
      <DialogTitle
        id="example-detail-title"
        sx={{ display: "flex", alignItems: "flex-start", gap: 2 }}
      >
        <Box sx={{ flexGrow: 1, minWidth: 0 }}>
          <Typography variant="h6" component="span">
            {title}
          </Typography>

          <Typography
            variant="body2"
            color="text.secondary"
            sx={{ wordBreak: "break-all" }}
          >
            {position !== undefined && total !== undefined
              ? `${position} of ${total} · `
              : ""}
            ID {example.id}
            {example.created_at
              ? ` · Added ${new Date(example.created_at).toLocaleString()}`
              : ""}
          </Typography>
        </Box>

        <IconButton aria-label="Close" onClick={onClose} edge="end">
          <CloseIcon />
        </IconButton>
      </DialogTitle>

      <DialogContent dividers>
        <Stack spacing={3}>
          <Section
            title="Input"
            usage="Sent to the model: fills the prompt template"
          >
            {inputKeys.length === 0 ? (
              <EmptyValue />
            ) : (
              <Stack spacing={2}>
                {inputKeys.map((key) => (
                  <Field
                    key={key}
                    label={humanizeKey(key)}
                    variable={key}
                    value={example.input[key]}
                  />
                ))}
              </Stack>
            )}
          </Section>

          <Divider />

          <Section
            title="Reference"
            usage="Evaluation only: never sent to the model"
          >
            <Stack spacing={2}>
              <Field
                label="Reference answer"
                value={example.reference_answer}
              />
              <Field
                label="Reference context"
                value={example.reference_context}
              />
            </Stack>
          </Section>

          <Divider />

          <Section
            title="Metadata"
            usage="Not used in prompts or evaluation"
          >
            {metadataKeys.length === 0 ? (
              <EmptyValue />
            ) : (
              <Box
                component="dl"
                sx={{
                  display: "grid",
                  gridTemplateColumns: "minmax(120px, max-content) 1fr",
                  columnGap: 3,
                  rowGap: 1,
                  m: 0,
                }}
              >
                {metadataKeys.map((key) => (
                  <MetadataRow
                    key={key}
                    name={key}
                    value={metadata[key]}
                  />
                ))}
              </Box>
            )}
          </Section>
        </Stack>
      </DialogContent>

      <DialogActions sx={{ justifyContent: "space-between", px: 3 }}>
        <Button
          startIcon={<ContentCopyIcon />}
          onClick={copyJson}
          color={copyState === "failed" ? "error" : "primary"}
        >
          {copyState === "copied"
            ? "Copied"
            : copyState === "failed"
              ? "Copy failed"
              : "Copy JSON"}
        </Button>

        <Stack direction="row" spacing={1}>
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
        </Stack>
      </DialogActions>
    </>
  );
}

function Section({
  title,
  usage,
  children,
}: {
  title: string;
  usage: string;
  children: ReactNode;
}) {
  return (
    <Box component="section" aria-label={title}>
      <Stack
        direction="row"
        spacing={1.5}
        sx={{ alignItems: "center", mb: 1.5, flexWrap: "wrap" }}
      >
        <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
          {title}
        </Typography>

        <Chip label={usage} size="small" variant="outlined" />
      </Stack>

      {children}
    </Box>
  );
}

function Field({
  label,
  variable,
  value,
}: {
  label: string;
  /** Prompt template variable name, for input fields. */
  variable?: string;
  value: unknown;
}) {
  const text = formatDetailValue(value);
  const isStructured = typeof value === "object" && value !== null;

  return (
    <Box>
      <Stack
        direction="row"
        spacing={1}
        sx={{ alignItems: "baseline", mb: 0.5 }}
      >
        <Typography variant="body2" sx={{ fontWeight: 600 }}>
          {label}
        </Typography>

        {variable && (
          <Tooltip title="Prompt template variable">
            <Typography
              variant="caption"
              color="text.secondary"
              sx={{ fontFamily: fontMono }}
            >
              {`{{ ${variable} }}`}
            </Typography>
          </Tooltip>
        )}
      </Stack>

      {isEmptyValue(value) ? (
        <EmptyValue />
      ) : (
        <Box
          component={isStructured ? "pre" : "div"}
          sx={{
            m: 0,
            p: 1.5,
            borderRadius: 1,
            bgcolor: "action.hover",
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
            fontFamily: isStructured ? fontMono : undefined,
            fontSize: isStructured ? "0.8125rem" : "0.9375rem",
            lineHeight: 1.6,
          }}
        >
          {text}
        </Box>
      )}
    </Box>
  );
}

function MetadataRow({
  name,
  value,
}: {
  name: string;
  value: unknown;
}) {
  const isStructured = typeof value === "object" && value !== null;

  return (
    <>
      <Typography
        component="dt"
        variant="body2"
        color="text.secondary"
      >
        {humanizeKey(name)}
      </Typography>

      <Typography
        component="dd"
        variant="body2"
        sx={{
          m: 0,
          whiteSpace: "pre-wrap",
          wordBreak: "break-word",
          fontFamily: isStructured ? fontMono : undefined,
        }}
      >
        {isEmptyValue(value) ? "—" : formatDetailValue(value)}
      </Typography>
    </>
  );
}

function EmptyValue() {
  return (
    <Typography variant="body2" color="text.disabled">
      Not provided
    </Typography>
  );
}
