"use client";

import {
  AppBar,
  Box,
  Button,
  CircularProgress,
  Toolbar,
  Typography,
} from "@mui/material";

import { usePathname, useRouter } from "next/navigation";
import { ReactNode, Suspense, useEffect } from "react";

import { useAuth } from "@/components/auth/AuthProvider";
import Sidebar from "./Sidebar";

// Pages shown without signing in, and without the app chrome.
const PUBLIC_PATHS = ["/login"];

export default function AppShell({
  children,
}: {
  children: ReactNode;
}) {
  // usePathname() has no value while Next.js prerenders a dynamic
  // route (cacheComponents), so the gate renders inside Suspense.
  // The prerendered fallback is the same spinner shown while the
  // session is checked.
  return (
    <Suspense fallback={<FullPageSpinner />}>
      <AuthGate>{children}</AuthGate>
    </Suspense>
  );
}

function FullPageSpinner() {
  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <CircularProgress />
    </Box>
  );
}

function AuthGate({ children }: { children: ReactNode }) {
  const { state, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  const isPublic = PUBLIC_PATHS.includes(pathname);

  useEffect(() => {
    if (!isPublic && state.status === "anonymous") {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [isPublic, state.status, pathname, router]);

  if (isPublic) {
    return <>{children}</>;
  }

  // This guard only decides what to render. Access is enforced
  // by the API, which checks every request.
  if (state.status !== "authenticated") {
    return <FullPageSpinner />;
  }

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
          <Toolbar sx={{ gap: 2 }}>
            <Typography
              variant="body2"
              color="text.secondary"
              sx={{ flexGrow: 1 }}
            >
              LLM Evaluation and Observability
            </Typography>

            <Typography variant="body2" color="text.secondary">
              {state.user.email}
            </Typography>

            <Button size="small" onClick={() => void logout()}>
              Sign out
            </Button>
          </Toolbar>
        </AppBar>

        <Box component="main" sx={{ p: 4 }}>
          {children}
        </Box>
      </Box>
    </Box>
  );
}
