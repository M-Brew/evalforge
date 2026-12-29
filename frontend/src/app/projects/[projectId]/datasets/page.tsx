"use client";

import {
  Alert,
  Button,
  Card,
  CardContent,
  Stack,
  TextField,
  Typography,
} from "@mui/material";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import DeleteButton from "@/components/common/DeleteButton";
import { api } from "@/lib/api";
import { Dataset } from "@/lib/types";

export default function DatasetsPage() {
  const params = useParams();
  const projectId = params.projectId as string;

  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function loadDatasets() {
    const data = await api.get<Dataset[]>(
      `/datasets?project_id=${projectId}`
    );

    setDatasets(data);
  }

  useEffect(() => {
    loadDatasets().catch((err) =>
      setError(err.message)
    );
  }, [projectId]);

  async function createDataset() {
    try {
      setError(null);

      await api.post("/datasets", {
        project_id: projectId,
        name,
        description,
      });

      setName("");
      setDescription("");

      await loadDatasets();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create dataset"
      );
    }
  }

  return (
    <Stack spacing={3}>
      <Typography variant="h4" sx={{ fontWeight: 700 }}>
        Datasets
      </Typography>

      {error && <Alert severity="error">{error}</Alert>}

      <Card>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2 }}>
            Create dataset
          </Typography>

          <Stack spacing={2}>
            <TextField
              label="Dataset name"
              value={name}
              onChange={(event) =>
                setName(event.target.value)
              }
              fullWidth
            />

            <TextField
              label="Description"
              value={description}
              onChange={(event) =>
                setDescription(event.target.value)
              }
              fullWidth
            />

            <Button
              variant="contained"
              disabled={!name.trim()}
              onClick={createDataset}
            >
              Create dataset
            </Button>
          </Stack>
        </CardContent>
      </Card>

      <Stack spacing={2}>
        {datasets.map((dataset) => (
          <Card key={dataset.id}>
            <CardContent>
              <Stack
                direction="row"
                sx={{ justifyContent: "space-between", alignItems: "center" }}
              >
                <Typography sx={{ fontWeight: 600 }}>
                  {dataset.name}
                </Typography>

                <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                  <Button
                    component={Link}
                    href={`/projects/${projectId}/datasets/${dataset.id}`}
                  >
                    Open
                  </Button>

                  <DeleteButton
                    variant="icon"
                    noun="dataset"
                    name={dataset.name}
                    path={`/datasets/${dataset.id}`}
                    consequence="Its versions and examples are deleted too. A dataset that experiments use cannot be deleted. This cannot be undone."
                    onDeleted={() =>
                      loadDatasets().catch((err) => setError(err.message))
                    }
                  />
                </Stack>
              </Stack>
            </CardContent>
          </Card>
        ))}
      </Stack>
    </Stack>
  );
}