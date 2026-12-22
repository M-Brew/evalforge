import { Box, Chip } from "@mui/material";

export type StatusTone =
  | "default"
  | "primary"
  | "success"
  | "warning"
  | "error"
  | "info";

/**
 * Pill badge with a leading dot: solid text on the tone's
 * pastel. The label always names the state, so colour is never
 * the only signal.
 */
export default function StatusBadge({
  label,
  tone = "default",
  size = "small",
}: {
  label: string;
  tone?: StatusTone;
  size?: "small" | "medium";
}) {
  return (
    <Chip
      size={size}
      color={tone}
      label={label}
      icon={
        <Box
          component="span"
          aria-hidden
          sx={{
            width: 6,
            height: 6,
            borderRadius: "50%",
            bgcolor: "currentColor",
            // Chip sizes its icon slot by font size; keep the dot
            // a dot.
            flexShrink: 0,
            "&&": { ml: "8px", mr: "-4px" },
          }}
        />
      }
      sx={{ textTransform: "capitalize" }}
    />
  );
}
