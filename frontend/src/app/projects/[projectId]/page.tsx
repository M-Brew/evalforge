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
import { useParams, useRouter } from "next/navigation";

import DeleteButton from "@/components/common/DeleteButton";
import { api } from "@/lib/api";
import {
  experimentDeleteBlocker,
  projectDeleteBlocker,
} from "@/lib/deletion";
import { Dataset, Experiment } from "@/lib/types";
import { targetLabel } from "@/lib/experimentTarget";

export default function ProjectDetailPage() {
  const params = useParams();
  const router = useRouter();
  const projectId = params.projectId as string;

  const [loaded, setLoaded] = useState(false);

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
        setLoaded(true);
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

      <Stack direction="row" spacing={2} sx={{ flexWrap: "wrap" }}>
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

        <Box sx={{ flexGrow: 1 }} />

        <DeleteButton
          noun="project"
          name="this project"
          path={`/projects/${projectId}`}
          blockedReason={
            loaded
              ? projectDeleteBlocker(datasets.length, experiments.length)
              : "Loading the project..."
          }
          onDeleted={() => router.push("/projects")}
        />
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

                <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                  <Button
                    component={Link}
                    href={`/projects/${projectId}/datasets/${dataset.id}`}
                  >
                    View versions
                  </Button>

                  <DeleteButton
                    variant="icon"
                    noun="dataset"
                    name={dataset.name}
                    path={`/datasets/${dataset.id}`}
                    consequence="Its versions and examples are deleted too. A dataset that experiments use cannot be deleted. This cannot be undone."
                    onDeleted={() =>
                      setDatasets((current) =>
                        current.filter((item) => item.id !== dataset.id)
                      )
                    }
                  />
                </Stack>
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
                    {targetLabel(experiment)} · {experiment.status}
                  </Typography>
                </Box>

                <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                  <Button
                    component={Link}
                    href={`/experiments/${experiment.id}`}
                  >
                    Inspect
                  </Button>

                  <DeleteButton
                    variant="icon"
                    noun="experiment"
                    name={experiment.name}
                    path={`/experiments/${experiment.id}`}
                    consequence="Its results and evaluations are deleted too. This cannot be undone."
                    blockedReason={experimentDeleteBlocker(experiment.status)}
                    onDeleted={() =>
                      setExperiments((current) =>
                        current.filter((item) => item.id !== experiment.id)
                      )
                    }
                  />
                </Stack>
              </Stack>
            </CardContent>
          </Card>
        ))}
      </Box>
    </Stack>
  );
}