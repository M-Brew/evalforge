"use client";

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  TextField,
  Typography,
} from "@mui/material";

import Link from "next/link";
import { useEffect, useState } from "react";

import DeleteButton from "@/components/common/DeleteButton";
import { api } from "@/lib/api";
import { Project } from "@/lib/types";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  async function loadProjects() {
    try {
      setLoading(true);
      setError(null);

      const data = await api.get<Project[]>("/projects");

      setProjects(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load projects"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadProjects();
  }, []);

  async function createProject() {
    try {
      setError(null);

      await api.post<Project>("/projects", {
        name,
        description,
      });

      setDialogOpen(false);
      setName("");
      setDescription("");

      await loadProjects();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create project"
      );
    }
  }

  return (
    <Stack spacing={3}>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Box>
          <Typography variant="h4" sx={{ fontWeight: 700 }}>
            Projects
          </Typography>

          <Typography color="text.secondary">
            Manage your LLM applications.
          </Typography>
        </Box>

        <Button
          variant="contained"
          onClick={() => setDialogOpen(true)}
        >
          Create project
        </Button>
      </Stack>

      {error && <Alert severity="error">{error}</Alert>}

      {loading ? (
        <CircularProgress />
      ) : projects.length === 0 ? (
        <Alert severity="info">
          You haven&apos;t created any projects yet.
        </Alert>
      ) : (
        <Stack spacing={2}>
          {projects.map((project) => (
            <Card key={project.id}>
              <CardContent>
                <Stack
                  direction="row"
                  sx={{ justifyContent: "space-between", alignItems: "center" }}
                >
                  <Box>
                    <Typography variant="h6">
                      {project.name}
                    </Typography>

                    <Typography
                      color="text.secondary"
                      variant="body2"
                    >
                      {project.description ||
                        "No description provided"}
                    </Typography>
                  </Box>

                  <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                    <Button
                      component={Link}
                      href={`/projects/${project.id}`}
                    >
                      Open project
                    </Button>

                    <DeleteButton
                      variant="icon"
                      noun="project"
                      name={project.name}
                      path={`/projects/${project.id}`}
                      consequence="Only an empty project can be deleted: delete its experiments, then its datasets, first. This cannot be undone."
                      onDeleted={loadProjects}
                    />
                  </Stack>
                </Stack>
              </CardContent>
            </Card>
          ))}
        </Stack>
      )}

      <Dialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        fullWidth
      >
        <DialogTitle>Create project</DialogTitle>

        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField
              label="Project name"
              value={name}
              onChange={(event) =>
                setName(event.target.value)
              }
              required
              fullWidth
            />

            <TextField
              label="Description"
              value={description}
              onChange={(event) =>
                setDescription(event.target.value)
              }
              multiline
              rows={3}
              fullWidth
            />
          </Stack>
        </DialogContent>

        <DialogActions>
          <Button onClick={() => setDialogOpen(false)}>
            Cancel
          </Button>

          <Button
            variant="contained"
            disabled={!name.trim()}
            onClick={createProject}
          >
            Create
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}