"use client";

import {
  AppBar,
  Box,
  Toolbar,
  Typography,
} from "@mui/material";

import { ReactNode } from "react";
import Sidebar from "./Sidebar";

export default function AppShell({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      <Sidebar />

      <Box sx={{ flexGrow: 1, minWidth: 0 }}>
        <AppBar
          position="static"
          elevation={0}
          color="transparent"
          sx={{
            borderBottom:
              "1px solid rgba(255,255,255,0.08)",
          }}
        >
          <Toolbar>
            <Typography variant="body2" color="text.secondary">
              LLM Evaluation and Observability
            </Typography>
          </Toolbar>
        </AppBar>

        <Box component="main" sx={{ p: 4 }}>
          {children}
        </Box>
      </Box>
    </Box>
  );
}