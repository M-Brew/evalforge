/**
 * The form logic for creating an experiment, kept out of the page
 * so it can be tested: which evaluators each mode can use, turning
 * form strings into the API's evaluator configs and endpoint
 * target, and placing creation errors next to the evaluator or
 * field they are about.
 */

import {
  EvaluatorConfig,
  EvaluatorInfo,
  EvaluatorOption,
  HttpTargetConfig,
} from "@/lib/types";

/**
 * generation: EvalForge renders the prompt and calls the model.
 * retrieval: an endpoint returns passages only.
 * rag: an endpoint retrieves and answers.
 */
export type ExperimentMode = "generation" | "retrieval" | "rag";

export const MODES: {
  value: ExperimentMode;
  label: string;
  description: string;
}[] = [
  {
    value: "generation",
    label: "Generation only",
    description:
      "EvalForge fills in your prompt with each example and calls a model.",
  },
  {
    value: "retrieval",
    label: "Retrieval only",
    description:
      "Your endpoint returns passages for each example; EvalForge scores the ranking.",
  },
  {
    value: "rag",
    label: "Retrieval + generation",
    description:
      "Your endpoint retrieves passages and answers; EvalForge scores both.",
  },
];

export function isEndpointMode(mode: ExperimentMode): boolean {
  return mode !== "generation";
}

/** Evaluators a mode can use: retrieval mode produces no answer. */
export function evaluatorsForMode(
  evaluators: EvaluatorInfo[],
  mode: ExperimentMode
): EvaluatorInfo[] {
  return mode === "retrieval"
    ? evaluators.filter((evaluator) => !evaluator.needs_output)
    : evaluators;
}

const DEFAULT_SELECTIONS: Record<ExperimentMode, string[]> = {
  generation: ["exact_match", "token_f1", "semantic_similarity"],
  retrieval: [
    "retrieval_hit_rate",
    "retrieval_recall",
    "retrieval_mrr",
    "retrieval_ndcg",
  ],
  rag: [
    "retrieval_recall",
    "retrieval_mrr",
    "token_f1",
    "semantic_similarity",
    "faithfulness",
  ],
};

/** The evaluators selected when a mode is picked. */
export function defaultSelection(
  evaluators: EvaluatorInfo[],
  mode: ExperimentMode
): string[] {
  const usable = new Set(
    evaluatorsForMode(evaluators, mode)
      .filter((evaluator) => evaluator.available)
      .map((evaluator) => evaluator.name)
  );

  return DEFAULT_SELECTIONS[mode].filter((name) => usable.has(name));
}

/**
 * Options that do not apply to a mode. context_field says which
 * input field holds the passages; an endpoint supplies them.
 */
export function visibleOptions(
  evaluator: EvaluatorInfo,
  mode: ExperimentMode
): EvaluatorOption[] {
  return evaluator.options.filter(
    (option) => !(isEndpointMode(mode) && option.name === "context_field")
  );
}

const REQUIREMENT_LABELS: Record<string, string> = {
  reference_answer: "reference answer",
  reference_doc_ids: "relevant passage ids (reference_doc_ids)",
  "metadata.answerable": "answerable label (metadata.answerable)",
  passages: "passages",
};

export function requirementLabel(
  requirement: string,
  mode: ExperimentMode
): string {
  if (requirement === "passages") {
    return isEndpointMode(mode)
      ? "passages (from the endpoint)"
      : "passages (input.context)";
  }

  return REQUIREMENT_LABELS[requirement] ?? requirement;
}

// --- Option values ----------------------------------------------------

/** The text an option's input shows before it is edited. */
export function optionText(option: EvaluatorOption): string {
  if (option.default === null || option.default === undefined) {
    return "";
  }

  if (Array.isArray(option.default)) {
    return option.default.join("\n");
  }

  return String(option.default);
}

export type ParsedOption =
  | { ok: true; value: unknown }
  | { ok: false; error: string };

/** Turn what was typed into the option's value, or say why not. */
export function parseOption(
  option: EvaluatorOption,
  text: string
): ParsedOption {
  switch (option.type) {
    case "boolean":
      return { ok: true, value: text === "true" };

    case "number":
    case "integer": {
      const trimmed = text.trim();
      const value = Number(trimmed);

      if (trimmed === "" || !Number.isFinite(value)) {
        return { ok: false, error: "Enter a number." };
      }

      if (option.type === "integer" && !Number.isInteger(value)) {
        return { ok: false, error: "Enter a whole number." };
      }

      if (option.minimum !== null && value < option.minimum) {
        return { ok: false, error: `Must be at least ${option.minimum}.` };
      }

      if (option.maximum !== null && value > option.maximum) {
        return { ok: false, error: `Must be at most ${option.maximum}.` };
      }

      return { ok: true, value };
    }

    case "string_list": {
      const items = text
        .split("\n")
        .map((item) => item.trim())
        .filter(Boolean);

      return items.length
        ? { ok: true, value: items }
        : { ok: false, error: "Enter at least one, one per line." };
    }

    default: {
      const value = text.trim();

      return value
        ? { ok: true, value }
        : { ok: false, error: "Cannot be empty." };
    }
  }
}

function sameValue(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

/** Typed option text, by evaluator name then option name. */
export type OptionTexts = Record<string, Record<string, string>>;

export type EvaluatorConfigResult = {
  evaluators: EvaluatorConfig[];
  /** "evaluator.option" -> message, for options that do not parse. */
  errors: Record<string, string>;
};

/**
 * The evaluators to send. Only options changed from the default
 * are sent, so the server's defaults apply to the rest.
 */
export function buildEvaluatorConfigs(
  catalogue: EvaluatorInfo[],
  selected: string[],
  texts: OptionTexts,
  mode: ExperimentMode
): EvaluatorConfigResult {
  const errors: Record<string, string> = {};
  const evaluators: EvaluatorConfig[] = [];

  for (const name of selected) {
    const evaluator = catalogue.find((item) => item.name === name);

    if (!evaluator) {
      continue;
    }

    const config: Record<string, unknown> = {};

    for (const option of visibleOptions(evaluator, mode)) {
      const text = texts[name]?.[option.name];

      if (text === undefined) {
        continue;
      }

      const parsed = parseOption(option, text);

      if (!parsed.ok) {
        errors[`${name}.${option.name}`] = parsed.error;
      } else if (!sameValue(parsed.value, option.default)) {
        config[option.name] = parsed.value;
      }
    }

    evaluators.push({ name, config });
  }

  return { evaluators, errors };
}

// --- Endpoint target --------------------------------------------------

export type ParameterRow = { key: string; value: string };

export type EndpointForm = {
  url: string;
  parameters: ParameterRow[];
  timeoutSeconds: string;
  answerPath: string;
  contextsPath: string;
  idKey: string;
  textKey: string;
  scoreKey: string;
};

export const DEFAULT_ENDPOINT: EndpointForm = {
  url: "",
  parameters: [{ key: "top_k", value: "5" }],
  timeoutSeconds: "30",
  answerPath: "answer",
  contextsPath: "contexts",
  idKey: "id",
  textKey: "text",
  scoreKey: "score",
};

/**
 * A parameter value is sent as JSON when it parses as JSON
 * (5, true, ["a"], {"x": 1}) and as text otherwise.
 */
export function parameterValue(text: string): unknown {
  const trimmed = text.trim();

  try {
    return JSON.parse(trimmed);
  } catch {
    return text;
  }
}

export type TargetResult =
  | { ok: true; target: Omit<HttpTargetConfig, "type"> }
  | { ok: false; error: string };

export function buildTarget(
  form: EndpointForm,
  mode: "rag" | "retrieval"
): TargetResult {
  const url = form.url.trim();

  if (!url) {
    return { ok: false, error: "Enter the endpoint URL." };
  }

  const parameters: Record<string, unknown> = {};

  for (const row of form.parameters) {
    const key = row.key.trim();

    if (!key && !row.value.trim()) {
      continue;
    }

    if (!key) {
      return { ok: false, error: "Every parameter needs a name." };
    }

    if (key in parameters) {
      return { ok: false, error: `Parameter "${key}" is listed twice.` };
    }

    parameters[key] = parameterValue(row.value);
  }

  const timeout = Number(form.timeoutSeconds);

  if (!Number.isFinite(timeout) || timeout <= 0 || timeout > 300) {
    return {
      ok: false,
      error: "The timeout must be between 0 and 300 seconds.",
    };
  }

  const response: Record<string, unknown> = {};
  const mapping: [string, string, string][] = [
    ["contexts_path", form.contextsPath, DEFAULT_ENDPOINT.contextsPath],
    ["id_key", form.idKey, DEFAULT_ENDPOINT.idKey],
    ["text_key", form.textKey, DEFAULT_ENDPOINT.textKey],
    ["score_key", form.scoreKey, DEFAULT_ENDPOINT.scoreKey],
  ];

  if (mode === "rag") {
    mapping.unshift([
      "answer_path",
      form.answerPath,
      DEFAULT_ENDPOINT.answerPath,
    ]);
  }

  for (const [field, value, fallback] of mapping) {
    const trimmed = value.trim();

    if (trimmed && trimmed !== fallback) {
      response[field] = trimmed;
    }
  }

  return {
    ok: true,
    target: {
      url,
      mode,
      parameters,
      timeout_seconds: timeout,
      response,
    },
  };
}

// --- Creation errors --------------------------------------------------

export type CreationErrors = {
  /** Evaluator name -> why the dataset does not suit it. */
  evaluators: Record<string, string>;
  /** About the prompt template. */
  prompt: string | null;
  /** Anything not placed next to a field. */
  general: string | null;
};

const REQUIREMENTS_PREFIX =
  "The dataset version does not have what the evaluators need. ";

/**
 * Split a 422 from POST /experiments into messages for the
 * evaluators and fields they are about.
 */
export function placeCreationError(
  message: string,
  evaluatorNames: string[]
): CreationErrors {
  const placed: CreationErrors = {
    evaluators: {},
    prompt: null,
    general: null,
  };

  if (message.startsWith("The prompt template")) {
    placed.prompt = message;
    return placed;
  }

  if (message.startsWith(REQUIREMENTS_PREFIX)) {
    const unplaced: string[] = [];

    for (const part of message
      .slice(REQUIREMENTS_PREFIX.length)
      .split(" ; ")) {
      const name = evaluatorNames.find((candidate) =>
        part.startsWith(`${candidate} cannot evaluate `)
      );

      if (name) {
        placed.evaluators[name] = part.slice(name.length + 1);
      } else {
        unplaced.push(part);
      }
    }

    placed.general = unplaced.length
      ? REQUIREMENTS_PREFIX + unplaced.join(" ; ")
      : "The dataset version does not have what some evaluators need: see the evaluators below.";

    return placed;
  }

  placed.general = message;
  return placed;
}
