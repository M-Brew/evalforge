"use client";

import { Box, Card, CardContent, Stack, Typography } from "@mui/material";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { chartColors, fontMono, fontSans, radius, shadows, tokens } from "@/app/theme";

type EvaluatorData = {
  evaluator_name: string;
  baseline_average: number | null;
  candidate_average: number | null;
};

const series = [
  { key: "baseline", name: "Baseline", color: chartColors.baseline },
  { key: "candidate", name: "Candidate", color: chartColors.candidate },
] as const;

const tick = {
  fill: chartColors.axis,
  fontSize: 12,
  fontFamily: fontSans,
};

function formatScore(value: unknown) {
  return typeof value === "number" ? value.toFixed(3) : "—";
}

export default function ExperimentTrendChart({
  data,
}: {
  data: EvaluatorData[];
}) {
  const chartData = data.map((item) => ({
    evaluator: item.evaluator_name,
    baseline: item.baseline_average,
    candidate: item.candidate_average,
  }));

  return (
    <Card>
      <CardContent>
        <Stack
          direction="row"
          sx={{
            mb: 2,
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 1,
          }}
        >
          <Typography variant="h6" component="h2">
            Evaluator score comparison
          </Typography>

          {/* Legend above the plot: identity never by colour alone. */}
          <Stack direction="row" spacing={2} component="ul" sx={{ listStyle: "none", m: 0, p: 0 }}>
            {series.map((item) => (
              <Stack
                key={item.key}
                component="li"
                direction="row"
                spacing={0.75}
                sx={{ alignItems: "center" }}
              >
                <Box
                  aria-hidden
                  sx={{ width: 10, height: 10, borderRadius: "3px", bgcolor: item.color }}
                />
                <Typography variant="body2" color="text.secondary">
                  {item.name}
                </Typography>
              </Stack>
            ))}
          </Stack>
        </Stack>

        <ResponsiveContainer width="100%" height={320}>
          <BarChart data={chartData} barGap={2} barCategoryGap="28%">
            <CartesianGrid
              vertical={false}
              stroke={chartColors.grid}
              strokeDasharray="0"
            />

            <XAxis
              dataKey="evaluator"
              tick={tick}
              tickLine={false}
              axisLine={{ stroke: chartColors.grid }}
            />
            <YAxis
              domain={[0, 1]}
              tick={{ ...tick, fontFamily: fontMono }}
              tickLine={false}
              axisLine={false}
              width={40}
            />

            <Tooltip
              cursor={{ fill: tokens.secondary, opacity: 0.6 }}
              formatter={(value) => formatScore(value)}
              contentStyle={{
                borderRadius: radius.md,
                border: `1px solid ${tokens.border}`,
                boxShadow: shadows.elevated,
                fontFamily: fontSans,
                fontSize: 12,
              }}
              labelStyle={{ fontWeight: 700, color: tokens.foreground }}
              itemStyle={{ color: tokens.foreground, fontFamily: fontMono }}
            />

            {series.map((item) => (
              <Bar
                key={item.key}
                dataKey={item.key}
                name={item.name}
                fill={item.color}
                radius={[4, 4, 0, 0]}
                maxBarSize={40}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
