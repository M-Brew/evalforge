"use client";

import { Box, Stack, Typography } from "@mui/material";

import CalendarTodayOutlinedIcon from "@mui/icons-material/CalendarTodayOutlined";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ReactNode, Suspense, useEffect, useState } from "react";

import { fontDisplay, fontMono, tokens } from "@/app/theme";
import { useAuth } from "@/components/auth/AuthProvider";
import { api } from "@/lib/api";
import { Project } from "@/lib/types";
import BrandMark from "./BrandMark";
import Sidebar from "./Sidebar";

const crumbLinkSx = {
  fontSize: "0.875rem",
  fontWeight: 500,
  whiteSpace: "nowrap",
  overflow: "hidden",
  textOverflow: "ellipsis",
  maxWidth: 240,
  borderRadius: "4px",
  transition: "color 150ms",
  "&:hover": { color: tokens.primary },
  "&:focus-visible": {
    outline: `2px solid ${tokens.ring}`,
    outlineOffset: 2,
  },
} as const;

// Pages shown without signing in, and without the app chrome.
const PUBLIC_PATHS = ["/login"];

export default function AppShell({
  children,
}: {
  children: ReactNode;
}) {
  // usePathname() has no value while Next.js prerenders a dynamic
  // route (cacheComponents), so the gate renders inside Suspense.
  // The prerendered fallback is the same screen shown while the
  // session is checked.
  return (
    <Suspense fallback={<FullPageLoading />}>
      <AuthGate>{children}</AuthGate>
    </Suspense>
  );
}

function FullPageLoading() {
  return (
    <Box
      role="status"
      aria-label="Loading"
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <BrandMark size={40} pulse />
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
    return <FullPageLoading />;
  }

  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      <Sidebar
        email={state.user.email}
        onSignOut={() => void logout()}
      />

      <Box sx={{ flexGrow: 1, minWidth: 0 }}>
        <TopBar pathname={pathname} />

        <Box
          component="main"
          sx={{ p: 4, maxWidth: 1280, mx: "auto" }}
        >
          {children}
        </Box>
      </Box>
    </Box>
  );
}

type Crumb = {
  label: string;
  /** Absent on the current page, which is not a link. */
  href?: string;
};

// Project names already looked up, so moving between a project's
// pages does not refetch the name.
const projectNames = new Map<string, string>();

/** The project named in the URL, once its name has loaded. */
function useProjectName(projectId: string | null) {
  const [loaded, setLoaded] = useState<{ id: string; name: string } | null>(
    null
  );

  useEffect(() => {
    if (!projectId || projectNames.has(projectId)) {
      return;
    }

    let active = true;

    api
      .get<Project>(`/projects/${projectId}`)
      .then((project) => {
        projectNames.set(projectId, project.name);
        if (active) {
          setLoaded({ id: projectId, name: project.name });
        }
      })
      // The crumb keeps its generic label; the page itself
      // reports a missing project.
      .catch(() => undefined);

    return () => {
      active = false;
    };
  }, [projectId]);

  if (!projectId) {
    return null;
  }

  return (
    projectNames.get(projectId) ??
    (loaded?.id === projectId ? loaded.name : null)
  );
}

/**
 * The trail of pages leading to the current one. Every crumb
 * except the last links back up the hierarchy.
 */
function crumbsFor(pathname: string, projectName: string | null): Crumb[] {
  if (pathname === "/") return [{ label: "Overview" }];
  if (pathname.startsWith("/comparisons")) return [{ label: "Comparisons" }];
  if (pathname.startsWith("/experiments/")) {
    return [{ label: "Projects", href: "/projects" }, { label: "Experiment" }];
  }

  if (!pathname.startsWith("/projects")) {
    return [];
  }

  const [, projectId, section, sectionId] = pathname
    .split("/")
    .filter(Boolean);

  const projects: Crumb = { label: "Projects", href: "/projects" };

  if (!projectId) {
    return [{ label: "Projects" }];
  }

  const projectHref = `/projects/${projectId}`;
  const project: Crumb = {
    label: projectName ?? "Project",
    href: projectHref,
  };

  if (section === "datasets") {
    const datasets: Crumb = {
      label: "Datasets",
      href: `${projectHref}/datasets`,
    };

    return sectionId
      ? [projects, project, datasets, { label: "Dataset" }]
      : [projects, project, { label: "Datasets" }];
  }

  if (section === "experiments") {
    return [projects, project, { label: "New experiment" }];
  }

  return [projects, { label: project.label }];
}

function projectIdIn(pathname: string): string | null {
  const parts = pathname.split("/").filter(Boolean);
  return parts[0] === "projects" && parts[1] ? parts[1] : null;
}

function TopBar({ pathname }: { pathname: string }) {
  // Read once on mount: the shell renders only in the browser,
  // after the session check, so this never runs on the server.
  const [today] = useState(() =>
    new Date().toLocaleDateString(undefined, {
      weekday: "short",
      day: "numeric",
      month: "short",
      year: "numeric",
    })
  );

  const projectName = useProjectName(projectIdIn(pathname));
  const trail = crumbsFor(pathname, projectName);

  return (
    <Box
      component="header"
      sx={{
        height: 56,
        px: 4,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        bgcolor: tokens.card,
        borderBottom: `1px solid ${tokens.border}`,
        position: "sticky",
        top: 0,
        zIndex: (theme) => theme.zIndex.appBar,
      }}
    >
      <Stack
        direction="row"
        spacing={1}
        component="nav"
        aria-label="Location"
        sx={{ alignItems: "center", minWidth: 0 }}
      >
        <Box
          component={Link}
          href="/"
          sx={{ ...crumbLinkSx, fontFamily: fontDisplay, fontWeight: 700 }}
        >
          Workspace
        </Box>
        {trail.map((crumb, index) => {
          const current = index === trail.length - 1;

          return (
            <Stack
              key={`${crumb.label}-${index}`}
              direction="row"
              spacing={1}
              sx={{ alignItems: "center", minWidth: 0 }}
            >
              <Typography aria-hidden sx={{ color: tokens.input }}>
                /
              </Typography>
              {crumb.href && !current ? (
                <Box
                  component={Link}
                  href={crumb.href}
                  sx={{ ...crumbLinkSx, color: "text.secondary" }}
                >
                  {crumb.label}
                </Box>
              ) : (
                <Typography
                  aria-current={current ? "page" : undefined}
                  sx={{
                    color: "text.primary",
                    fontWeight: 600,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {crumb.label}
                </Typography>
              )}
            </Stack>
          );
        })}
      </Stack>

      <Stack
        direction="row"
        spacing={0.75}
        sx={{ alignItems: "center", color: "text.secondary" }}
      >
        <CalendarTodayOutlinedIcon sx={{ fontSize: 14 }} />
        <Typography
          component="span"
          sx={{
            fontFamily: fontMono,
            fontSize: "0.75rem",
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {today}
        </Typography>
      </Stack>
    </Box>
  );
}
