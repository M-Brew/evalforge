"use client";

import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  IconButton,
  Link as MuiLink,
  Tooltip,
  Typography,
} from "@mui/material";

import DeleteOutlinedIcon from "@mui/icons-material/DeleteOutlined";

import Link from "next/link";
import { ReactNode, useState } from "react";

import { api } from "@/lib/api";
import { DeleteFailure, describeDeleteFailure } from "@/lib/deletion";

type Props = {
  /** The API path to send DELETE to, e.g. "/datasets/{id}". */
  path: string;
  /** What is deleted, e.g. "dataset". */
  noun: string;
  /** The item's name, shown in the confirmation. */
  name: string;
  /** What else is deleted with it. */
  consequence?: ReactNode;
  /** Why it cannot be deleted now; disables the button. */
  blockedReason?: string | null;
  /** An icon button (in lists) or a text button (on its page). */
  variant?: "icon" | "button";
  onDeleted: () => void;
};

export default function DeleteButton({
  path,
  noun,
  name,
  consequence,
  blockedReason = null,
  variant = "button",
  onDeleted,
}: Props) {
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [failure, setFailure] = useState<DeleteFailure | null>(null);

  function close() {
    if (deleting) return;
    setOpen(false);
    setFailure(null);
  }

  async function confirm() {
    try {
      setDeleting(true);
      setFailure(null);

      await api.delete(path);

      setOpen(false);
      onDeleted();
    } catch (err) {
      setFailure(describeDeleteFailure(err));
    } finally {
      setDeleting(false);
    }
  }

  const label = `Delete ${noun}`;

  const trigger =
    variant === "icon" ? (
      <IconButton
        aria-label={`${label} ${name}`}
        onClick={() => setOpen(true)}
        disabled={Boolean(blockedReason)}
        color="error"
      >
        <DeleteOutlinedIcon />
      </IconButton>
    ) : (
      <Button
        color="error"
        variant="outlined"
        startIcon={<DeleteOutlinedIcon />}
        onClick={() => setOpen(true)}
        disabled={Boolean(blockedReason)}
      >
        {label}
      </Button>
    );

  return (
    <>
      <Tooltip title={blockedReason ?? (variant === "icon" ? label : "")}>
        {/* A disabled button fires no events; the span shows the tooltip. */}
        <span>{trigger}</span>
      </Tooltip>

      <Dialog open={open} onClose={close} fullWidth maxWidth="xs">
        <DialogTitle>
          {label} &ldquo;{name}&rdquo;?
        </DialogTitle>

        <DialogContent>
          <DialogContentText>
            {consequence ?? "This cannot be undone."}
          </DialogContentText>

          {failure && (
            <Alert severity="error" sx={{ mt: 2 }}>
              {failure.message}

              {failure.experiments.length > 0 && (
                <Box component="ul" sx={{ m: 0, mt: 1, pl: 2.5 }}>
                  {failure.experiments.map((experiment) => (
                    <li key={experiment.id}>
                      <MuiLink
                        component={Link}
                        href={`/experiments/${experiment.id}`}
                      >
                        {experiment.name}
                      </MuiLink>{" "}
                      <Typography component="span" variant="caption">
                        ({experiment.status.replaceAll("_", " ")})
                      </Typography>
                    </li>
                  ))}
                  {failure.moreExperiments > 0 && (
                    <li>and {failure.moreExperiments} more</li>
                  )}
                </Box>
              )}
            </Alert>
          )}
        </DialogContent>

        <DialogActions>
          <Button onClick={close} disabled={deleting}>
            Cancel
          </Button>
          <Button
            color="error"
            variant="contained"
            onClick={confirm}
            disabled={deleting}
          >
            {deleting ? "Deleting..." : "Delete"}
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
