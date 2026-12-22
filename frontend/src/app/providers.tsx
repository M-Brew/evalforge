"use client";

import { CssBaseline, ThemeProvider } from "@mui/material";
import { ReactNode } from "react";

import { AuthProvider } from "@/components/auth/AuthProvider";
import theme from "./theme";

export default function Providers({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <AuthProvider>{children}</AuthProvider>
    </ThemeProvider>
  );
}