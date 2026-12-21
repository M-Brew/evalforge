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
import { useParams, useRouter } from "next/navigation";

import { api } from "@/lib/api";
import {
  Dataset,
  DatasetVersion,
  Experiment,
} from "@/lib/types";

export default function NewExperimentPage() {
  const params = useParams();
  const router = useRouter();

  const projectId = params.projectId as string;

  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [versions, setVersions] =
    useState<DatasetVersion[]>([]);

  const [datasetId, setDatasetId] = useState("");
  const [versionId, setVersionId] = useState("");

  const [name, setName] = useState("");
  const [provider, setProvider] = useState("openai");
  const [model, setModel] = useState("gpt-4o-mini");

  const [prompt, setPrompt] = useState(
    `You are a helpful assistant.

Context:
{{ context }}

Question:
{{ question }}

Answer using only the provided context.`
  );

  const [temperature, setTemperature] = useState("0");

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    api
      .get<Dataset[]>(
        `/datasets?project_id=${projectId}`
      )
      .then(setDatasets)
      .catch((err) => setError(err.message));
  }, [projectId]);

  useEffect(() => {
    if (!datasetId) {
      setVersions([]);
      setVersionId("");
      return;
    }

    api
      .get<DatasetVersion[]>(
        `/datasets/${datasetId}/versions`
      )
      .then((data) => {
        setVersions(data);
        setVersionId("");
      })
      .catch((err) => setError(err.message));
  }, [datasetId]);

  async function submit() {
    try {
      setSubmitting(true);
      setError(null);

      const experiment = await api.post<Experiment>(
        "/experiments",
        {
          project_id: projectId,
          dataset_version_id: versionId,
          name: name.trim(),
          model_provider: provider,
          model_name: model.trim(),
          prompt_template: prompt,
          model_parameters: {
            temperature: Number(temperature),
          },
          evaluators: [
            { name: "exact_match" },
            { name: "semantic_similarity" },
          ],
        }
      );

      await api.post(
        `/experiments/${experiment.id}/run`
      );

      router.push(`/experiments/${experiment.id}`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create experiment"
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h4" sx={{ fontWeight: 700 }}>
          New experiment
        </Typography>

        <Typography color="text.secondary">
          Configure a model evaluation run.
        </Typography>
      </Box>

      {error && <Alert severity="error">{error}</Alert>}

      <Card>
        <CardContent>
          <Stack spacing={3}>
            <TextField
              label="Experiment name"
              value={name}
              onChange={(event) =>
                setName(event.target.value)
              }
              fullWidth
            />

            <FormControl fullWidth>
              <InputLabel>Dataset</InputLabel>

              <Select
                label="Dataset"
                value={datasetId}
                onChange={(event) =>
                  setDatasetId(event.target.value)
                }
              >
                {datasets.map((dataset) => (
                  <MenuItem
                    key={dataset.id}
                    value={dataset.id}
                  >
                    {dataset.name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <FormControl fullWidth>
              <InputLabel>Dataset version</InputLabel>

              <Select
                label="Dataset version"
                value={versionId}
                onChange={(event) =>
                  setVersionId(event.target.value)
                }
              >
                {versions.map((version) => (
                  <MenuItem
                    key={version.id}
                    value={version.id}
                  >
                    Version {version.version}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <FormControl fullWidth>
              <InputLabel>Provider</InputLabel>

              <Select
                label="Provider"
                value={provider}
                onChange={(event) =>
                  setProvider(event.target.value)
                }
              >
                <MenuItem value="openai">OpenAI</MenuItem>
                <MenuItem value="anthropic">
                  Anthropic
                </MenuItem>
                <MenuItem value="ollama">Ollama</MenuItem>
              </Select>
            </FormControl>

            <TextField
              label="Model"
              value={model}
              onChange={(event) =>
                setModel(event.target.value)
              }
              fullWidth
              helperText="Enter a model identifier supported by your configured provider."
            />

            <TextField
              label="Temperature"
              type="number"
              value={temperature}
              onChange={(event) =>
                setTemperature(event.target.value)
              }
              slotProps={{
                htmlInput: {
                  min: 0,
                  max: 2,
                  step: 0.1,
                }
              }}
              fullWidth
            />

            <TextField
              label="Prompt template"
              value={prompt}
              onChange={(event) =>
                setPrompt(event.target.value)
              }
              multiline
              minRows={10}
              fullWidth
            />

            <Alert severity="info">
              The prompt can use fields from each example's
              input object, such as {"{{ question }}"} and
              {"{{ context }}"}. Reference answers and
              reference contexts are evaluation data and
              are not automatically exposed to the model.
            </Alert>

            <Button
              variant="contained"
              onClick={submit}
              disabled={
                submitting ||
                !name.trim() ||
                !versionId ||
                !model.trim()
              }
            >
              {submitting
                ? "Creating experiment..."
                : "Create and run experiment"}
            </Button>
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  );
}