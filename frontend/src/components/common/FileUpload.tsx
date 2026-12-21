"use client";

import {
  Alert,
  Button,
  Stack,
  Typography,
} from "@mui/material";

import { useState } from "react";

export default function FileUpload({
  onUpload,
}: {
  onUpload: (file: File) => Promise<void>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!file) return;

    try {
      setUploading(true);
      setError(null);

      await onUpload(file);

      setFile(null);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Upload failed"
      );
    } finally {
      setUploading(false);
    }
  }

  return (
    <Stack spacing={2}>
      <Button
        component="label"
        variant="outlined"
      >
        Choose CSV or JSONL file

        <input
          hidden
          type="file"
          accept=".csv,.jsonl"
          onChange={(event) =>
            setFile(event.target.files?.[0] ?? null)
          }
        />
      </Button>

      {file && (
        <Typography variant="body2">
          Selected: {file.name}
        </Typography>
      )}

      {error && (
        <Alert severity="error">{error}</Alert>
      )}

      <Button
        variant="contained"
        disabled={!file || uploading}
        onClick={submit}
      >
        {uploading ? "Uploading..." : "Upload dataset"}
      </Button>
    </Stack>
  );
}