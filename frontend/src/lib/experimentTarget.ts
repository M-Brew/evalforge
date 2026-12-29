import { Experiment, HttpTargetConfig } from "@/lib/types";

export function endpointTarget(
  experiment: Experiment
): HttpTargetConfig | null {
  return experiment.target_type === "http" && experiment.target_config
    ? experiment.target_config
    : null;
}

function host(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

/**
 * What the experiment runs against, in a few words:
 * "openai/gpt-4o-mini", or "Endpoint rag.example.com (rag)".
 */
export function targetLabel(experiment: Experiment): string {
  const target = endpointTarget(experiment);

  if (target) {
    return `Endpoint ${host(target.url)} (${target.mode})`;
  }

  return [experiment.model_provider, experiment.model_name]
    .filter(Boolean)
    .join("/");
}
