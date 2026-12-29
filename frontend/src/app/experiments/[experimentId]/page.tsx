"use client";

import {
  Alert,
  Box,
  Breadcrumbs,
  Card,
  CardContent,
  Chip,
  Link as MuiLink,
  Stack,
  Typography,
} from "@mui/material";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import DeleteButton from "@/components/common/DeleteButton";
import PageLoading from "@/components/common/PageLoading";
import ExperimentConfiguration from "@/components/experiments/ExperimentConfiguration";
import ExperimentResultsTable from "@/components/experiments/ExperimentResultsTable";
import ExperimentStatus from "@/components/experiments/ExperimentStatus";
import ExperimentSummaryCards from "@/components/experiments/ExperimentSummaryCards";
import {
  evaluatorNames,
  formatDuration,
  summarizeResults,
} from "@/components/experiments/experimentMetrics";
import { useExperimentProgress } from "@/hooks/useExperimentProgress";

import { api } from "@/lib/api";
import {
  Dataset,
  DatasetVersion,
  Experiment,
  ExperimentResultDetail,
  ExperimentStatus as Status,
  Project,
} from "@/lib/types";
import { experimentDeleteBlocker } from "@/lib/deletion";
import { targetLabel } from "@/lib/experimentTarget";

const statusColors = {
  pending: "default",
  queued: "info",
  running: "warning",
  completed: "success",
  completed_with_errors: "warning",
  failed: "error",
} as const;

const TERMINAL: Status[] = ["completed", "completed_with_errors", "failed"];

type DatasetInfo = { dataset: Dataset; version: DatasetVersion };

export default function ExperimentDetailPage() {
  const params = useParams();
  const router = useRouter();
  const experimentId = params.experimentId as string;

  const [experiment, setExperiment] = useState<Experiment | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [datasetInfo, setDatasetInfo] = useState<DatasetInfo | null>(null);

  const [results, setResults] = useState<ExperimentResultDetail[]>([]);
  const [resultsLoading, setResultsLoading] = useState(true);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const { progress, error: progressError } =
    useExperimentProgress(experimentId);

  const status = progress?.status ?? experiment?.status;
  const processed = progress?.processed_examples;

  // The experiment itself: name, configuration, timestamps.
  // Reloaded when the status changes so completed_at appears.
  useEffect(() => {
    let active = true;

    api
      .get<Experiment>(`/experiments/${experimentId}`)
      .then((data) => {
        if (active) setExperiment(data);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Unable to load experiment"
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [experimentId, status]);

  // Results, refreshed as the run processes more examples.
  useEffect(() => {
    let active = true;

    api
      .get<ExperimentResultDetail[]>(
        `/experiments/${experimentId}/results/detailed`
      )
      .then((data) => {
        if (active) setResults(data);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Unable to load results"
          );
        }
      })
      .finally(() => {
        if (active) setResultsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [experimentId, processed, status]);

  // Context for the header. Best effort: the page still works
  // without it. There is no endpoint for a version by ID, so the
  // project's datasets are searched for it.
  const projectId = experiment?.project_id;
  const versionId = experiment?.dataset_version_id;

  useEffect(() => {
    if (!projectId || !versionId) return;
    let active = true;

    api
      .get<Project>(`/projects/${projectId}`)
      .then((data) => active && setProject(data))
      .catch(() => undefined);

    (async () => {
      try {
        const datasets = await api.get<Dataset[]>(
          `/datasets?project_id=${projectId}`
        );
        for (const dataset of datasets) {
          const versions = await api.get<DatasetVersion[]>(
            `/datasets/${dataset.id}/versions`
          );
          const version = versions.find((v) => v.id === versionId);
          if (version) {
            if (active) setDatasetInfo({ dataset, version });
            return;
          }
        }
      } catch {
        // Leave the dataset unnamed.
      }
    })();

    return () => {
      active = false;
    };
  }, [projectId, versionId]);

  const evaluators = useMemo(
    () =>
      evaluatorNames(
        (experiment?.evaluator_config?.evaluators ?? []).map((e) => e.name),
        results
      ),
    [experiment, results]
  );

  const summary = useMemo(
    () => summarizeResults(results, evaluators),
    [results, evaluators]
  );

  if (loading) {
    return <PageLoading label="Loading experiment..." />;
  }

  if (!experiment) {
    return <Alert severity="error">{error ?? "Experiment not found"}</Alert>;
  }

  const currentStatus = status ?? experiment.status;
  const running = !TERMINAL.includes(currentStatus);
  const duration = formatDuration(
    experiment.started_at,
    experiment.completed_at
  );

  // When every example errored, the cause is usually the same
  // (bad API key, unknown model), so show the first one up front.
  const firstError = results.find((r) => r.error)?.error;
  const allErrored =
    results.length > 0 && results.every((r) => r.status === "failed");

  const datasetLabel = datasetInfo ? (
    <MuiLink
      component={Link}
      href={`/projects/${experiment.project_id}/datasets/${datasetInfo.dataset.id}`}
    >
      {datasetInfo.dataset.name} (version {datasetInfo.version.version})
    </MuiLink>
  ) : (
    <code>{experiment.dataset_version_id}</code>
  );

  return (
    <Stack spacing={3}>
      <Box>
        <Breadcrumbs sx={{ mb: 1 }}>
          <MuiLink component={Link} href="/projects" underline="hover" color="inherit">
            Projects
          </MuiLink>
          <MuiLink
            component={Link}
            href={`/projects/${experiment.project_id}`}
            underline="hover"
            color="inherit"
          >
            {project?.name ?? "Project"}
          </MuiLink>
          <Typography color="text.primary">{experiment.name}</Typography>
        </Breadcrumbs>

        <Stack
          direction="row"
          spacing={2}
          sx={{ alignItems: "center", flexWrap: "wrap" }}
        >
          <Typography variant="h4" sx={{ fontWeight: 700 }}>
            {experiment.name}
          </Typography>
          <Chip
            label={currentStatus.replaceAll("_", " ")}
            color={statusColors[currentStatus]}
          />
          <Box sx={{ flexGrow: 1 }} />
          <DeleteButton
            noun="experiment"
            name={experiment.name}
            path={`/experiments/${experiment.id}`}
            consequence="Its results and evaluations are deleted too. This cannot be undone."
            blockedReason={experimentDeleteBlocker(currentStatus)}
            onDeleted={() => router.push(`/projects/${experiment.project_id}`)}
          />
        </Stack>

        <Typography color="text.secondary" sx={{ mt: 0.5 }}>
          {targetLabel(experiment)} ·{" "}
          {experiment.total_examples} examples ·{" "}
          {datasetInfo
            ? `${datasetInfo.dataset.name} (version ${datasetInfo.version.version}) · `
            : ""}
          {duration
            ? `ran in ${duration}, ${new Date(
                experiment.completed_at as string
              ).toLocaleString()}`
            : `created ${new Date(experiment.created_at).toLocaleString()}`}
        </Typography>
      </Box>

      {error && <Alert severity="error">{error}</Alert>}

      {progressError && (
        <Alert severity="warning">
          Progress could not be refreshed: {progressError}
        </Alert>
      )}

      {allErrored && firstError && (
        <Alert severity="error">
          Every example failed. First error: {firstError}
        </Alert>
      )}

      {running && progress && (
        <Card>
          <CardContent>
            <ExperimentStatus progress={progress} />
          </CardContent>
        </Card>
      )}

      {results.length > 0 && <ExperimentSummaryCards summary={summary} />}

      <Box component="section" aria-labelledby="results-heading">
        <Typography id="results-heading" variant="h6" sx={{ mb: 1 }}>
          Results
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Select a row for the full input, output and evaluator
          explanations.
        </Typography>
        <ExperimentResultsTable
          results={results}
          evaluators={evaluators}
          loading={resultsLoading}
        />
      </Box>

      <Box component="section" aria-labelledby="config-heading">
        <Typography id="config-heading" variant="h6" sx={{ mb: 2 }}>
          Configuration
        </Typography>
        <ExperimentConfiguration
          experiment={experiment}
          datasetLabel={datasetLabel}
        />
      </Box>
    </Stack>
  );
}
