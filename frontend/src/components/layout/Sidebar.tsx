"use client";

import { Box, Button, Stack, Typography } from "@mui/material";

import CompareArrowsOutlinedIcon from "@mui/icons-material/CompareArrowsOutlined";
import FolderOutlinedIcon from "@mui/icons-material/FolderOutlined";
import LogoutOutlinedIcon from "@mui/icons-material/LogoutOutlined";
import SpaceDashboardOutlinedIcon from "@mui/icons-material/SpaceDashboardOutlined";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode, Suspense } from "react";

import { radius, shadows, tokens } from "@/app/theme";
import BrandMark from "./BrandMark";

export const SIDEBAR_WIDTH = 256;

type NavigationItem = {
  label: string;
  href: string;
  icon: ReactNode;
};

const iconSx = { fontSize: 18 };

const navigation: NavigationItem[] = [
  {
    label: "Overview",
    href: "/",
    icon: <SpaceDashboardOutlinedIcon sx={iconSx} />,
  },
  {
    label: "Projects",
    href: "/projects",
    icon: <FolderOutlinedIcon sx={iconSx} />,
  },
  {
    label: "Comparisons",
    href: "/comparisons",
    icon: <CompareArrowsOutlinedIcon sx={iconSx} />,
  },
];

export default function Sidebar({
  email,
  onSignOut,
}: {
  email: string;
  onSignOut: () => void;
}) {
  return (
    <Box
      component="aside"
      sx={{
        width: SIDEBAR_WIDTH,
        flexShrink: 0,
        position: "sticky",
        top: 0,
        height: "100vh",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        bgcolor: tokens.sidebar,
        color: tokens.sidebarForeground,
        borderRight: `1px solid ${tokens.border}`,
      }}
    >
      <Box>
        {/* Brand */}
        <Stack
          direction="row"
          spacing={1.5}
          sx={{ px: 2.5, py: 2.5, alignItems: "center" }}
        >
          <BrandMark />
          <Box>
            <Typography
              variant="h6"
              component="div"
              sx={{ lineHeight: 1.2 }}
            >
              EvalForge
            </Typography>
            <Typography
              sx={{
                fontSize: "0.6875rem",
                fontWeight: 500,
                color: "text.secondary",
              }}
            >
              LLM evaluation
            </Typography>
          </Box>
        </Stack>

        <Box component="nav" aria-label="Main" sx={{ p: 1.5 }}>
          <Typography
            variant="overline"
            component="div"
            sx={{ px: 1.5, pb: 0.5, color: "text.secondary" }}
          >
            Workspace
          </Typography>

          {/*
            usePathname() has no value while Next.js prerenders a
            dynamic route (cacheComponents), so the links are
            prerendered with nothing selected and the selection
            appears once the URL is known. The fallback is the
            same list, so the sidebar does not shift.
          */}
          <Suspense fallback={<NavigationList pathname={null} />}>
            <ActiveNavigationList />
          </Suspense>
        </Box>
      </Box>

      {/* Signed-in user */}
      <Box
        sx={{
          p: 2,
          borderTop: `1px solid ${tokens.border}`,
          bgcolor: "rgba(255,255,255,0.6)",
        }}
      >
        <Typography
          variant="overline"
          component="div"
          sx={{ color: "text.secondary" }}
        >
          Signed in as
        </Typography>
        <Typography
          title={email}
          sx={{
            fontWeight: 600,
            mb: 1.5,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
          }}
        >
          {email}
        </Typography>
        <Button
          fullWidth
          size="small"
          variant="outlined"
          color="error"
          startIcon={<LogoutOutlinedIcon sx={{ fontSize: 16 }} />}
          onClick={onSignOut}
        >
          Sign out
        </Button>
      </Box>
    </Box>
  );
}

function ActiveNavigationList() {
  const pathname = usePathname();

  return <NavigationList pathname={pathname} />;
}

function isActive(href: string, pathname: string | null) {
  if (pathname === null) {
    return false;
  }

  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

function NavigationList({ pathname }: { pathname: string | null }) {
  return (
    <Stack component="ul" spacing={0.5} sx={{ listStyle: "none", m: 0, p: 0 }}>
      {navigation.map((item) => {
        const active = isActive(item.href, pathname);

        return (
          <li key={item.href}>
            <Box
              component={Link}
              href={item.href}
              aria-current={active ? "page" : undefined}
              sx={{
                display: "flex",
                alignItems: "center",
                gap: 1.25,
                px: 1.5,
                py: 1.25,
                borderRadius: `${radius.md}px`,
                fontSize: "0.875rem",
                fontWeight: active ? 600 : 500,
                transition: "background-color 150ms, color 150ms",
                outline: "none",
                ...(active
                  ? {
                      bgcolor: tokens.primary,
                      color: tokens.primaryForeground,
                      boxShadow: shadows.sm,
                    }
                  : {
                      color: tokens.sidebarForeground,
                      "&:hover": { bgcolor: tokens.secondary },
                    }),
                "&:focus-visible": {
                  boxShadow: `0 0 0 2px ${tokens.sidebar}, 0 0 0 4px ${tokens.ring}`,
                },
              }}
            >
              {item.icon}
              {item.label}
            </Box>
          </li>
        );
      })}
    </Stack>
  );
}
