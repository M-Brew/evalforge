"use client";

import {
  Card,
  CardContent,
  Typography,
} from "@mui/material";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type EvaluatorData = {
  evaluator_name: string;
  baseline_average: number | null;
  candidate_average: number | null;
};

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
        <Typography variant="h6" sx={{ mb: 2 }}>
          Evaluator score comparison
        </Typography>

        <ResponsiveContainer width="100%" height={320}>
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" />

            <XAxis dataKey="evaluator" />
            <YAxis domain={[0, 1]} />

            <Tooltip />
            <Legend />

            <Bar
              dataKey="baseline"
              name="Baseline"
              fill="#818cf8"
            />

            <Bar
              dataKey="candidate"
              name="Candidate"
              fill="#38bdf8"
            />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}