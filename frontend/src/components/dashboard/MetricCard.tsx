import { Box, Card, CardContent, Stack, Typography } from "@mui/material";
import { ReactNode } from "react";

import { fontMono, radius, tokens } from "@/app/theme";

export default function MetricCard({
  label,
  value,
  description,
  icon,
}: {
  label: string;
  value: string | number;
  description?: string;
  /** 20px icon shown in an evergreen tile. */
  icon?: ReactNode;
}) {
  return (
    <Card sx={{ height: "100%" }}>
      <CardContent>
        <Stack
          direction="row"
          sx={{ justifyContent: "space-between", alignItems: "flex-start" }}
        >
          <Typography
            sx={{
              fontSize: "0.75rem",
              fontWeight: 600,
              letterSpacing: "0.05em",
              textTransform: "uppercase",
              color: "text.secondary",
            }}
          >
            {label}
          </Typography>

          {icon && (
            <Box
              aria-hidden
              sx={{
                width: 36,
                height: 36,
                borderRadius: `${radius.md}px`,
                bgcolor: tokens.primaryMuted,
                color: tokens.primary,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                "& svg": { fontSize: 20 },
              }}
            >
              {icon}
            </Box>
          )}
        </Stack>

        <Typography
          sx={{
            mt: 1,
            fontFamily: fontMono,
            fontVariantNumeric: "tabular-nums",
            fontWeight: 700,
            fontSize: "1.875rem",
            lineHeight: 1.2,
          }}
        >
          {value}
        </Typography>

        {description && (
          <Typography
            variant="caption"
            component="p"
            sx={{
              mt: 2,
              pt: 1.5,
              borderTop: `1px solid ${tokens.border}`,
              color: "text.secondary",
            }}
          >
            {description}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}
