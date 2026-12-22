"use client";

import { alpha, createTheme, type Shadows } from "@mui/material/styles";
import type {} from "@mui/x-data-grid/themeAugmentation";

/*
 * EvalForge theme, built on the "ledger" design system: warm
 * off-white paper, ink text, one evergreen brand colour and
 * amber for attention. Light only.
 *
 * Status colours pair a solid tone (text, icons) with a pastel
 * `muted` companion (backgrounds) and a 30% border.
 */

// --- Tokens -----------------------------------------------------

export const tokens = {
  background: "#FBFAF9",
  foreground: "#151519",
  card: "#FFFFFF",
  sidebar: "#F6F5F3",
  sidebarForeground: "#1C1C22",
  primary: "#11694F",
  primaryForeground: "#FBFAF9",
  primaryMuted: "#E5F5F0",
  secondary: "#EFEFF0",
  secondaryForeground: "#22222A",
  muted: "#EFEFF0",
  mutedForeground: "#6C6C75",
  accent: "#CB720B",
  destructive: "#C52020",
  destructiveMuted: "#FBE9E9",
  success: "#1A7554",
  successMuted: "#E3F7F0",
  warning: "#CB720B",
  warningMuted: "#FEF2DD",
  info: "#205FB6",
  infoMuted: "#E3EEFC",
  border: "#E1E1E5",
  input: "#D9D9DD",
  ring: "#11694F",
} as const;

/**
 * Chart series colours. The brand evergreen is too dark and grey
 * to tell apart as a data mark, so the candidate series uses a
 * brighter step of the same hue. Checked for colour-blind
 * separation and contrast on the card surface.
 */
export const chartColors = {
  baseline: "#205FB6",
  candidate: "#159570",
  grid: tokens.border,
  axis: tokens.mutedForeground,
} as const;

// Font stacks. The CSS variables are set by next/font in
// layout.tsx; the named families follow as fallbacks.
export const fontSans =
  'var(--font-sans), "Plus Jakarta Sans", "Inter", system-ui, sans-serif';
export const fontDisplay =
  'var(--font-display), "Space Grotesk", "Plus Jakarta Sans", system-ui, sans-serif';
export const fontMono =
  'var(--font-mono), "JetBrains Mono", ui-monospace, monospace';

export const shadows = {
  card: "0 1px 2px 0 rgba(24,24,27,0.04), 0 1px 3px 0 rgba(24,24,27,0.06)",
  elevated:
    "0 10px 25px -5px rgba(24,24,27,0.08), 0 8px 10px -6px rgba(24,24,27,0.04)",
  sm: "0 1px 2px 0 rgba(0,0,0,0.05)",
} as const;

// Radii: 10px cards and dialogs, 8px controls, 4px row actions.
export const radius = { lg: 10, md: 8, sm: 4 } as const;

// --- Palette augmentation --------------------------------------

declare module "@mui/material/styles" {
  interface PaletteColor {
    /** Pastel companion used as a background for this colour. */
    muted: string;
  }
  interface SimplePaletteColorOptions {
    muted?: string;
  }
  interface Palette {
    sidebar: { main: string; contrastText: string; border: string };
  }
  interface PaletteOptions {
    sidebar?: { main: string; contrastText: string; border: string };
  }
}

type StatusColor =
  | "primary"
  | "secondary"
  | "success"
  | "warning"
  | "error"
  | "info";

// MUI's shadow scale has 25 steps: 1–7 are surfaces resting on
// the page (cards), 8 and up float above it (menus, dialogs).
const shadowScale = Array.from({ length: 25 }, (_, index) =>
  index === 0 ? "none" : index < 8 ? shadows.card : shadows.elevated
) as Shadows;

const focusRing = `0 0 0 2px ${tokens.card}, 0 0 0 4px ${tokens.ring}`;

// --- Theme ------------------------------------------------------

const theme = createTheme({
  palette: {
    mode: "light",
    primary: {
      main: tokens.primary,
      contrastText: tokens.primaryForeground,
      muted: tokens.primaryMuted,
    },
    // MUI's secondary maps to the info blue: the design system's
    // own "secondary" is a neutral surface (see grey/action).
    secondary: {
      main: tokens.info,
      contrastText: tokens.primaryForeground,
      muted: tokens.infoMuted,
    },
    success: {
      main: tokens.success,
      contrastText: tokens.primaryForeground,
      muted: tokens.successMuted,
    },
    warning: {
      main: tokens.warning,
      contrastText: tokens.primaryForeground,
      muted: tokens.warningMuted,
    },
    error: {
      main: tokens.destructive,
      contrastText: tokens.primaryForeground,
      muted: tokens.destructiveMuted,
    },
    info: {
      main: tokens.info,
      contrastText: tokens.primaryForeground,
      muted: tokens.infoMuted,
    },
    sidebar: {
      main: tokens.sidebar,
      contrastText: tokens.sidebarForeground,
      border: tokens.border,
    },
    background: {
      default: tokens.background,
      paper: tokens.card,
    },
    text: {
      primary: tokens.foreground,
      secondary: tokens.mutedForeground,
      disabled: alpha(tokens.mutedForeground, 0.6),
    },
    divider: tokens.border,
    action: {
      hover: alpha(tokens.secondary, 0.8),
      selected: tokens.primaryMuted,
      focus: alpha(tokens.ring, 0.12),
    },
  },

  shape: { borderRadius: radius.md },

  shadows: shadowScale,

  typography: {
    fontFamily: fontSans,
    fontSize: 14,
    h1: { fontFamily: fontDisplay, fontWeight: 700, fontSize: "2.25rem", letterSpacing: "-0.02em" },
    h2: { fontFamily: fontDisplay, fontWeight: 700, fontSize: "1.875rem", letterSpacing: "-0.02em" },
    h3: { fontFamily: fontDisplay, fontWeight: 700, fontSize: "1.5rem" },
    // Page title.
    h4: { fontFamily: fontDisplay, fontWeight: 700, fontSize: "1.5rem", lineHeight: 1.33, letterSpacing: "-0.01em" },
    // Dialog and section title.
    h5: { fontFamily: fontDisplay, fontWeight: 700, fontSize: "1.125rem", lineHeight: 1.5 },
    // Card and panel title.
    h6: { fontFamily: fontDisplay, fontWeight: 700, fontSize: "1rem", lineHeight: 1.5 },
    subtitle1: { fontWeight: 600, fontSize: "0.9375rem" },
    subtitle2: { fontWeight: 600, fontSize: "0.8125rem" },
    body1: { fontSize: "0.875rem", lineHeight: 1.5 },
    body2: { fontSize: "0.8125rem", lineHeight: 1.5 },
    caption: { fontSize: "0.75rem", lineHeight: 1.4 },
    // Micro label: 10px uppercase.
    overline: {
      fontSize: "0.625rem",
      fontWeight: 600,
      letterSpacing: "0.05em",
      lineHeight: 1.6,
      textTransform: "uppercase",
    },
    button: { fontWeight: 600, textTransform: "none", fontSize: "0.875rem" },
  },

  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: {
          backgroundColor: tokens.background,
          color: tokens.foreground,
          fontFeatureSettings: '"cv02", "cv03", "cv04", "cv11"',
          WebkitFontSmoothing: "antialiased",
          MozOsxFontSmoothing: "grayscale",
        },
        "::selection": {
          backgroundColor: tokens.primary,
          color: tokens.primaryForeground,
        },
        a: { color: "inherit", textDecoration: "none" },
        "code, kbd, pre, samp": { fontFamily: fontMono },
        ".tabular-nums": { fontVariantNumeric: "tabular-nums" },
      },
    },

    // --- Surfaces --------------------------------------------

    MuiPaper: {
      styleOverrides: {
        root: { backgroundImage: "none" },
        outlined: { borderColor: tokens.border },
      },
    },

    MuiCard: {
      styleOverrides: {
        root: {
          border: `1px solid ${tokens.border}`,
          borderRadius: radius.lg,
          boxShadow: shadows.card,
        },
      },
    },

    MuiCardContent: {
      styleOverrides: {
        root: {
          padding: 24,
          "&:last-child": { paddingBottom: 24 },
        },
      },
    },

    MuiDivider: {
      styleOverrides: { root: { borderColor: tokens.border } },
    },

    // --- Buttons ---------------------------------------------

    MuiButtonBase: {
      defaultProps: { disableRipple: true },
    },

    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: {
          borderRadius: radius.md,
          fontWeight: 600,
          gap: 8,
          transition: "opacity 150ms, background-color 150ms, color 150ms",
          // The design system gives buttons no focus ring; keyboard
          // users still need one, so it appears on keyboard focus only.
          "&.Mui-focusVisible": { boxShadow: focusRing },
          "&.Mui-disabled": { opacity: 0.5 },
        },
        sizeMedium: { padding: "8px 16px", fontSize: "0.875rem" },
        sizeSmall: { padding: "6px 14px", fontSize: "0.75rem" },
        sizeLarge: { padding: "10px 16px", fontSize: "0.875rem" },
        startIcon: { marginRight: 0, marginLeft: -2 },
        endIcon: { marginLeft: 0, marginRight: -2 },
        // Hover is an opacity fade, not a colour shift.
        contained: ({ ownerState, theme }) => {
          const color =
            ownerState.color && ownerState.color !== "inherit"
              ? theme.palette[ownerState.color]
              : theme.palette.primary;

          return {
            boxShadow: shadows.sm,
            "&:hover": {
              boxShadow: shadows.sm,
              backgroundColor: color.main,
              opacity: 0.95,
            },
            "&.Mui-disabled": {
              backgroundColor: color.main,
              color: color.contrastText,
            },
          };
        },
        // Outline: neutral card button with a border. An error
        // outline turns pastel red on hover (sign out, delete).
        outlined: ({ ownerState }) =>
          ownerState.color === "error"
            ? {
                borderColor: tokens.border,
                backgroundColor: tokens.secondary,
                color: tokens.foreground,
                "&:hover": {
                  color: tokens.destructive,
                  backgroundColor: tokens.destructiveMuted,
                  borderColor: alpha(tokens.destructive, 0.3),
                },
              }
            : {
                borderColor: tokens.border,
                backgroundColor: tokens.card,
                color: tokens.foreground,
                "&:hover": {
                  borderColor: tokens.border,
                  backgroundColor: tokens.secondary,
                },
                "&.Mui-disabled": { borderColor: tokens.border },
              },
        text: ({ ownerState }) => ({
          "&:hover": {
            backgroundColor:
              ownerState.color === "error"
                ? tokens.destructiveMuted
                : tokens.primaryMuted,
          },
        }),
      },
    },

    MuiIconButton: {
      styleOverrides: {
        root: {
          borderRadius: radius.md,
          color: tokens.mutedForeground,
          "&:hover": {
            color: tokens.foreground,
            backgroundColor: tokens.secondary,
          },
          "&.Mui-focusVisible": { boxShadow: focusRing },
        },
      },
    },

    MuiLink: {
      defaultProps: { underline: "hover" },
      styleOverrides: {
        root: {
          color: tokens.primary,
          fontWeight: 600,
          "&.Mui-focusVisible": {
            outline: `2px solid ${tokens.ring}`,
            outlineOffset: 2,
            borderRadius: 2,
          },
        },
      },
    },

    // --- Form controls ---------------------------------------

    MuiTextField: {
      defaultProps: { size: "small" },
    },

    MuiFormControl: {
      defaultProps: { size: "small" },
    },

    MuiOutlinedInput: {
      defaultProps: { notched: false },
      styleOverrides: {
        root: {
          borderRadius: radius.md,
          backgroundColor: tokens.card,
          fontSize: "0.875rem",
          "& .MuiOutlinedInput-notchedOutline": {
            borderColor: tokens.input,
          },
          "&:hover .MuiOutlinedInput-notchedOutline": {
            borderColor: alpha(tokens.mutedForeground, 0.5),
          },
          "&.Mui-focused": {
            boxShadow: `0 0 0 1px ${tokens.ring}`,
          },
          "&.Mui-focused .MuiOutlinedInput-notchedOutline": {
            borderColor: tokens.ring,
            borderWidth: 1,
          },
          "&.Mui-error.Mui-focused": {
            boxShadow: `0 0 0 1px ${tokens.destructive}`,
          },
          "&.Mui-disabled": { backgroundColor: alpha(tokens.secondary, 0.6) },
        },
        input: { padding: "10px 14px" },
        sizeSmall: {
          "& .MuiOutlinedInput-input": { padding: "9px 12px" },
        },
        // Multiline pads the root; the textarea itself has none.
        multiline: {
          padding: "9px 12px",
          "& .MuiOutlinedInput-input": { padding: 0 },
        },
      },
    },

    // Labels sit above the field (small uppercase), never on the
    // border: a floating label cuts through the outline and is
    // hard to read. Every label is "shrunk" so MUI never animates
    // it into the input, and the outline is never notched.
    MuiInputLabel: {
      defaultProps: { shrink: true },
      styleOverrides: {
        root: {
          "&&": {
            position: "relative",
            transform: "none",
            maxWidth: "100%",
            marginBottom: 6,
            fontSize: "0.75rem",
            fontWeight: 600,
            lineHeight: 1.4,
            letterSpacing: "0.05em",
            textTransform: "uppercase",
            color: tokens.mutedForeground,
            whiteSpace: "normal",
          },
          "&&.Mui-error": { color: tokens.destructive },
          "&&.Mui-disabled": { opacity: 0.7 },
        },
        asterisk: { color: tokens.destructive },
      },
    },

    MuiFormHelperText: {
      styleOverrides: {
        root: {
          marginLeft: 2,
          marginTop: 6,
          fontSize: "0.75rem",
          "&.Mui-error": { fontWeight: 500 },
        },
      },
    },

    MuiSelect: {
      defaultProps: { size: "small" },
    },

    MuiMenu: {
      styleOverrides: {
        paper: {
          border: `1px solid ${tokens.border}`,
          borderRadius: radius.md,
          marginTop: 4,
        },
        list: { padding: 4 },
      },
    },

    MuiMenuItem: {
      styleOverrides: {
        root: {
          fontSize: "0.875rem",
          borderRadius: 6,
          minHeight: 36,
          "&.Mui-selected": {
            backgroundColor: tokens.primaryMuted,
            color: tokens.primary,
            fontWeight: 600,
          },
          "&.Mui-selected:hover, &.Mui-selected.Mui-focusVisible": {
            backgroundColor: tokens.primaryMuted,
          },
        },
      },
    },

    MuiCheckbox: {
      styleOverrides: {
        root: {
          color: tokens.input,
          "&.Mui-checked": { color: tokens.primary },
        },
      },
    },

    // --- Status badges ----------------------------------------

    // Filled chips are status badges: pill, solid text on the
    // colour's muted pastel, 30% border.
    MuiChip: {
      styleOverrides: {
        root: ({ ownerState }) => {
          const color = ownerState.color ?? "default";
          const base = {
            borderRadius: 999,
            fontWeight: 600,
            fontSize: "0.75rem",
            height: 24,
            border: "1px solid",
          };

          if (color === "default") {
            return {
              ...base,
              backgroundColor: tokens.secondary,
              color: tokens.mutedForeground,
              borderColor: tokens.border,
            };
          }

          const main = {
            primary: tokens.primary,
            secondary: tokens.info,
            success: tokens.success,
            warning: tokens.warning,
            error: tokens.destructive,
            info: tokens.info,
          }[color as StatusColor];

          const muted = {
            primary: tokens.primaryMuted,
            secondary: tokens.infoMuted,
            success: tokens.successMuted,
            warning: tokens.warningMuted,
            error: tokens.destructiveMuted,
            info: tokens.infoMuted,
          }[color as StatusColor];

          if (ownerState.variant === "outlined") {
            return {
              ...base,
              color: main,
              borderColor: alpha(main, 0.3),
              backgroundColor: tokens.card,
            };
          }

          return {
            ...base,
            color: main,
            backgroundColor: muted,
            borderColor: alpha(main, 0.3),
            "&.MuiChip-clickable:hover": { backgroundColor: muted, opacity: 0.85 },
          };
        },
        sizeSmall: {
          height: 22,
          fontSize: "0.6875rem",
          "& .MuiChip-label": { paddingLeft: 8, paddingRight: 8 },
          "& .MuiChip-icon": { fontSize: 14 },
        },
        label: { paddingLeft: 10, paddingRight: 10 },
        icon: { color: "inherit", marginLeft: 6, marginRight: -4 },
        deleteIcon: { color: "inherit", opacity: 0.6, "&:hover": { color: "inherit", opacity: 1 } },
        outlined: ({ ownerState }) =>
          (ownerState.color ?? "default") === "default"
            ? {
                backgroundColor: tokens.card,
                color: tokens.foreground,
                borderColor: tokens.border,
              }
            : {},
        clickable: {
          "&:hover": { backgroundColor: tokens.secondary },
        },
      },
    },

    // Alerts: pastel banner, solid text, 30% border, 16px icon.
    MuiAlert: {
      defaultProps: { variant: "standard" },
      styleOverrides: {
        root: ({ ownerState }) => {
          const severity = ownerState.severity ?? "success";
          const main = {
            success: tokens.success,
            info: tokens.info,
            warning: tokens.warning,
            error: tokens.destructive,
          }[severity];
          const muted = {
            success: tokens.successMuted,
            info: tokens.infoMuted,
            warning: tokens.warningMuted,
            error: tokens.destructiveMuted,
          }[severity];

          return ownerState.variant === "standard"
            ? {
                borderRadius: radius.md,
                padding: "10px 14px",
                fontSize: "0.875rem",
                fontWeight: 500,
                alignItems: "flex-start",
                backgroundColor: muted,
                color: main,
                border: `1px solid ${alpha(main, 0.3)}`,
                "& .MuiAlert-icon": { color: main },
              }
            : { borderRadius: radius.md };
        },
        icon: { padding: "2px 0", marginRight: 10, fontSize: 18, opacity: 1 },
        message: { padding: "1px 0" },
        action: { paddingTop: 0, marginRight: -6 },
      },
    },

    MuiAlertTitle: {
      styleOverrides: {
        root: { fontFamily: fontDisplay, fontWeight: 700, fontSize: "0.875rem" },
      },
    },

    MuiLinearProgress: {
      styleOverrides: {
        root: {
          height: 6,
          borderRadius: 999,
          backgroundColor: tokens.secondary,
        },
        bar: { borderRadius: 999 },
      },
    },

    MuiCircularProgress: {
      defaultProps: { thickness: 4.5 },
    },

    MuiTooltip: {
      defaultProps: { arrow: true },
      styleOverrides: {
        tooltip: {
          backgroundColor: tokens.foreground,
          color: tokens.background,
          fontSize: "0.75rem",
          fontWeight: 500,
          borderRadius: 6,
          padding: "6px 10px",
        },
        arrow: { color: tokens.foreground },
      },
    },

    // --- Tabs as a segmented control -------------------------

    MuiTabs: {
      styleOverrides: {
        root: {
          display: "inline-flex",
          alignSelf: "flex-start",
          minHeight: 0,
          padding: 4,
          borderRadius: radius.lg,
          backgroundColor: tokens.secondary,
          border: `1px solid ${tokens.border}`,
        },
        list: { gap: 4 },
        indicator: { display: "none" },
      },
    },

    MuiTab: {
      styleOverrides: {
        root: {
          minHeight: 0,
          minWidth: 0,
          padding: "6px 14px",
          borderRadius: radius.md,
          fontSize: "0.75rem",
          fontWeight: 600,
          textTransform: "none",
          color: tokens.mutedForeground,
          "&:hover": { color: tokens.foreground },
          "&.Mui-selected": {
            color: tokens.foreground,
            backgroundColor: tokens.card,
            boxShadow: shadows.sm,
          },
          "&.Mui-focusVisible": { boxShadow: focusRing },
        },
      },
    },

    // --- Tables ----------------------------------------------

    MuiTableContainer: {
      styleOverrides: {
        root: {
          border: `1px solid ${tokens.border}`,
          borderRadius: radius.lg,
          backgroundColor: tokens.card,
        },
      },
    },

    MuiTableCell: {
      styleOverrides: {
        root: {
          borderColor: tokens.border,
          fontSize: "0.875rem",
          padding: "14px 16px",
        },
        head: {
          backgroundColor: alpha(tokens.secondary, 0.5),
          color: tokens.mutedForeground,
          fontSize: "0.6875rem",
          fontWeight: 600,
          letterSpacing: "0.05em",
          textTransform: "uppercase",
          padding: "10px 16px",
          whiteSpace: "nowrap",
        },
        sizeSmall: { padding: "10px 16px" },
      },
    },

    MuiTableRow: {
      styleOverrides: {
        root: {
          "&.MuiTableRow-hover:hover": {
            backgroundColor: alpha(tokens.secondary, 0.3),
          },
          "&:last-child > td": { borderBottom: 0 },
        },
      },
    },

    MuiDataGrid: {
      styleOverrides: {
        root: {
          "--DataGrid-containerBackground": alpha(tokens.secondary, 0.5),
          "--DataGrid-rowBorderColor": tokens.border,
          borderColor: tokens.border,
          borderRadius: radius.lg,
          backgroundColor: tokens.card,
          fontSize: "0.875rem",
          boxShadow: shadows.card,
        },
        columnHeaderTitle: {
          color: tokens.mutedForeground,
          fontSize: "0.6875rem",
          fontWeight: 600,
          letterSpacing: "0.05em",
          textTransform: "uppercase",
        },
        row: {
          "&:hover": { backgroundColor: alpha(tokens.secondary, 0.3) },
          "&.Mui-selected": { backgroundColor: alpha(tokens.primaryMuted, 0.5) },
          "&.Mui-selected:hover": { backgroundColor: tokens.primaryMuted },
        },
        footerContainer: { borderColor: tokens.border },
        withBorderColor: { borderColor: tokens.border },
      },
    },

    // --- Dialogs ---------------------------------------------

    MuiDialog: {
      styleOverrides: {
        root: {
          "& .MuiBackdrop-root": {
            backgroundColor: alpha(tokens.foreground, 0.4),
            backdropFilter: "blur(4px)",
          },
        },
        paper: {
          borderRadius: radius.lg,
          border: `1px solid ${tokens.border}`,
          boxShadow: shadows.elevated,
          margin: 16,
        },
      },
    },

    MuiDialogTitle: {
      styleOverrides: {
        root: {
          fontFamily: fontDisplay,
          fontWeight: 700,
          fontSize: "1.125rem",
          padding: "16px 24px",
          borderBottom: `1px solid ${tokens.border}`,
          backgroundColor: alpha(tokens.muted, 0.4),
        },
      },
    },

    MuiDialogContent: {
      styleOverrides: {
        root: {
          padding: 24,
          ".MuiDialogTitle-root + &": { paddingTop: 24 },
        },
        dividers: { borderColor: tokens.border },
      },
    },

    MuiDialogActions: {
      styleOverrides: {
        root: {
          padding: "14px 24px",
          gap: 8,
          borderTop: `1px solid ${tokens.border}`,
          "& > :not(style) ~ :not(style)": { marginLeft: 0 },
          // Secondary actions (Cancel) are neutral bordered buttons.
          "& .MuiButton-text:not(.MuiButton-colorError)": {
            border: `1px solid ${tokens.border}`,
            backgroundColor: tokens.secondary,
            color: tokens.secondaryForeground,
            padding: "7px 15px",
            "&:hover": { backgroundColor: alpha(tokens.secondary, 0.8) },
          },
        },
      },
    },

    // --- Navigation ------------------------------------------

    MuiListItemButton: {
      styleOverrides: {
        root: {
          borderRadius: radius.md,
          "&.Mui-focusVisible": { boxShadow: focusRing },
        },
      },
    },

    MuiListItemIcon: {
      styleOverrides: { root: { minWidth: 0, color: "inherit" } },
    },

    MuiAccordion: {
      defaultProps: { disableGutters: true, elevation: 0 },
      styleOverrides: {
        root: {
          border: `1px solid ${tokens.border}`,
          borderRadius: radius.md,
          "&::before": { display: "none" },
        },
      },
    },
  },
});

export default theme;
