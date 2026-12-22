"use client";

import { Box, Chip, Stack, Tooltip, Typography } from "@mui/material";

import {
  DataGrid,
  GridColDef,
  GridPaginationModel,
} from "@mui/x-data-grid";

import { useMemo, useState } from "react";

import { DatasetExample } from "@/lib/types";

import ExampleDetailDialog from "./ExampleDetailDialog";
import {
  collectInputKeys,
  formatCellValue,
  humanizeKey,
  isEmptyValue,
} from "./exampleFormatting";
import { fontMono } from "@/app/theme";

// Input fields with their own column; any others are summarised
// in one "More inputs" column and shown in full in the dialog.
const MAX_INPUT_COLUMNS = 3;

// Metadata tags shown per row before "+N".
const MAX_METADATA_CHIPS = 2;

type Props = {
  rows: DatasetExample[];
  rowCount: number;
  loading: boolean;
  paginationModel: GridPaginationModel;
  onPaginationModelChange: (model: GridPaginationModel) => void;
  pageSizeOptions: number[];
};

export default function DatasetExamplesGrid({
  rows,
  rowCount,
  loading,
  paginationModel,
  onPaginationModelChange,
  pageSizeOptions,
}: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // One column per input field found on the current page.
  const columns = useMemo(
    () => buildColumns(collectInputKeys(rows)),
    [rows]
  );

  // Selection is by ID, so the dialog closes by itself if the
  // example leaves the current page.
  const selectedIndex = rows.findIndex((row) => row.id === selectedId);
  const selected = selectedIndex === -1 ? null : rows[selectedIndex];

  const pageOffset = paginationModel.page * paginationModel.pageSize;

  return (
    <>
      <DataGrid
        rows={rows}
        columns={columns}
        getRowId={(row) => row.id}
        getRowHeight={() => "auto"}
        autoHeight
        loading={loading}
        paginationMode="server"
        rowCount={rowCount}
        paginationModel={paginationModel}
        onPaginationModelChange={onPaginationModelChange}
        pageSizeOptions={pageSizeOptions}
        disableRowSelectionOnClick
        disableColumnMenu
        onRowClick={(params) => setSelectedId(String(params.id))}
        onCellKeyDown={(params, event) => {
          if (event.key === "Enter") {
            setSelectedId(String(params.id));
          }
        }}
        localeText={{
          noRowsLabel: "No examples in this version.",
        }}
        sx={{
          "& .MuiDataGrid-row": { cursor: "pointer" },
          "& .MuiDataGrid-cell": {
            py: 1.25,
            alignItems: "flex-start",
            display: "flex",
          },
          "& .MuiDataGrid-cell:focus, & .MuiDataGrid-cell:focus-within": {
            outline: "none",
          },
          "& .MuiDataGrid-row:focus-within": {
            outline: "2px solid",
            outlineColor: "primary.main",
            outlineOffset: -2,
          },
        }}
      />

      <ExampleDetailDialog
        example={selected}
        position={
          selected ? pageOffset + selectedIndex + 1 : undefined
        }
        total={rowCount}
        onClose={() => setSelectedId(null)}
        onPrevious={
          selectedIndex > 0
            ? () => setSelectedId(rows[selectedIndex - 1].id)
            : undefined
        }
        onNext={
          selectedIndex !== -1 && selectedIndex < rows.length - 1
            ? () => setSelectedId(rows[selectedIndex + 1].id)
            : undefined
        }
      />
    </>
  );
}

function buildColumns(inputKeys: string[]): GridColDef<DatasetExample>[] {
  const shownKeys = inputKeys.slice(0, MAX_INPUT_COLUMNS);
  const hiddenKeys = inputKeys.slice(MAX_INPUT_COLUMNS);

  const columns: GridColDef<DatasetExample>[] = [
    {
      field: "external_id",
      headerName: "ID",
      width: 110,
      sortable: false,
      renderCell: ({ row }) =>
        row.external_id ? (
          <Typography
            variant="body2"
            sx={{ fontFamily: fontMono, wordBreak: "break-all" }}
          >
            {row.external_id}
          </Typography>
        ) : (
          <Muted>—</Muted>
        ),
    },

    ...shownKeys.map(
      (key): GridColDef<DatasetExample> => ({
        field: `input.${key}`,
        headerName: humanizeKey(key),
        description: `Input field "${key}" (prompt variable {{ ${key} }})`,
        flex: 1,
        minWidth: 200,
        sortable: false,
        valueGetter: (_value, row) => row.input?.[key],
        renderCell: ({ value }) => <ClampedText value={value} />,
      })
    ),
  ];

  if (hiddenKeys.length > 0) {
    columns.push({
      field: "input.__more",
      headerName: "More inputs",
      description: hiddenKeys.join(", "),
      width: 150,
      sortable: false,
      renderCell: ({ row }) => {
        const present = hiddenKeys.filter(
          (key) => !isEmptyValue(row.input?.[key])
        );

        return present.length === 0 ? (
          <Muted>—</Muted>
        ) : (
          <Tooltip title={present.map(humanizeKey).join(", ")}>
            <Typography variant="body2" color="text.secondary">
              +{present.length} field{present.length === 1 ? "" : "s"}
            </Typography>
          </Tooltip>
        );
      },
    });
  }

  columns.push(
    {
      field: "reference_answer",
      headerName: "Reference answer",
      description: "Used by evaluators; never sent to the model",
      flex: 1,
      minWidth: 200,
      sortable: false,
      renderCell: ({ value }) => <ClampedText value={value} />,
    },
    {
      field: "metadata",
      headerName: "Metadata",
      width: 200,
      sortable: false,
      renderCell: ({ row }) => <MetadataChips metadata={row.metadata} />,
    }
  );

  return columns;
}

/** Text cut to three lines; the full value is in the dialog. */
function ClampedText({ value }: { value: unknown }) {
  if (isEmptyValue(value)) return <Muted>—</Muted>;

  const isStructured = typeof value === "object";

  return (
    <Typography
      variant="body2"
      sx={{
        display: "-webkit-box",
        WebkitLineClamp: 3,
        WebkitBoxOrient: "vertical",
        overflow: "hidden",
        whiteSpace: "normal",
        wordBreak: "break-word",
        lineHeight: 1.5,
        fontFamily: isStructured ? fontMono : undefined,
      }}
    >
      {formatCellValue(value)}
    </Typography>
  );
}

function MetadataChips({
  metadata,
}: {
  metadata?: Record<string, unknown> | null;
}) {
  const entries = Object.entries(metadata ?? {})
    .filter(([, value]) => !isEmptyValue(value))
    .sort(([a], [b]) => a.localeCompare(b));

  if (entries.length === 0) return <Muted>—</Muted>;

  const shown = entries.slice(0, MAX_METADATA_CHIPS);
  const hidden = entries.length - shown.length;

  return (
    <Stack direction="row" sx={{ flexWrap: "wrap", gap: 0.5 }}>
      {shown.map(([key, value]) => (
        <Chip
          key={key}
          size="small"
          variant="outlined"
          label={`${humanizeKey(key)}: ${formatCellValue(value)}`}
          sx={{ maxWidth: "100%" }}
        />
      ))}

      {hidden > 0 && (
        <Chip size="small" label={`+${hidden}`} />
      )}
    </Stack>
  );
}

function Muted({ children }: { children: string }) {
  return (
    <Box component="span" sx={{ color: "text.disabled" }}>
      {children}
    </Box>
  );
}
