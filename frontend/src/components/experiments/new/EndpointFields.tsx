"use client";

import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Button,
  IconButton,
  Stack,
  TextField,
  Typography,
} from "@mui/material";

import AddIcon from "@mui/icons-material/Add";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutlined";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";

import { useState } from "react";

import PassageList from "@/components/experiments/PassageList";
import { formatLatency } from "@/components/experiments/experimentMetrics";
import { fontMono } from "@/app/theme";
import { api } from "@/lib/api";
import { EndpointForm, ParameterRow, buildTarget } from "@/lib/experimentForm";
import { TargetTestResult } from "@/lib/types";

type Props = {
  mode: "rag" | "retrieval";
  form: EndpointForm;
  onChange: (form: EndpointForm) => void;
  projectId: string;
  /** The dataset version whose first example the test sends. */
  versionId: string;
};

export default function EndpointFields({
  mode,
  form,
  onChange,
  projectId,
  versionId,
}: Props) {
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TargetTestResult | null>(null);
  const [testError, setTestError] = useState<string | null>(null);

  function set<K extends keyof EndpointForm>(key: K, value: EndpointForm[K]) {
    onChange({ ...form, [key]: value });
  }

  function setParameter(index: number, row: ParameterRow) {
    set(
      "parameters",
      form.parameters.map((item, position) => (position === index ? row : item))
    );
  }

  async function test() {
    const built = buildTarget(form, mode);

    setTestResult(null);

    if (!built.ok) {
      setTestError(built.error);
      return;
    }

    try {
      setTesting(true);
      setTestError(null);

      setTestResult(
        await api.post<TargetTestResult>("/targets/test", {
          project_id: projectId,
          dataset_version_id: versionId,
          target: built.target,
        })
      );
    } catch (err) {
      setTestError(err instanceof Error ? err.message : "The test failed.");
    } finally {
      setTesting(false);
    }
  }

  return (
    <Stack spacing={2.5}>
      <TextField
        label="Endpoint URL"
        placeholder="https://rag.example.com/query"
        value={form.url}
        onChange={(event) => set("url", event.target.value)}
        fullWidth
        helperText={
          'EvalForge POSTs {"input": {...}, "parameters": {...}, "example_id": "..."} for each example.'
        }
      />

      <Box>
        <Typography variant="subtitle2" sx={{ mb: 1 }}>
          Parameters
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
          Sent with every request. Values are read as JSON when
          they can be (5, true, [&quot;a&quot;]) and as text otherwise.
          Run two experiments that differ in one parameter to
          compare settings.
        </Typography>

        <Stack spacing={1}>
          {form.parameters.map((row, index) => (
            <Stack key={index} direction="row" spacing={1}>
              <TextField
                size="small"
                label="Name"
                value={row.key}
                onChange={(event) =>
                  setParameter(index, { ...row, key: event.target.value })
                }
                sx={{ flex: 1 }}
              />
              <TextField
                size="small"
                label="Value"
                value={row.value}
                onChange={(event) =>
                  setParameter(index, { ...row, value: event.target.value })
                }
                sx={{ flex: 2 }}
              />
              <IconButton
                aria-label={`Remove parameter ${row.key || index + 1}`}
                onClick={() =>
                  set(
                    "parameters",
                    form.parameters.filter((_, position) => position !== index)
                  )
                }
              >
                <DeleteOutlineIcon />
              </IconButton>
            </Stack>
          ))}
        </Stack>

        <Button
          size="small"
          startIcon={<AddIcon />}
          onClick={() =>
            set("parameters", [...form.parameters, { key: "", value: "" }])
          }
          sx={{ mt: 1 }}
        >
          Add parameter
        </Button>
      </Box>

      <TextField
        label="Timeout (seconds)"
        type="number"
        value={form.timeoutSeconds}
        onChange={(event) => set("timeoutSeconds", event.target.value)}
        slotProps={{ htmlInput: { min: 1, max: 300, step: 1 } }}
        sx={{ maxWidth: 240 }}
      />

      <Accordion variant="outlined" disableGutters>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography>Response mapping</Typography>
        </AccordionSummary>
        <AccordionDetails>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Where EvalForge finds values in your endpoint&apos;s JSON
            response. Paths are dot-separated and may index lists,
            such as data.results or choices.0.text.
          </Typography>
          <Box
            sx={{
              display: "grid",
              gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" },
              gap: 2,
            }}
          >
            {mode === "rag" && (
              <TextField
                size="small"
                label="Answer path"
                value={form.answerPath}
                onChange={(event) => set("answerPath", event.target.value)}
              />
            )}
            <TextField
              size="small"
              label="Passages path"
              value={form.contextsPath}
              onChange={(event) => set("contextsPath", event.target.value)}
            />
            <TextField
              size="small"
              label="Passage id key"
              value={form.idKey}
              onChange={(event) => set("idKey", event.target.value)}
            />
            <TextField
              size="small"
              label="Passage text key"
              value={form.textKey}
              onChange={(event) => set("textKey", event.target.value)}
            />
            <TextField
              size="small"
              label="Passage score key"
              value={form.scoreKey}
              onChange={(event) => set("scoreKey", event.target.value)}
            />
          </Box>
        </AccordionDetails>
      </Accordion>

      <Box>
        <Button
          variant="outlined"
          onClick={test}
          disabled={testing || !versionId || !form.url.trim()}
        >
          {testing ? "Calling endpoint..." : "Test endpoint"}
        </Button>
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ display: "block", mt: 0.5 }}
        >
          {versionId
            ? "Sends the dataset version's first example once."
            : "Choose a dataset version to test with one of its examples."}
        </Typography>
      </Box>

      {testError && <Alert severity="error">{testError}</Alert>}

      {testResult && <TestResult result={testResult} mode={mode} />}
    </Stack>
  );
}

function TestResult({
  result,
  mode,
}: {
  result: TargetTestResult;
  mode: "rag" | "retrieval";
}) {
  const example = result.external_id ?? result.example_id;

  return (
    <Stack spacing={1.5}>
      {result.ok ? (
        <Alert severity="success">
          Example {example} · {formatLatency(result.latency_ms)} ·{" "}
          {result.contexts.length} passage(s)
          {mode === "rag" && result.answer === null && " · no answer"}
        </Alert>
      ) : (
        <Alert severity="error" sx={{ whiteSpace: "pre-wrap" }}>
          Example {example}: {result.error}
        </Alert>
      )}

      {result.response_excerpt && (
        <Box>
          <Typography variant="caption" color="text.secondary">
            Start of the response
          </Typography>
          <Box
            component="pre"
            sx={{
              m: 0,
              p: 1.5,
              border: 1,
              borderColor: "divider",
              borderRadius: 1,
              fontFamily: fontMono,
              fontSize: 12,
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
              maxHeight: 240,
              overflow: "auto",
            }}
          >
            {result.response_excerpt}
          </Box>
        </Box>
      )}

      {result.ok && mode === "rag" && (
        <Box>
          <Typography variant="caption" color="text.secondary">
            Answer
          </Typography>
          <Typography sx={{ whiteSpace: "pre-wrap" }}>
            {result.answer ?? "—"}
          </Typography>
        </Box>
      )}

      {result.ok && <PassageList passages={result.contexts} />}
    </Stack>
  );
}
