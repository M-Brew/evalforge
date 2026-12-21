"use client";

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from "@mui/material";

import { useEffect, useState } from "react";

import ExperimentPicker from "@/components/comparisons/ExperimentPicker";
import ComparisonResults from "@/components/comparisons/ComparisonResults";
import { api } from "@/lib/api";
import {
  ComparisonRequest,
  Experiment,
  ExperimentComparison,
  Project,
} from "@/lib/types";

export default function ComparisonsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");

  const [experiments, setExperiments] = useState<Experiment[]>([]);
  // The project whose experiments are in `experiments`, so the
  // pickers show as loading until the selected project's arrive.
  const [loadedProjectId, setLoadedProjectId] = useState("");

  const [baseline, setBaseline] = useState<Experiment | null>(null);
  const [candidate, setCandidate] = useState<Experiment | null>(null);

  const [scoreThreshold, setScoreThreshold] =
    useState("0.05");

  const [latencyThreshold, setLatencyThreshold] =
    useState("20");

  const [costThreshold, setCostThreshold] =
    useState("20");

  const [comparison, setComparison] =
    useState<ExperimentComparison | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;

    api
      .get<Project[]>("/projects?limit=100")
      .then((data) => {
        if (!active) return;
        setProjects(data);
        // Nothing to choose between with a single project.
        if (data.length === 1) setProjectId(data[0].id);
      })
      .catch((err) => {
        if (active) setError(err.message);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!projectId) return;
    let active = true;

    api
      .get<Experiment[]>(`/experiments?project_id=${projectId}`)
      .then((data) => {
        if (!active) return;
        setExperiments(data);
        setLoadedProjectId(projectId);
      })
      .catch((err) => {
        if (active) setError(err.message);
      });

    return () => {
      active = false;
    };
  }, [projectId]);

  const experimentsLoading =
    projectId !== "" && loadedProjectId !== projectId;
  const projectExperiments = experimentsLoading ? [] : experiments;

  // The API only compares experiments on the same dataset version.
  const candidateOptions = baseline
    ? projectExperiments.filter(
        (experiment) =>
          experiment.id !== baseline.id &&
          experiment.dataset_version_id === baseline.dataset_version_id
      )
    : [];

  function selectProject(id: string) {
    setProjectId(id);
    setBaseline(null);
    setCandidate(null);
    setComparison(null);
  }

  function selectBaseline(experiment: Experiment | null) {
    setBaseline(experiment);
    setComparison(null);

    // Keep the candidate only if it is still comparable.
    if (
      !experiment ||
      candidate?.id === experiment.id ||
      candidate?.dataset_version_id !== experiment.dataset_version_id
    ) {
      setCandidate(null);
    }
  }

  async function compare() {
    try {
      setLoading(true);
      setError(null);
      setComparison(null);

      if (!baseline || !candidate) return;

      const request: ComparisonRequest = {
        baseline_experiment_id: baseline.id,
        candidate_experiment_id: candidate.id,
        score_regression_threshold:
          Number(scoreThreshold),
        latency_regression_threshold_percentage:
          Number(latencyThreshold),
        cost_regression_threshold_percentage:
          Number(costThreshold),
      };

      const result = await api.post<ExperimentComparison>(
        "/experiments/comparisons",
        request
      );

      setComparison(result);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Comparison failed"
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h4" sx={{ fontWeight: 700 }}>
          Experiment comparisons
        </Typography>

        <Typography color="text.secondary">
          Compare a candidate experiment against a baseline.
        </Typography>
      </Box>

      {error && <Alert severity="error">{error}</Alert>}

      <Card>
        <CardContent>
          <Stack spacing={2}>
            <FormControl fullWidth>
              <InputLabel id="comparison-project-label">
                Project
              </InputLabel>
              <Select
                labelId="comparison-project-label"
                label="Project"
                value={projectId}
                onChange={(event) =>
                  selectProject(event.target.value)
                }
              >
                {projects.map((project) => (
                  <MenuItem key={project.id} value={project.id}>
                    {project.name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <ExperimentPicker
              label="Baseline experiment"
              options={projectExperiments}
              value={baseline}
              onChange={selectBaseline}
              disabled={!projectId}
              loading={experimentsLoading}
              helperText={
                projectId
                  ? "Only completed experiments can be compared."
                  : "Choose a project first."
              }
              noOptionsText="This project has no experiments yet."
            />

            <ExperimentPicker
              label="Candidate experiment"
              options={candidateOptions}
              value={candidate}
              onChange={(experiment) => {
                setCandidate(experiment);
                setComparison(null);
              }}
              disabled={!baseline}
              helperText={
                baseline
                  ? "Experiments on the same dataset version as the baseline."
                  : "Choose a baseline first."
              }
              noOptionsText="No other experiment uses the baseline's dataset version."
            />

            <Typography variant="subtitle2">
              Regression thresholds
            </Typography>

            <TextField
              label="Score regression threshold"
              type="number"
              value={scoreThreshold}
              onChange={(event) =>
                setScoreThreshold(event.target.value)
              }
              helperText="For example, 0.05 means a score decrease of 0.05."
            />

            <TextField
              label="Latency regression threshold (%)"
              type="number"
              value={latencyThreshold}
              onChange={(event) =>
                setLatencyThreshold(event.target.value)
              }
            />

            <TextField
              label="Cost regression threshold (%)"
              type="number"
              value={costThreshold}
              onChange={(event) =>
                setCostThreshold(event.target.value)
              }
            />

            <Button
              variant="contained"
              onClick={compare}
              disabled={loading || !baseline || !candidate}
            >
              {loading ? "Comparing..." : "Compare experiments"}
            </Button>
          </Stack>
        </CardContent>
      </Card>

      {comparison && baseline && candidate && (
        <ComparisonResults
          comparison={comparison}
          baselineName={baseline.name}
          candidateName={candidate.name}
        />
      )}
    </Stack>
  );
}
