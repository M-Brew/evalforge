"use client";

import {
  Alert,
  Box,
  Card,
  CardContent,
  Stack,
  Typography,
} from "@mui/material";

import { GridPaginationModel } from "@mui/x-data-grid";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import DeleteButton from "@/components/common/DeleteButton";
import FileUpload from "@/components/common/FileUpload";
import DatasetExamplesGrid from "@/components/datasets/DatasetExamplesGrid";
import { api } from "@/lib/api";
import {
  Dataset,
  DatasetExample,
  DatasetVersion,
  Paginated,
} from "@/lib/types";

// The API pages examples (at most 200 per page); the grid fetches
// one page at a time instead of loading a whole version.
const PAGE_SIZE_OPTIONS = [10, 25, 50, 100];
const DEFAULT_PAGE_SIZE = 25;

export default function DatasetDetailPage() {
  const params = useParams();
  const router = useRouter();

  const projectId = params.projectId as string;
  const datasetId = params.datasetId as string;

  const [dataset, setDataset] = useState<Dataset | null>(null);

  useEffect(() => {
    api
      .get<Dataset>(`/datasets/${datasetId}`)
      .then(setDataset)
      .catch(() => undefined);
  }, [datasetId]);

  const [versions, setVersions] =
    useState<DatasetVersion[]>([]);

  const [selectedVersion, setSelectedVersion] =
    useState<DatasetVersion | null>(null);

  const [examples, setExamples] =
    useState<DatasetExample[]>([]);

  const [exampleCount, setExampleCount] = useState(0);

  // The grid's page is 0-based; the API's is 1-based.
  const [paginationModel, setPaginationModel] =
    useState<GridPaginationModel>({
      page: 0,
      pageSize: DEFAULT_PAGE_SIZE,
    });

  // Identifies the page of examples the grid should show; the
  // grid is loading until a request for that page has finished.
  const examplesKey = selectedVersion
    ? `${selectedVersion.id}:${paginationModel.page}:${paginationModel.pageSize}`
    : null;

  const [loadedExamplesKey, setLoadedExamplesKey] =
    useState<string | null>(null);

  const loadingExamples =
    examplesKey !== null && examplesKey !== loadedExamplesKey;

  const [error, setError] = useState<string | null>(null);

  async function loadVersions() {
    const data = await api.get<DatasetVersion[]>(
      `/datasets/${datasetId}/versions`
    );

    setVersions(data);

    if (data.length > 0) {
      selectVersion(data[0]);
    }
  }

  function selectVersion(version: DatasetVersion) {
    setSelectedVersion(version);

    // Start each version on its first page.
    setPaginationModel((model) => ({ ...model, page: 0 }));
  }

  useEffect(() => {
    loadVersions().catch((err) =>
      setError(err.message)
    );
  }, [datasetId]);

  useEffect(() => {
    if (!selectedVersion) return;

    // Ignore a response that arrives after the user has moved
    // to another page or version.
    let current = true;

    const query = new URLSearchParams({
      page: String(paginationModel.page + 1),
      page_size: String(paginationModel.pageSize),
    });

    api
      .get<Paginated<DatasetExample>>(
        `/datasets/${datasetId}/versions/${selectedVersion.id}/examples?${query}`
      )
      .then((data) => {
        if (!current) return;

        setExamples(data.items);
        setExampleCount(data.pagination.total);
      })
      .catch((err) => {
        if (current) setError(err.message);
      })
      .finally(() => {
        if (current) setLoadedExamplesKey(examplesKey);
      });

    return () => {
      current = false;
    };
  }, [datasetId, selectedVersion, paginationModel, examplesKey]);

  async function uploadDataset(file: File) {
    const formData = new FormData();
    formData.append("file", file);

    await api.upload(
      `/datasets/${datasetId}/versions/import`,
      formData
    );

    await loadVersions();
  }

  return (
    <Stack spacing={3}>
      <Stack
        direction="row"
        spacing={2}
        sx={{ justifyContent: "space-between", alignItems: "flex-start" }}
      >
        <Box>
          <Typography variant="h4" sx={{ fontWeight: 700 }}>
            {dataset?.name ?? "Dataset versions"}
          </Typography>

          <Typography color="text.secondary">
            Dataset ID: {datasetId}
          </Typography>
        </Box>

        <DeleteButton
          noun="dataset"
          name={dataset?.name ?? "this dataset"}
          path={`/datasets/${datasetId}`}
          consequence="All its versions and examples are deleted too. A dataset that experiments use cannot be deleted. This cannot be undone."
          onDeleted={() => router.push(`/projects/${projectId}/datasets`)}
        />
      </Stack>

      {error && <Alert severity="error">{error}</Alert>}

      <Card>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2 }}>
            Import a new version
          </Typography>

          <FileUpload onUpload={uploadDataset} />
        </CardContent>
      </Card>

      <Box>
        <Typography variant="h6" sx={{ mb: 2 }}>
          Available versions
        </Typography>

        <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
          {versions.map((version) => (
            <Card
              key={version.id}
              onClick={() => selectVersion(version)}
              sx={{
                cursor: "pointer",
                border:
                  selectedVersion?.id === version.id
                    ? 2
                    : 1,
                borderColor:
                  selectedVersion?.id === version.id
                    ? "primary.main"
                    : "divider",
              }}
            >
              <CardContent>
                <Typography sx={{ fontWeight: 600 }}>
                  Version {version.version}
                </Typography>

                <Typography
                  variant="caption"
                  color="text.secondary"
                >
                  {version.example_count ?? "—"} examples
                </Typography>
              </CardContent>
            </Card>
          ))}
        </Stack>
      </Box>

      <Box>
        <Typography variant="h6">
          Examples
          {selectedVersion
            ? ` — Version ${selectedVersion.version}`
            : ""}
        </Typography>

        <Typography
          variant="body2"
          color="text.secondary"
          sx={{ mb: 2 }}
        >
          Select an example to see it in full.
        </Typography>

        <DatasetExamplesGrid
          rows={examples}
          rowCount={exampleCount}
          loading={loadingExamples}
          paginationModel={paginationModel}
          onPaginationModelChange={setPaginationModel}
          pageSizeOptions={PAGE_SIZE_OPTIONS}
        />
      </Box>
    </Stack>
  );
}