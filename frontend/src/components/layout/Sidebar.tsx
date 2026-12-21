"use client";

import {
  Box,
  Drawer,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Toolbar,
  Typography,
} from "@mui/material";

import DashboardIcon from "@mui/icons-material/Dashboard";
import FolderIcon from "@mui/icons-material/Folder";
import CompareArrowsIcon from "@mui/icons-material/CompareArrows";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";

const drawerWidth = 250;

const navigation = [
  {
    label: "Overview",
    href: "/",
    icon: <DashboardIcon />,
  },
  {
    label: "Projects",
    href: "/projects",
    icon: <FolderIcon />,
  },
  {
    label: "Comparisons",
    href: "/comparisons",
    icon: <CompareArrowsIcon />,
  },
];

export default function Sidebar() {
  return (
    <Drawer
      variant="permanent"
      sx={{
        width: drawerWidth,
        flexShrink: 0,
        "& .MuiDrawer-paper": {
          width: drawerWidth,
          boxSizing: "border-box",
          bgcolor: "background.paper",
          borderRight:
            "1px solid rgba(255,255,255,0.08)",
        },
      }}
    >
      <Toolbar>
        <Typography variant="h6" sx={{ fontWeight: 700 }}>
          EvalForge
        </Typography>
      </Toolbar>

      <Box sx={{ px: 2, py: 2 }}>
        <Typography
          variant="caption"
          color="text.secondary"
        >
          WORKSPACE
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
    </Drawer>
  );
}

function ActiveNavigationList() {
  const pathname = usePathname();

  return <NavigationList pathname={pathname} />;
}

function NavigationList({
  pathname,
}: {
  pathname: string | null;
}) {
  return (
    <List>
      {navigation.map((item) => {
        const selected =
          pathname !== null &&
          (item.href === "/"
            ? pathname === "/"
            : pathname.startsWith(item.href));

        return (
          <ListItemButton
            key={item.href}
            component={Link}
            href={item.href}
            selected={selected}
            sx={{ borderRadius: 2, mb: 0.5 }}
          >
            <ListItemIcon>
              {item.icon}
            </ListItemIcon>

            <ListItemText primary={item.label} />
          </ListItemButton>
        );
      })}
    </List>
  );
}
