"use client";

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Stack,
  Typography,
} from "@mui/material";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import { Dataset, Experiment } from "@/lib/types";

export default function ProjectDetailPage() {
  const params = useParams();
  const projectId = params.projectId as string;

  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [experiments, setExperiments] =
    useState<Experiment[]>([]);

  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const [datasetData, experimentData] =
          await Promise.all([
            api.get<Dataset[]>(
              `/datasets?project_id=${projectId}`
            ),
            api.get<Experiment[]>(
              `/experiments?project_id=${projectId}`
            ),
          ]);

        setDatasets(datasetData);
        setExperiments(experimentData);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Unable to load project"
        );
      }
    }

    load();
  }, [projectId]);

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h4" sx={{ fontWeight: 700 }}>
          Project workspace
        </Typography>

        <Typography color="text.secondary">
          Project ID: {projectId}
        </Typography>
      </Box>

      {error && <Alert severity="error">{error}</Alert>}

      <Stack direction="row" spacing={2}>
        <Button
          component={Link}
          href={`/projects/${projectId}/datasets`}
          variant="contained"
        >
          Manage datasets
        </Button>

        <Button
          component={Link}
          href={`/projects/${projectId}/experiments/new`}
          variant="outlined"
        >
          New experiment
        </Button>
      </Stack>

      <Box>
        <Typography variant="h6" sx={{ mb: 2 }}>
          Datasets ({datasets.length})
        </Typography>

        {datasets.map((dataset) => (
          <Card key={dataset.id} sx={{ mb: 1 }}>
            <CardContent>
              <Stack
                direction="row"
                sx={{ justifyContent: "space-between", alignItems: "center" }}
              >
                <Typography sx={{ fontWeight: 600 }}>
                  {dataset.name}
                </Typography>

                <Button
                  component={Link}
                  href={`/projects/${projectId}/datasets/${dataset.id}`}
                >
                  View versions
                </Button>
              </Stack>
            </CardContent>
          </Card>
        ))}
      </Box>

      <Box>
        <Typography variant="h6" sx={{ mb: 2 }}>
          Experiments ({experiments.length})
        </Typography>

        {experiments.map((experiment) => (
          <Card key={experiment.id} sx={{ mb: 1 }}>
            <CardContent>
              <Stack
                direction="row"
                sx={{ justifyContent: "space-between", alignItems: "center" }}
              >
                <Box>
                  <Typography sx={{ fontWeight: 600 }}>
                    {experiment.name}
                  </Typography>

                  <Typography
                    variant="caption"
                    color="text.secondary"
                  >
                    {experiment.model_name} · {experiment.status}
                  </Typography>
                </Box>

                <Button
                  component={Link}
                  href={`/experiments/${experiment.id}`}
                >
                  Inspect
                </Button>
              </Stack>
            </CardContent>
          </Card>
        ))}
      </Box>
    </Stack>
  );
}