"use client";

import { Autocomplete, Box, TextField, Typography } from "@mui/material";

import { Experiment } from "@/lib/types";
import { targetLabel } from "@/lib/experimentTarget";

/** Statuses the comparison API accepts. */
export const COMPARABLE_STATUSES: Experiment["status"][] = [
  "completed",
  "completed_with_errors",
];

export function isComparable(experiment: Experiment): boolean {
  return COMPARABLE_STATUSES.includes(experiment.status);
}

/**
 * Model (or endpoint), status and date. Shown under each name because names are
 * not unique: re-running a configuration often reuses its name.
 */
export function describeExperiment(experiment: Experiment): string {
  return [
    targetLabel(experiment),
    experiment.status.replaceAll("_", " "),
    `${experiment.total_examples} examples`,
    new Date(experiment.created_at).toLocaleString(),
  ].join(" · ");
}

type Props = {
  label: string;
  options: Experiment[];
  value: Experiment | null;
  onChange: (experiment: Experiment | null) => void;
  disabled?: boolean;
  loading?: boolean;
  helperText?: string;
  noOptionsText?: string;
};

export default function ExperimentPicker({
  label,
  options,
  value,
  onChange,
  disabled = false,
  loading = false,
  helperText,
  noOptionsText = "No experiments",
}: Props) {
  return (
    <Autocomplete<Experiment>
      options={options}
      value={value}
      onChange={(_, experiment) => onChange(experiment)}
      getOptionLabel={(experiment) => experiment.name}
      getOptionKey={(experiment) => experiment.id}
      isOptionEqualToValue={(option, selected) => option.id === selected.id}
      // Unfinished experiments are listed, so it is clear they
      // exist, but cannot be chosen until they complete.
      getOptionDisabled={(experiment) => !isComparable(experiment)}
      disabled={disabled}
      loading={loading}
      noOptionsText={noOptionsText}
      renderOption={({ key, ...props }, experiment) => (
        <Box component="li" key={key} {...props}>
          <Box sx={{ minWidth: 0 }}>
            <Typography>{experiment.name}</Typography>
            <Typography variant="caption" color="text.secondary">
              {describeExperiment(experiment)}
            </Typography>
          </Box>
        </Box>
      )}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          helperText={
            value ? describeExperiment(value) : helperText
          }
        />
      )}
    />
  );
}
