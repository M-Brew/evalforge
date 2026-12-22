"use client";

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Link as MuiLink,
  Stack,
  TextField,
  Typography,
} from "@mui/material";

import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";

import {
  safeRedirectPath,
  useAuth,
} from "@/components/auth/AuthProvider";
import BrandMark from "@/components/layout/BrandMark";

const PASSWORD_MIN_LENGTH = 8;

function LoginForm() {
  const { state, login, register } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = safeRedirectPath(searchParams.get("next"));

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (state.status === "authenticated") {
      router.replace(next);
    }
  }, [state.status, next, router]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, password);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to sign in"
      );
    } finally {
      setSubmitting(false);
    }
  }

  const registering = mode === "register";

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        p: 2,
      }}
    >
      <Stack spacing={3} sx={{ width: "100%", maxWidth: 400 }}>
        <Stack spacing={1.5} sx={{ alignItems: "center", textAlign: "center" }}>
          <BrandMark size={40} />
          <Box>
            <Typography variant="h4" component="h1">
              {registering ? "Create your account" : "Sign in to EvalForge"}
            </Typography>
            <Typography color="text.secondary" sx={{ mt: 0.5 }}>
              {registering
                ? "Start evaluating your LLM applications."
                : "Evaluate, compare and monitor your LLM applications."}
            </Typography>
          </Box>
        </Stack>

        <Card>
          <CardContent sx={{ p: 4, "&:last-child": { pb: 4 } }}>
            <Box component="form" onSubmit={handleSubmit} noValidate>
              <Stack spacing={2}>
                {error && <Alert severity="error">{error}</Alert>}

                <TextField
                  label="Email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  required
                  fullWidth
                  autoFocus
                />

                <TextField
                  label="Password"
                  type="password"
                  autoComplete={
                    registering ? "new-password" : "current-password"
                  }
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  helperText={
                    registering
                      ? `At least ${PASSWORD_MIN_LENGTH} characters`
                      : undefined
                  }
                  required
                  fullWidth
                />

                <Button
                  type="submit"
                  variant="contained"
                  size="large"
                  fullWidth
                  disabled={
                    submitting ||
                    !email ||
                    password.length <
                      (registering ? PASSWORD_MIN_LENGTH : 1)
                  }
                >
                  {submitting ? (
                    <CircularProgress size={20} color="inherit" />
                  ) : registering ? (
                    "Create account"
                  ) : (
                    "Sign in"
                  )}
                </Button>

                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ textAlign: "center" }}
                >
                  {registering
                    ? "Already have an account? "
                    : "No account yet? "}
                  <MuiLink
                    component="button"
                    type="button"
                    onClick={() => {
                      setError(null);
                      setMode(registering ? "login" : "register");
                    }}
                  >
                    {registering ? "Sign in" : "Create one"}
                  </MuiLink>
                </Typography>
              </Stack>
            </Box>
          </CardContent>
        </Card>
      </Stack>
    </Box>
  );
}

export default function LoginPage() {
  // useSearchParams needs a Suspense boundary.
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
