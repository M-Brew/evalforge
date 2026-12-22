import { Box } from "@mui/material";

import { fontDisplay, radius, tokens } from "@/app/theme";

/** The evergreen "E" monogram tile. */
export default function BrandMark({
  size = 32,
  pulse = false,
}: {
  size?: number;
  /** Pulses gently: used as the loading indicator. */
  pulse?: boolean;
}) {
  return (
    <Box
      aria-hidden
      sx={{
        width: size,
        height: size,
        flexShrink: 0,
        borderRadius: `${radius.md}px`,
        bgcolor: tokens.primary,
        color: tokens.primaryForeground,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: fontDisplay,
        fontWeight: 700,
        fontSize: size / 2,
        lineHeight: 1,
        boxShadow: "0 1px 2px 0 rgba(0,0,0,0.05)",
        ...(pulse && {
          animation: "brand-pulse 1.6s ease-in-out infinite",
          "@keyframes brand-pulse": {
            "0%, 100%": { opacity: 1 },
            "50%": { opacity: 0.5 },
          },
          "@media (prefers-reduced-motion: reduce)": { animation: "none" },
        }),
      }}
    >
      E
    </Box>
  );
}
