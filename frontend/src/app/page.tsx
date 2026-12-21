"use client";

import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Grid,
  Stack,
  Typography,
} from "@mui/material";

import Link from "next/link";
import { useEffect, useState } from "react";

import MetricCard from "@/components/dashboard/MetricCard";
import { api } from "@/lib/api";
import { Project, Experiment } from "@/lib/types";

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [experiments, setExperiments] =
    useState<Experiment[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadDashboard() {
      try {
        setLoading(true);
        setError(null);

        const projectData = await api.get<Project[]>(
          "/projects"
        );

        setProjects(projectData);

        const experimentResponses = await Promise.all(
          projectData.map((project) =>
            api.get<Experiment[]>(
              `/experiments?project_id=${project.id}`
            )
          )
        );

        setExperiments(
          experimentResponses.flat()
        );
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Unable to load dashboard"
        );
      } finally {
        setLoading(false);
      }
    }

    loadDashboard();
  }, []);

  if (loading) {
    return <CircularProgress />;
  }

  if (error) {
    return <Alert severity="error">{error}</Alert>;
  }

  const completed = experiments.filter(
    (item) => item.status === "completed"
  ).length;

  const running = experiments.filter(
    (item) =>
      item.status === "running" ||
      item.status === "queued"
  ).length;

  return (
    <Stack spacing={4}>
      <Box>
        <Typography variant="h4" sx={{ fontWeight: 700 }}>
          Overview
        </Typography>

        <Typography color="text.secondary">
          Monitor your LLM evaluation projects.
        </Typography>
      </Box>

      <Grid container spacing={2}>
        <Grid size={{ xs: 12, md: 4 }}>
          <MetricCard
            label="Projects"
            value={projects.length}
          />
        </Grid>

        <Grid size={{ xs: 12, md: 4 }}>
          <MetricCard
            label="Experiments"
            value={experiments.length}
          />
        </Grid>

        <Grid size={{ xs: 12, md: 4 }}>
          <MetricCard
            label="Completed experiments"
            value={completed}
            description={`${running} currently queued or running`}
          />
        </Grid>
      </Grid>

      <Box>
        <Stack
          direction="row"
          sx={{ mb: 2, justifyContent: "space-between", alignItems: "center" }}
        >
          <Typography variant="h6">
            Recent experiments
          </Typography>

          <Button
            component={Link}
            href="/projects"
            variant="outlined"
          >
            View projects
          </Button>
        </Stack>

        {experiments.length === 0 ? (
          <Alert severity="info">
            No experiments have been created yet.
          </Alert>
        ) : (
          <Stack spacing={1}>
            {experiments
              .slice()
              .sort(
                (a, b) =>
                  new Date(b.created_at).getTime() -
                  new Date(a.created_at).getTime()
              )
              .slice(0, 8)
              .map((experiment) => (
                <Box
                  key={experiment.id}
                  sx={{
                    p: 2,
                    border: 1,
                    borderColor: "divider",
                    borderRadius: 2,
                  }}
                >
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
              ))}
          </Stack>
        )}
      </Box>
    </Stack>
  );
}