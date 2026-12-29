"use client";

import { Box, Chip, Stack, Typography } from "@mui/material";

import { fontMono } from "@/app/theme";
import { Passage } from "@/lib/types";

import { missedIds } from "./passages";

type Props = {
  passages: Passage[];
  /**
   * The example's relevant ids and grades. When given, passages
   * are marked relevant or not and relevant ids not retrieved are
   * listed.
   */
  relevance?: Record<string, number> | null;
};

export default function PassageList({ passages, relevance = null }: Props) {
  const missed = missedIds(passages, relevance);

  return (
    <Stack spacing={1}>
      {passages.length === 0 && (
        <Typography color="text.secondary" sx={{ fontStyle: "italic" }}>
          No passages were retrieved.
        </Typography>
      )}

      {passages.map((passage, index) => {
        const grade =
          relevance && passage.id !== null ? relevance[passage.id] : undefined;

        return (
          <Box
            key={`${passage.id ?? "passage"}-${index}`}
            sx={{
              border: 1,
              borderColor: grade ? "success.main" : "divider",
              borderRadius: 1,
              p: 1.5,
            }}
          >
            <Stack
              direction="row"
              spacing={1}
              sx={{ alignItems: "center", flexWrap: "wrap", mb: 0.5 }}
            >
              <Typography variant="caption" color="text.secondary">
                #{passage.rank ?? index + 1}
              </Typography>
              <Typography
                variant="caption"
                sx={{ fontFamily: fontMono, fontWeight: 600 }}
              >
                {passage.id ?? "no id"}
              </Typography>
              {passage.score !== null && (
                <Typography variant="caption" color="text.secondary">
                  score {Number(passage.score.toFixed(3))}
                </Typography>
              )}
              {relevance &&
                (grade ? (
                  <Chip
                    size="small"
                    color="success"
                    label={grade === 1 ? "Relevant" : `Relevant (grade ${grade})`}
                  />
                ) : (
                  <Chip size="small" variant="outlined" label="Not relevant" />
                ))}
            </Stack>
            <Typography
              variant="body2"
              sx={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}
            >
              {passage.text}
            </Typography>
          </Box>
        );
      })}

      {missed.length > 0 && (
        <Typography variant="body2" color="error">
          Relevant but not retrieved:{" "}
          <Box component="span" sx={{ fontFamily: fontMono }}>
            {missed.join(", ")}
          </Box>
        </Typography>
      )}
    </Stack>
  );
}
