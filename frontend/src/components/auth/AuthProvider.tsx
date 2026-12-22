"use client";

import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { api, UNAUTHORIZED_EVENT } from "@/lib/api";
import type { User } from "@/lib/types";

type AuthState =
  | { status: "loading" }
  | { status: "anonymous" }
  | { status: "authenticated"; user: User };

type AuthContextValue = {
  state: AuthState;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * The signed-in user. The session itself is an HTTP-only cookie
 * set by the API, which page scripts cannot read; this only
 * tracks who it belongs to, from GET /auth/me.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });

  useEffect(() => {
    let active = true;

    api
      .get<User>("/auth/me")
      .then((user) => {
        if (active) setState({ status: "authenticated", user });
      })
      .catch(() => {
        // 401, or the API is unreachable: either way the user
        // has to sign in, and the login page reports any error.
        if (active) setState({ status: "anonymous" });
      });

    const onUnauthorized = () => setState({ status: "anonymous" });

    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);

    return () => {
      active = false;
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const result = await api.post<{ user: User }>("/auth/login", {
      email,
      password,
    });
    setState({ status: "authenticated", user: result.user });
  }, []);

  const register = useCallback(
    async (email: string, password: string) => {
      await api.post<User>("/auth/register", { email, password });
      await login(email, password);
    },
    [login]
  );

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      setState({ status: "anonymous" });
    }
  }, []);

  const value = useMemo(
    () => ({ state, login, register, logout }),
    [state, login, register, logout]
  );

  return (
    <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);

  if (context === null) {
    throw new Error("useAuth must be used inside AuthProvider");
  }

  return context;
}

/**
 * A post-login destination from the query string, if it is a
 * path on this site. Anything else (another origin, "//host",
 * "javascript:") falls back to the dashboard, so the parameter
 * cannot be used to send users elsewhere.
 */
export function safeRedirectPath(next: string | null): string {
  if (
    next &&
    next.startsWith("/") &&
    !next.startsWith("//") &&
    !next.startsWith("/\\") &&
    !next.startsWith("/login")
  ) {
    return next;
  }

  return "/";
}
