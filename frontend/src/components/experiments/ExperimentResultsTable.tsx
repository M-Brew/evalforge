"use client";

import {
  Box,
  Chip,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
} from "@mui/material";

import { DataGrid, GridColDef } from "@mui/x-data-grid";

import { useMemo, useState } from "react";

import {
  formatCellValue,
  humanizeKey,
  sortInputKeys,
} from "@/components/datasets/exampleFormatting";
import { EvaluationResult, ExperimentResultDetail } from "@/lib/types";

import ResultDetailDialog from "./ResultDetailDialog";
import {
  ResultOutcome,
  formatCost,
  formatLatency,
  formatScore,
  isNotApplicable,
  resultOutcome,
} from "./experimentMetrics";

type Filter = "all" | "failed" | "error" | "passed";

const FILTERS: { value: Filter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "failed", label: "Failed evaluation" },
  { value: "error", label: "Errors" },
  { value: "passed", label: "Passed" },
];

type Row = ExperimentResultDetail & { outcome: ResultOutcome };

type Props = {
  results: ExperimentResultDetail[];
  evaluators: string[];
  loading?: boolean;
};

export default function ExperimentResultsTable({
  results,
  evaluators,
  loading = false,
}: Props) {
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const rows: Row[] = useMemo(
    () =>
      results.map((result) => ({
        ...result,
        outcome: resultOutcome(result),
      })),
    [results]
  );

  const counts = useMemo(() => {
    const value: Record<Filter, number> = {
      all: rows.length,
      failed: 0,
      error: 0,
      passed: 0,
    };
    for (const row of rows) {
      if (row.outcome in value) value[row.outcome as Filter] += 1;
    }
    return value;
  }, [rows]);

  const visible =
    filter === "all"
      ? rows
      : rows.filter((row) => row.outcome === filter);

  const columns = useMemo(
    () => buildColumns(rows, evaluators),
    [rows, evaluators]
  );

  // The dialog steps through the filtered rows, so "Next" stays
  // within, for example, the failures being reviewed.
  const selectedIndex = visible.findIndex((row) => row.id === selectedId);
  const selected = selectedIndex === -1 ? null : visible[selectedIndex];

  return (
    <Stack spacing={2}>
      <ToggleButtonGroup
        size="small"
        exclusive
        value={filter}
        onChange={(_, value: Filter | null) => value && setFilter(value)}
        aria-label="Filter results"
        sx={{ flexWrap: "wrap" }}
      >
        {FILTERS.map(({ value, label }) => (
          <ToggleButton key={value} value={value} sx={{ px: 2 }}>
            {label} ({counts[value]})
          </ToggleButton>
        ))}
      </ToggleButtonGroup>

      <DataGrid
        rows={visible}
        columns={columns}
        getRowId={(row) => row.id}
        getRowHeight={() => "auto"}
        autoHeight
        loading={loading}
        initialState={{
          pagination: { paginationModel: { pageSize: 25 } },
        }}
        pageSizeOptions={[10, 25, 50, 100]}
        disableRowSelectionOnClick
        onRowClick={(params) => setSelectedId(String(params.id))}
        onCellKeyDown={(params, event) => {
          if (event.key === "Enter") setSelectedId(String(params.id));
        }}
        localeText={{
          noRowsLabel:
            filter === "all" ? "No results yet" : "No matching results",
        }}
        sx={{
          "& .MuiDataGrid-row": { cursor: "pointer" },
          "& .MuiDataGrid-cell": {
            py: 1,
            alignItems: "flex-start",
            display: "flex",
          },
        }}
      />

      <ResultDetailDialog
        result={selected}
        position={selectedIndex + 1}
        total={visible.length}
        onClose={() => setSelectedId(null)}
        onPrevious={
          selectedIndex > 0
            ? () => setSelectedId(visible[selectedIndex - 1].id)
            : undefined
        }
        onNext={
          selectedIndex !== -1 && selectedIndex < visible.length - 1
            ? () => setSelectedId(visible[selectedIndex + 1].id)
            : undefined
        }
      />
    </Stack>
  );
}

/** The input field to show in the table, e.g. "question" or "text". */
function primaryInputKey(rows: Row[]): string | null {
  const keys = sortInputKeys(
    rows.flatMap((row) => Object.keys(row.example.input))
  );

  return keys[0] ?? null;
}

function buildColumns(rows: Row[], evaluators: string[]): GridColDef<Row>[] {
  const inputKey = primaryInputKey(rows);

  const columns: GridColDef<Row>[] = [
    {
      field: "external_id",
      headerName: "ID",
      width: 90,
      valueGetter: (_value, row) => row.example.external_id ?? "—",
    },
  ];

  if (inputKey) {
    columns.push({
      field: "input",
      headerName: inputKey === "text" ? "Input" : humanizeKey(inputKey),
      flex: 1.4,
      minWidth: 150,
      valueGetter: (_value, row) =>
        formatCellValue(row.example.input[inputKey]),
      renderCell: ({ value }) => <WrappedText text={value} />,
    });
  }

  columns.push(
    {
      field: "reference_answer",
      headerName: "Reference",
      flex: 1,
      minWidth: 100,
      valueGetter: (_value, row) => row.example.reference_answer ?? "",
      renderCell: ({ value }) => <WrappedText text={value} muted />,
    },
    {
      field: "generated_output",
      headerName: "Model output",
      flex: 1.4,
      minWidth: 150,
      valueGetter: (_value, row) =>
        row.generated_output ?? row.error ?? "",
      renderCell: ({ row }) =>
        row.error ? (
          <WrappedText text={row.error} error />
        ) : (
          <WrappedText text={row.generated_output ?? ""} />
        ),
    }
  );

  for (const name of evaluators) {
    columns.push({
      field: `evaluator:${name}`,
      headerName: name,
      width: 125,
      valueGetter: (_value, row) =>
        findEvaluation(row, name)?.score ?? null,
      renderCell: ({ row }) => (
        <EvaluationCell evaluation={findEvaluation(row, name)} />
      ),
    });
  }

  columns.push(
    {
      field: "latency_ms",
      headerName: "Latency",
      type: "number",
      width: 85,
      valueFormatter: (value: number | null) => formatLatency(value),
    },
    {
      field: "tokens",
      headerName: "Tokens",
      type: "number",
      width: 75,
      description: "Input + output tokens",
      valueGetter: (_value, row) =>
        row.input_tokens === null && row.output_tokens === null
          ? null
          : (row.input_tokens ?? 0) + (row.output_tokens ?? 0),
    },
    {
      field: "estimated_cost",
      headerName: "Cost",
      type: "number",
      width: 90,
      valueFormatter: (value: number | null) => formatCost(value),
    }
  );

  return columns;
}

function findEvaluation(
  row: Row,
  name: string
): EvaluationResult | undefined {
  return row.evaluations.find((e) => e.evaluator_name === name);
}

function EvaluationCell({
  evaluation,
}: {
  evaluation: EvaluationResult | undefined;
}) {
  if (!evaluation) {
    return <Typography color="text.disabled">—</Typography>;
  }

  const chip = (
    <Chip
      size="small"
      variant="outlined"
      color={
        evaluation.passed === null
          ? "default"
          : evaluation.passed
            ? "success"
            : "error"
      }
      label={`${
        isNotApplicable(evaluation)
          ? "N/A"
          : evaluation.passed === null
          ? "—"
          : evaluation.passed
            ? "Pass"
            : "Fail"
      } · ${formatScore(evaluation.score)}`}
    />
  );

  return evaluation.explanation ? (
    <Tooltip title={evaluation.explanation}>{chip}</Tooltip>
  ) : (
    chip
  );
}

function WrappedText({
  text,
  muted = false,
  error = false,
}: {
  text: string;
  muted?: boolean;
  error?: boolean;
}) {
  return (
    <Box
      sx={{
        whiteSpace: "normal",
        wordBreak: "break-word",
        display: "-webkit-box",
        WebkitLineClamp: 3,
        WebkitBoxOrient: "vertical",
        overflow: "hidden",
        color: error
          ? "error.main"
          : muted
            ? "text.secondary"
            : "text.primary",
      }}
    >
      {text || "—"}
    </Box>
  );
}
