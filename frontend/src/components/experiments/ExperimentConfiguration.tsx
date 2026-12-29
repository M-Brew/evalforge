import {
  Box,
  Card,
  CardContent,
  Chip,
  Stack,
  Typography,
} from "@mui/material";

import { ReactNode } from "react";

import { endpointTarget } from "@/lib/experimentTarget";
import { Experiment } from "@/lib/types";
import { fontMono } from "@/app/theme";

export default function ExperimentConfiguration({
  experiment,
  datasetLabel,
}: {
  experiment: Experiment;
  datasetLabel: ReactNode;
}) {
  const endpoint = endpointTarget(experiment);
  const parameters = Object.entries(
    (endpoint ? endpoint.parameters : experiment.model_parameters) ?? {}
  );
  const evaluators = experiment.evaluator_config?.evaluators ?? [];

  return (
    <Card>
      <CardContent>
        <Stack spacing={3}>
          <Box
            component="dl"
            sx={{
              display: "grid",
              gridTemplateColumns: "max-content 1fr",
              columnGap: 3,
              rowGap: 1.5,
              m: 0,
            }}
          >
            {endpoint ? (
              <>
                <Term>Endpoint</Term>
                <Value>
                  <code>{endpoint.url}</code>
                </Value>

                <Term>Mode</Term>
                <Value>
                  {endpoint.mode === "retrieval"
                    ? "Retrieval only (no answer)"
                    : "Retrieval and answer"}
                </Value>
              </>
            ) : (
              <>
                <Term>Model</Term>
                <Value>
                  <code>
                    {experiment.model_provider}/{experiment.model_name}
                  </code>
                </Value>
              </>
            )}

            <Term>Parameters</Term>
            <Value>
              {parameters.length === 0 ? (
                endpoint ? "None" : "Provider defaults"
              ) : (
                <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: "wrap" }}>
                  {parameters.map(([key, value]) => (
                    <Chip
                      key={key}
                      size="small"
                      variant="outlined"
                      label={`${key}: ${JSON.stringify(value)}`}
                    />
                  ))}
                </Stack>
              )}
            </Value>

            <Term>Evaluators</Term>
            <Value>
              <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: "wrap" }}>
                {evaluators.map((evaluator) => {
                  const config = Object.entries(evaluator.config ?? {});
                  return (
                    <Chip
                      key={evaluator.name}
                      size="small"
                      label={
                        config.length === 0
                          ? evaluator.name
                          : `${evaluator.name} (${config
                              .map(([k, v]) => `${k}: ${JSON.stringify(v)}`)
                              .join(", ")})`
                      }
                    />
                  );
                })}
              </Stack>
            </Value>

            <Term>Dataset</Term>
            <Value>{datasetLabel}</Value>
          </Box>

          {experiment.prompt_template != null && (
          <Box>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
              Prompt template
            </Typography>
            <Box
              component="pre"
              sx={{
                m: 0,
                p: 2,
                borderRadius: 1,
                bgcolor: "action.hover",
                fontFamily: fontMono,
                fontSize: 13,
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
                overflowX: "auto",
              }}
            >
              {experiment.prompt_template}
            </Box>
            {/\\n/.test(experiment.prompt_template) && (
              <Typography variant="caption" color="warning.main">
                The template contains a literal “\n”, which is sent to
                the model as a backslash and an n, not a line break.
              </Typography>
            )}
          </Box>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}

function Term({ children }: { children: ReactNode }) {
  return (
    <Typography component="dt" variant="body2" color="text.secondary">
      {children}
    </Typography>
  );
}

function Value({ children }: { children: ReactNode }) {
  return (
    <Typography component="dd" variant="body2" sx={{ m: 0 }}>
      {children}
    </Typography>
  );
}
