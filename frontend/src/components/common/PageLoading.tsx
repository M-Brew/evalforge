"use client";

import { Box, CircularProgress, Typography } from "@mui/material";

/**
 * Fallback shown while a route segment's page is waiting for
 * request-time data, such as dynamic route params.
 */
export default function PageLoading({
  label = "Loading...",
}: {
  label?: string;
}) {
  return (
    <Box
      role="status"
      aria-live="polite"
      sx={{
        display: "flex",
        alignItems: "center",
        gap: 2,
        py: 4,
      }}
    >
      <CircularProgress size={24} />
      <Typography color="text.secondary">{label}</Typography>
    </Box>
  );
}
