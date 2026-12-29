"use client";

import {
  Alert,
  Box,
  Checkbox,
  Chip,
  FormControlLabel,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from "@mui/material";

import { humanizeKey } from "@/components/datasets/exampleFormatting";
import {
  ExperimentMode,
  OptionTexts,
  evaluatorsForMode,
  optionText,
  requirementLabel,
  visibleOptions,
} from "@/lib/experimentForm";
import { EvaluatorInfo, EvaluatorOption } from "@/lib/types";

const CATEGORIES: { value: EvaluatorInfo["category"]; label: string }[] = [
  { value: "retrieval", label: "Retrieval" },
  { value: "reference", label: "Answer vs. reference" },
  { value: "generation", label: "Answer quality" },
];

type Props = {
  evaluators: EvaluatorInfo[];
  judgeConfigured: boolean;
  mode: ExperimentMode;
  selected: string[];
  onSelectedChange: (selected: string[]) => void;
  optionTexts: OptionTexts;
  onOptionChange: (evaluator: string, option: string, text: string) => void;
  /** "evaluator.option" -> message. */
  optionErrors: Record<string, string>;
  /** Evaluator name -> why the dataset does not suit it. */
  evaluatorErrors: Record<string, string>;
};

export default function EvaluatorPicker({
  evaluators,
  judgeConfigured,
  mode,
  selected,
  onSelectedChange,
  optionTexts,
  onOptionChange,
  optionErrors,
  evaluatorErrors,
}: Props) {
  const usable = evaluatorsForMode(evaluators, mode);

  // Retrieval first when the mode retrieves.
  const categories =
    mode === "generation"
      ? [...CATEGORIES.slice(1), CATEGORIES[0]]
      : CATEGORIES;

  function toggle(name: string, checked: boolean) {
    onSelectedChange(
      checked
        ? [...selected, name]
        : selected.filter((item) => item !== name)
    );
  }

  return (
    <Stack spacing={2.5}>
      {!judgeConfigured && (
        <Alert severity="info">
          Judge-based evaluators are unavailable: the server has no
          judge model. Set JUDGE_MODEL to enable them.
        </Alert>
      )}

      {mode === "generation" && (
        <Typography variant="body2" color="text.secondary">
          Retrieval evaluators score the passages recorded in each
          example&apos;s input.context.
        </Typography>
      )}

      {categories.map((category) => {
        const items = usable.filter(
          (evaluator) => evaluator.category === category.value
        );

        if (items.length === 0) {
          return null;
        }

        return (
          <Box key={category.value} component="fieldset" sx={{ border: 0, p: 0, m: 0 }}>
            <Typography
              component="legend"
              variant="overline"
              color="text.secondary"
            >
              {category.label}
            </Typography>

            <Stack spacing={1}>
              {items.map((evaluator) => (
                <EvaluatorRow
                  key={evaluator.name}
                  evaluator={evaluator}
                  mode={mode}
                  checked={selected.includes(evaluator.name)}
                  onToggle={(checked) => toggle(evaluator.name, checked)}
                  texts={optionTexts[evaluator.name] ?? {}}
                  onOptionChange={(option, text) =>
                    onOptionChange(evaluator.name, option, text)
                  }
                  optionErrors={optionErrors}
                  error={evaluatorErrors[evaluator.name]}
                />
              ))}
            </Stack>
          </Box>
        );
      })}
    </Stack>
  );
}

function EvaluatorRow({
  evaluator,
  mode,
  checked,
  onToggle,
  texts,
  onOptionChange,
  optionErrors,
  error,
}: {
  evaluator: EvaluatorInfo;
  mode: ExperimentMode;
  checked: boolean;
  onToggle: (checked: boolean) => void;
  texts: Record<string, string>;
  onOptionChange: (option: string, text: string) => void;
  optionErrors: Record<string, string>;
  error?: string;
}) {
  const options = visibleOptions(evaluator, mode);

  return (
    <Box
      sx={{
        border: 1,
        borderColor: error ? "error.main" : checked ? "primary.main" : "divider",
        borderRadius: 1,
        px: 1.5,
        py: 1,
        opacity: evaluator.available ? 1 : 0.6,
      }}
    >
      <FormControlLabel
        disabled={!evaluator.available}
        control={
          <Checkbox
            checked={checked}
            onChange={(event) => onToggle(event.target.checked)}
          />
        }
        label={
          <Box>
            <Stack
              direction="row"
              spacing={1}
              sx={{ alignItems: "center", flexWrap: "wrap" }}
            >
              <Typography sx={{ fontWeight: 600 }}>
                {evaluator.name}
              </Typography>
              {evaluator.needs_judge && (
                <Chip
                  size="small"
                  variant="outlined"
                  label={evaluator.available ? "Judge model" : "Needs JUDGE_MODEL"}
                />
              )}
            </Stack>
            <Typography variant="body2" color="text.secondary">
              {evaluator.description}
            </Typography>
            {evaluator.requirements.length > 0 && (
              <Typography variant="caption" color="text.secondary">
                Needs:{" "}
                {evaluator.requirements
                  .map((requirement) => requirementLabel(requirement, mode))
                  .join(", ")}
              </Typography>
            )}
          </Box>
        }
        sx={{ alignItems: "flex-start", m: 0, width: "100%" }}
      />

      {error && (
        <Alert severity="error" sx={{ mt: 1, whiteSpace: "pre-wrap" }}>
          {error}
        </Alert>
      )}

      {checked && options.length > 0 && (
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: { xs: "1fr", sm: "repeat(3, 1fr)" },
            gap: 1.5,
            mt: 1.5,
            ml: { sm: 4 },
          }}
        >
          {options.map((option) => (
            <OptionInput
              key={option.name}
              option={option}
              text={texts[option.name] ?? optionText(option)}
              onChange={(text) => onOptionChange(option.name, text)}
              error={optionErrors[`${evaluator.name}.${option.name}`]}
            />
          ))}
        </Box>
      )}
    </Box>
  );
}

function OptionInput({
  option,
  text,
  onChange,
  error,
}: {
  option: EvaluatorOption;
  text: string;
  onChange: (text: string) => void;
  error?: string;
}) {
  const label = humanizeKey(option.name);

  if (option.type === "boolean") {
    return (
      <TextField
        select
        size="small"
        label={label}
        value={text}
        onChange={(event) => onChange(event.target.value)}
      >
        <MenuItem value="true">Yes</MenuItem>
        <MenuItem value="false">No</MenuItem>
      </TextField>
    );
  }

  if (option.type === "string_list") {
    return (
      <TextField
        size="small"
        label={label}
        value={text}
        onChange={(event) => onChange(event.target.value)}
        multiline
        minRows={3}
        maxRows={8}
        error={Boolean(error)}
        helperText={error ?? "One per line."}
        sx={{ gridColumn: { sm: "1 / -1" } }}
      />
    );
  }

  const numeric = option.type === "number" || option.type === "integer";

  return (
    <TextField
      size="small"
      label={label}
      type={numeric ? "number" : "text"}
      value={text}
      onChange={(event) => onChange(event.target.value)}
      error={Boolean(error)}
      helperText={error}
      slotProps={{
        htmlInput: numeric
          ? {
              min: option.minimum ?? undefined,
              max: option.maximum ?? undefined,
              step: option.type === "integer" ? 1 : 0.05,
            }
          : undefined,
      }}
    />
  );
}
