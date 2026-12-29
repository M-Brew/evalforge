"use client";

import {
  Alert,
  Box,
  Button,
  Card,
  Grid,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";

import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutlineOutlined";
import FolderOutlinedIcon from "@mui/icons-material/FolderOutlined";
import ScienceOutlinedIcon from "@mui/icons-material/ScienceOutlined";

import Link from "next/link";
import { useEffect, useState } from "react";

import { fontMono, tokens } from "@/app/theme";
import PageLoading from "@/components/common/PageLoading";
import StatusBadge from "@/components/common/StatusBadge";
import MetricCard from "@/components/dashboard/MetricCard";
import { experimentStatusTone } from "@/components/experiments/experimentStatusTone";
import { api } from "@/lib/api";
import { Project, Experiment } from "@/lib/types";
import { targetLabel } from "@/lib/experimentTarget";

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
    return <PageLoading label="Loading overview..." />;
  }

  if (error) {
    return <Alert severity="error">{error}</Alert>;
  }

  const completed = experiments.filter(
    (item) => item.status === "completed"
  ).length;

  const failed = experiments.filter(
    (item) => item.status === "failed"
  ).length;

  const running = experiments.filter(
    (item) =>
      item.status === "running" ||
      item.status === "queued"
  ).length;

  return (
    <Stack spacing={4}>
      <Box>
        <Typography variant="h4" component="h1">
          Overview
        </Typography>

        <Typography color="text.secondary" sx={{ mt: 0.5 }}>
          Monitor your LLM evaluation projects.
        </Typography>
      </Box>

      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 4 }}>
          <MetricCard
            label="Projects"
            value={projects.length}
            icon={<FolderOutlinedIcon />}
            description="Owned by you"
          />
        </Grid>

        <Grid size={{ xs: 12, md: 4 }}>
          <MetricCard
            label="Experiments"
            value={experiments.length}
            icon={<ScienceOutlinedIcon />}
            description={`${failed} failed`}
          />
        </Grid>

        <Grid size={{ xs: 12, md: 4 }}>
          <MetricCard
            label="Completed experiments"
            value={completed}
            icon={<CheckCircleOutlineIcon />}
            description={`${running} currently queued or running`}
          />
        </Grid>
      </Grid>

      <Card sx={{ overflow: "hidden" }}>
        <Stack
          direction="row"
          sx={{
            px: 3,
            py: 2,
            justifyContent: "space-between",
            alignItems: "center",
            borderBottom: `1px solid ${tokens.border}`,
            bgcolor: "rgba(239,239,240,0.4)",
          }}
        >
          <Typography variant="h6" component="h2">
            Recent experiments
          </Typography>

          <Button
            component={Link}
            href="/projects"
            variant="outlined"
            size="small"
          >
            View projects
          </Button>
        </Stack>

        {experiments.length === 0 ? (
          <Box sx={{ p: 4, textAlign: "center" }}>
            <Typography sx={{ fontWeight: 600 }}>
              No experiments yet
            </Typography>
            <Typography color="text.secondary" sx={{ mt: 0.5 }}>
              Create a project and import a dataset to run your first
              evaluation.
            </Typography>
          </Box>
        ) : (
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Experiment</TableCell>
                <TableCell>Model</TableCell>
                <TableCell>Status</TableCell>
                <TableCell align="right">Created</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {experiments
                .slice()
                .sort(
                  (a, b) =>
                    new Date(b.created_at).getTime() -
                    new Date(a.created_at).getTime()
                )
                .slice(0, 8)
                .map((experiment) => (
                  <TableRow key={experiment.id} hover>
                    <TableCell>
                      <Box
                        component={Link}
                        href={`/experiments/${experiment.id}`}
                        sx={{
                          fontWeight: 600,
                          "&:hover": { color: tokens.primary },
                        }}
                      >
                        {experiment.name}
                      </Box>
                    </TableCell>
                    <TableCell
                      sx={{
                        fontFamily: fontMono,
                        fontSize: "0.75rem",
                        color: "text.secondary",
                      }}
                    >
                      {targetLabel(experiment)}
                    </TableCell>
                    <TableCell>
                      <StatusBadge
                        label={experiment.status.replaceAll("_", " ")}
                        tone={experimentStatusTone[experiment.status]}
                      />
                    </TableCell>
                    <TableCell
                      align="right"
                      sx={{
                        fontFamily: fontMono,
                        fontSize: "0.75rem",
                        color: "text.secondary",
                        fontVariantNumeric: "tabular-nums",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {new Date(experiment.created_at).toLocaleDateString()}
                    </TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
        )}
      </Card>
    </Stack>
  );
}