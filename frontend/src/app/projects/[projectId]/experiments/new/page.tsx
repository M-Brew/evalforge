"use client";

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";

import { ReactNode, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import EndpointFields from "@/components/experiments/new/EndpointFields";
import EvaluatorPicker from "@/components/experiments/new/EvaluatorPicker";
import { api } from "@/lib/api";
import {
  CreationErrors,
  DEFAULT_ENDPOINT,
  EndpointForm,
  ExperimentMode,
  MODES,
  OptionTexts,
  buildEvaluatorConfigs,
  buildTarget,
  defaultSelection,
  evaluatorsForMode,
  isEndpointMode,
  placeCreationError,
} from "@/lib/experimentForm";
import {
  Dataset,
  DatasetVersion,
  EvaluatorListing,
  Experiment,
} from "@/lib/types";

// Suggested model for each provider. Changing the provider swaps
// the model only while it is still one of these suggestions, so a
// model the user typed is never overwritten.
const DEFAULT_MODELS: Record<string, string> = {
  anthropic: "claude-opus-5-5",
  openai: "gpt-4o-mini",
  ollama: "llama3.2",
};

// Providers already default to a temperature of 1, so at 1 the
// parameter is left out of the request. Some models (Claude Opus
// 5.5 among them) support no other value; LiteLLM drops it for
// them rather than failing the call.
const PROVIDER_DEFAULT_TEMPERATURE = 1;

const NO_ERRORS: CreationErrors = {
  evaluators: {},
  prompt: null,
  general: null,
};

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
  const [mode, setMode] = useState<ExperimentMode>("generation");

  const [provider, setProvider] = useState("anthropic");
  const [model, setModel] = useState(DEFAULT_MODELS.anthropic);

  const [prompt, setPrompt] = useState(
    `You are a helpful assistant.

Context:
{{ context }}

Question:
{{ question }}

Answer using only the provided context.`
  );

  const [temperature, setTemperature] = useState(
    String(PROVIDER_DEFAULT_TEMPERATURE)
  );

  const [endpoint, setEndpoint] =
    useState<EndpointForm>(DEFAULT_ENDPOINT);

  const [listing, setListing] =
    useState<EvaluatorListing | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [optionTexts, setOptionTexts] = useState<OptionTexts>({});
  const [optionErrors, setOptionErrors] =
    useState<Record<string, string>>({});

  const [errors, setErrors] = useState<CreationErrors>(NO_ERRORS);
  const [submitting, setSubmitting] = useState(false);

  function setGeneralError(message: string) {
    setErrors({ ...NO_ERRORS, general: message });
  }

  useEffect(() => {
    api
      .get<Dataset[]>(
        `/datasets?project_id=${projectId}`
      )
      .then(setDatasets)
      .catch((err) => setGeneralError(err.message));
  }, [projectId]);

  useEffect(() => {
    api
      .get<EvaluatorListing>("/evaluators")
      .then((data) => {
        setListing(data);
        setSelected(defaultSelection(data.evaluators, "generation"));
      })
      .catch((err) => setGeneralError(err.message));
  }, []);

  useEffect(() => {
    if (!datasetId) {
      return;
    }

    api
      .get<DatasetVersion[]>(
        `/datasets/${datasetId}/versions`
      )
      .then(setVersions)
      .catch((err) => setGeneralError(err.message));
  }, [datasetId]);

  function changeDataset(next: string) {
    setDatasetId(next);
    setVersions([]);
    setVersionId("");
  }

  function changeProvider(next: string) {
    setProvider(next);

    if (Object.values(DEFAULT_MODELS).includes(model.trim())) {
      setModel(DEFAULT_MODELS[next] ?? "");
    }
  }

  function changeMode(next: ExperimentMode) {
    setMode(next);
    setErrors(NO_ERRORS);
    setOptionErrors({});

    if (listing) {
      setSelected(defaultSelection(listing.evaluators, next));
    }
  }

  function changeOption(evaluator: string, option: string, text: string) {
    setOptionTexts((current) => ({
      ...current,
      [evaluator]: { ...current[evaluator], [option]: text },
    }));
  }

  const catalogue = listing?.evaluators ?? [];

  // Evaluators carried over from another mode that this one
  // cannot use are dropped rather than sent.
  const usableSelection = selected.filter((name) =>
    evaluatorsForMode(catalogue, mode).some(
      (evaluator) => evaluator.name === name && evaluator.available
    )
  );

  async function submit() {
    setErrors(NO_ERRORS);

    const built = buildEvaluatorConfigs(
      catalogue,
      usableSelection,
      optionTexts,
      mode
    );

    setOptionErrors(built.errors);

    if (Object.keys(built.errors).length > 0) {
      setGeneralError("Some evaluator options are not valid.");
      return;
    }

    let runWith: Record<string, unknown>;

    if (mode === "generation") {
      runWith = {
        model_provider: provider,
        model_name: model.trim(),
        prompt_template: prompt,
        model_parameters:
          Number(temperature) === PROVIDER_DEFAULT_TEMPERATURE
            ? {}
            : { temperature: Number(temperature) },
      };
    } else {
      const target = buildTarget(endpoint, mode);

      if (!target.ok) {
        setGeneralError(target.error);
        return;
      }

      runWith = { target: target.target };
    }

    try {
      setSubmitting(true);

      const experiment = await api.post<Experiment>(
        "/experiments",
        {
          project_id: projectId,
          dataset_version_id: versionId,
          name: name.trim(),
          ...runWith,
          evaluators: built.evaluators,
        }
      );

      await api.post(
        `/experiments/${experiment.id}/run`
      );

      router.push(`/experiments/${experiment.id}`);
    } catch (err) {
      setErrors(
        placeCreationError(
          err instanceof Error
            ? err.message
            : "Unable to create experiment",
          catalogue.map((evaluator) => evaluator.name)
        )
      );
    } finally {
      setSubmitting(false);
    }
  }

  const canSubmit =
    !submitting &&
    Boolean(name.trim()) &&
    Boolean(versionId) &&
    usableSelection.length > 0 &&
    (isEndpointMode(mode)
      ? Boolean(endpoint.url.trim())
      : Boolean(model.trim()));

  const modeInfo = MODES.find((item) => item.value === mode);

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h4" sx={{ fontWeight: 700 }}>
          New experiment
        </Typography>

        <Typography color="text.secondary">
          Evaluate a model, your retriever, or your whole RAG
          service against a dataset.
        </Typography>
      </Box>

      {errors.general && (
        <Alert severity="error" sx={{ whiteSpace: "pre-wrap" }}>
          {errors.general}
        </Alert>
      )}

      <FormCard title="Dataset">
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
              changeDataset(event.target.value)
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
      </FormCard>

      <FormCard title="What to evaluate">
        <ToggleButtonGroup
          exclusive
          color="primary"
          value={mode}
          onChange={(_, next: ExperimentMode | null) =>
            next && changeMode(next)
          }
          aria-label="Experiment mode"
          sx={{ flexWrap: "wrap" }}
        >
          {MODES.map((item) => (
            <ToggleButton
              key={item.value}
              value={item.value}
              sx={{ textTransform: "none", px: 2.5 }}
            >
              {item.label}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>

        <Typography color="text.secondary">
          {modeInfo?.description}
        </Typography>

        {mode === "generation" ? (
          <>
            <FormControl fullWidth>
              <InputLabel>Provider</InputLabel>

              <Select
                label="Provider"
                value={provider}
                onChange={(event) =>
                  changeProvider(event.target.value)
                }
              >
                <MenuItem value="anthropic">
                  Anthropic
                </MenuItem>
                <MenuItem value="openai">OpenAI</MenuItem>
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
              helperText="1 uses the provider's default. Claude Opus 5.5 supports only the default and ignores other values."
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
              error={Boolean(errors.prompt)}
            />

            {errors.prompt && (
              <Alert severity="error" sx={{ whiteSpace: "pre-wrap" }}>
                {errors.prompt}
              </Alert>
            )}

            <Alert severity="info">
              The prompt can use fields from each example&apos;s
              input object, such as {"{{ question }}"} and
              {" {{ context }}"}; {"{{ context | passages }}"}{" "}
              numbers a list of passages. Reference answers and
              reference contexts are evaluation data and are not
              automatically exposed to the model.
            </Alert>
          </>
        ) : (
          <EndpointFields
            mode={mode}
            form={endpoint}
            onChange={setEndpoint}
            projectId={projectId}
            versionId={versionId}
          />
        )}
      </FormCard>

      <FormCard title="Evaluators">
        {listing ? (
          <EvaluatorPicker
            evaluators={catalogue}
            judgeConfigured={listing.judge_configured}
            mode={mode}
            selected={usableSelection}
            onSelectedChange={setSelected}
            optionTexts={optionTexts}
            onOptionChange={changeOption}
            optionErrors={optionErrors}
            evaluatorErrors={errors.evaluators}
          />
        ) : (
          <CircularProgress size={24} aria-label="Loading evaluators" />
        )}
      </FormCard>

      <Button
        variant="contained"
        size="large"
        onClick={submit}
        disabled={!canSubmit}
        sx={{ alignSelf: "flex-start" }}
      >
        {submitting
          ? "Creating experiment..."
          : "Create and run experiment"}
      </Button>
    </Stack>
  );
}

function FormCard({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <Card>
      <CardContent>
        <Typography variant="h6" sx={{ fontWeight: 700, mb: 2 }}>
          {title}
        </Typography>
        <Stack spacing={3}>{children}</Stack>
      </CardContent>
    </Card>
  );
}
