"use client";

import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  AlertTitle,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Stack,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tabs,
  Typography,
} from "@mui/material";

import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import ArrowForwardIcon from "@mui/icons-material/ArrowForward";

import { ReactNode, useEffect, useMemo, useState } from "react";

import {
  formatCellValue,
  sortInputKeys,
} from "@/components/datasets/exampleFormatting";
import { formatScore } from "@/components/experiments/experimentMetrics";
import { api } from "@/lib/api";
import {
  EvaluatorComparison,
  ExampleComparison,
  ExperimentComparison,
  EvaluationResult,
  ExperimentResultDetail,
  OperationalRegressionItem,
  RegressionItem,
} from "@/lib/types";

import {
  Direction,
  EvaluatorRow,
  direction,
  evaluatorRows,
  formatOperationalValue,
  formatSigned,
  groupByExample,
  operationalMetricLabel,
  summaryRows,
} from "./comparisonFormatting";
import { chartColors } from "@/app/theme";

type Example = ExperimentResultDetail["example"];

const PAGE_SIZE = 20;

const directionColor: Record<Direction, string> = {
  better: "success.main",
  worse: "error.main",
  same: "text.secondary",
  unknown: "text.secondary",
};

export default function ComparisonResults({
  comparison,
  baselineName,
  candidateName,
}: {
  comparison: ExperimentComparison;
  baselineName: string;
  candidateName: string;
}) {
  const details = useResultDetails(
    comparison.baseline_experiment_id,
    comparison.candidate_experiment_id
  );
  const report = comparison.regression_report;

  const outputs = useMemo(
    () =>
      new Map(
        comparison.examples.map((item) => [item.dataset_example_id, item])
      ),
    [comparison.examples]
  );

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h5" sx={{ fontWeight: 700 }}>
          Comparison results
        </Typography>
        <Stack
          direction="row"
          spacing={1}
          sx={{ alignItems: "center", flexWrap: "wrap", mt: 0.5 }}
        >
          <Chip size="small" label={`Baseline: ${baselineName}`} />
          <ArrowForwardIcon fontSize="small" color="disabled" />
          <Chip size="small" color="primary" label={`Candidate: ${candidateName}`} />
        </Stack>
      </Box>

      <Verdict comparison={comparison} />

      <Box
        sx={{
          display: "grid",
          gap: 2,
          gridTemplateColumns: { xs: "1fr", lg: "1fr 1fr" },
          alignItems: "start",
        }}
      >
        <RunMetrics comparison={comparison} />
        <EvaluatorTable evaluators={comparison.evaluators} />
      </Box>

      <OperationalRegressions items={report.operational_regressions} />

      <QualityChanges
        regressions={report.regressions}
        improvements={report.improvements}
        evaluatorNames={comparison.evaluators.map((e) => e.evaluator_name)}
        details={details}
        outputs={outputs}
      />
    </Stack>
  );
}

type Scores = Map<string, Map<string, EvaluationResult>>;

type ResultDetails = {
  examples: Map<string, Example>;
  /** Example ID -> evaluator name -> evaluation, per experiment. */
  baseline: Scores;
  candidate: Scores;
};

function scoresByExample(results: ExperimentResultDetail[]): Scores {
  return new Map(
    results.map((result) => [
      result.example.id,
      new Map(result.evaluations.map((e) => [e.evaluator_name, e])),
    ])
  );
}

/**
 * Example IDs, inputs and references, and every evaluation result
 * of both experiments. The comparison only has dataset example UUIDs
 * and only lists evaluators that changed; both experiments use the
 * same dataset version, so their results cover the same examples.
 */
function useResultDetails(
  baselineId: string,
  candidateId: string
): ResultDetails {
  const [details, setDetails] = useState<ResultDetails>(() => ({
    examples: new Map(),
    baseline: new Map(),
    candidate: new Map(),
  }));

  useEffect(() => {
    let active = true;
    const load = (id: string) =>
      api
        .get<ExperimentResultDetail[]>(`/experiments/${id}/results/detailed`)
        // Without results, examples are shown by UUID and only
        // changed evaluators are listed.
        .catch(() => [] as ExperimentResultDetail[]);

    Promise.all([load(baselineId), load(candidateId)]).then(
      ([baseline, candidate]) => {
        if (!active) return;
        setDetails({
          examples: new Map(
            [...candidate, ...baseline].map((r) => [r.example.id, r.example])
          ),
          baseline: scoresByExample(baseline),
          candidate: scoresByExample(candidate),
        });
      }
    );

    return () => {
      active = false;
    };
  }, [baselineId, candidateId]);

  return details;
}

function Verdict({ comparison }: { comparison: ExperimentComparison }) {
  const report = comparison.regression_report;
  const regressedExamples = new Set(
    report.regressions.map((item) => item.dataset_example_id)
  ).size;
  const operational = report.operational_regressions.length;
  const regressed = report.total_regressions > 0 || operational > 0;

  const parts = [
    `${plural(report.total_regressions, "quality regression")}${
      regressedExamples ? ` in ${plural(regressedExamples, "example")}` : ""
    }`,
    plural(operational, "operational regression"),
    plural(report.total_improvements, "improvement"),
    `${report.total_unchanged} unchanged`,
  ];

  return (
    <Alert severity={regressed ? "error" : "success"}>
      <AlertTitle>
        {regressed
          ? "The candidate regressed against the baseline"
          : report.total_improvements > 0
            ? "The candidate improved with no regressions"
            : "No regressions detected"}
      </AlertTitle>
      {parts.join(" · ")}
    </Alert>
  );
}

function RunMetrics({ comparison }: { comparison: ExperimentComparison }) {
  const rows = summaryRows(
    comparison.summary,
    comparison.regression_report.operational_regressions
  );

  return (
    <Panel title="Run metrics">
      <TableContainer>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Metric</TableCell>
              <TableCell align="right">Baseline</TableCell>
              <TableCell align="right">Candidate</TableCell>
              <TableCell align="right">Change</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.key}>
                <TableCell>
                  {row.label}
                  {row.regression && (
                    <Chip
                      size="small"
                      color="error"
                      variant="outlined"
                      label={`over ${row.regression.threshold_percentage}%`}
                      sx={{ ml: 1 }}
                    />
                  )}
                </TableCell>
                <TableCell align="right">{row.baseline}</TableCell>
                <TableCell align="right">{row.candidate}</TableCell>
                <TableCell
                  align="right"
                  sx={{
                    color: directionColor[row.direction],
                    fontWeight: row.regression ? 700 : undefined,
                    whiteSpace: "nowrap",
                  }}
                >
                  {row.change}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </Panel>
  );
}

function EvaluatorTable({
  evaluators,
}: {
  evaluators: EvaluatorComparison[];
}) {
  return (
    <Panel title="Evaluators">
      {evaluators.length === 0 ? (
        <Typography color="text.secondary">No evaluator results.</Typography>
      ) : (
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Evaluator</TableCell>
                <TableCell>Average score</TableCell>
                <TableCell>Pass rate</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {evaluators.map((item) => (
                <TableRow key={item.evaluator_name}>
                  <TableCell>
                    <Typography variant="body2" sx={{ fontWeight: 600 }}>
                      {item.evaluator_name}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      {item.baseline_sample_count} vs{" "}
                      {item.candidate_sample_count} samples
                    </Typography>
                  </TableCell>
                  <TableCell>
                    <BeforeAfter
                      baseline={item.baseline_average}
                      candidate={item.candidate_average}
                      delta={item.score_delta}
                      format={(n) => n.toFixed(2)}
                      scale={1}
                    />
                  </TableCell>
                  <TableCell>
                    <BeforeAfter
                      baseline={item.baseline_pass_rate}
                      candidate={item.candidate_pass_rate}
                      delta={item.pass_rate_delta}
                      format={(n) => `${Math.round(n)}%`}
                      deltaFormat={(n) => `${Math.round(n)} pts`}
                      scale={100}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Panel>
  );
}

/** "0.90 → 0.00 (−0.90)" with a pair of bars for scale. */
function BeforeAfter({
  baseline,
  candidate,
  delta,
  format,
  deltaFormat = format,
  scale,
}: {
  baseline: number | null;
  candidate: number | null;
  delta: number | null;
  format: (n: number) => string;
  deltaFormat?: (n: number) => string;
  scale: number;
}) {
  const show = (n: number | null) => (n === null ? "—" : format(n));

  return (
    <Box sx={{ minWidth: 140 }}>
      <Typography variant="body2" sx={{ whiteSpace: "nowrap" }}>
        {show(baseline)} → <strong>{show(candidate)}</strong>{" "}
        <Box
          component="span"
          sx={{ color: directionColor[direction(delta, true)] }}
        >
          ({formatSigned(delta, deltaFormat)})
        </Box>
      </Typography>
      <Bar value={baseline} scale={scale} color={chartColors.baseline} />
      <Bar value={candidate} scale={scale} color={chartColors.candidate} />
    </Box>
  );
}

function Bar({
  value,
  scale,
  color,
}: {
  value: number | null;
  scale: number;
  color: string;
}) {
  const width = value === null ? 0 : Math.min(1, Math.max(0, value / scale));

  return (
    <Box sx={{ height: 4, bgcolor: "action.hover", borderRadius: 2, mt: 0.5 }}>
      <Box
        sx={{
          height: "100%",
          width: `${width * 100}%`,
          bgcolor: color,
          borderRadius: 2,
        }}
      />
    </Box>
  );
}

function OperationalRegressions({
  items,
}: {
  items: OperationalRegressionItem[];
}) {
  return (
    <Box component="section" aria-labelledby="operational-heading">
      <SectionHeading id="operational-heading" count={items.length}>
        Operational regressions
      </SectionHeading>

      {items.length === 0 ? (
        <Alert severity="success">
          Average latency and estimated cost are within their thresholds.
        </Alert>
      ) : (
        <Box
          sx={{
            display: "grid",
            gap: 2,
            gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          }}
        >
          {items.map((item) => (
            <Card
              key={item.metric}
              sx={{ borderLeft: 4, borderColor: "error.main" }}
            >
              <CardContent>
                <Typography color="text.secondary" variant="body2">
                  {operationalMetricLabel(item.metric)}
                </Typography>
                <Typography variant="h5" sx={{ fontWeight: 700, my: 1 }}>
                  {formatOperationalValue(item.metric, item.baseline_value)}
                  {" → "}
                  {formatOperationalValue(item.metric, item.candidate_value)}
                </Typography>
                <Stack direction="row" spacing={1} sx={{ mb: 1 }}>
                  <Chip
                    size="small"
                    color="error"
                    label={formatSigned(
                      item.change_percentage,
                      (n) => `${Math.round(n * 10) / 10}%`
                    )}
                  />
                  <Chip
                    size="small"
                    variant="outlined"
                    label={`threshold ${item.threshold_percentage}%`}
                  />
                </Stack>
                <Typography variant="caption" color="text.secondary">
                  {item.reason}
                </Typography>
              </CardContent>
            </Card>
          ))}
        </Box>
      )}
    </Box>
  );
}

function QualityChanges({
  regressions,
  improvements,
  evaluatorNames: allEvaluators,
  details,
  outputs,
}: {
  regressions: RegressionItem[];
  improvements: RegressionItem[];
  evaluatorNames: string[];
  details: ResultDetails;
  outputs: Map<string, ExampleComparison>;
}) {
  const [tab, setTab] = useState<"regressions" | "improvements">(
    "regressions"
  );
  const [evaluator, setEvaluator] = useState<string | null>(null);
  const [limit, setLimit] = useState(PAGE_SIZE);

  const items = tab === "regressions" ? regressions : improvements;

  const evaluatorNames = useMemo(
    () => [...new Set(items.map((item) => item.evaluator_name))].sort(),
    [items]
  );

  const groups = useMemo(
    () =>
      groupByExample(
        evaluator
          ? items.filter((item) => item.evaluator_name === evaluator)
          : items
      ),
    [items, evaluator]
  );

  // Every change for each example, whichever tab or evaluator filter
  // is selected, so a row always shows all of its evaluators.
  const changesByExample = useMemo(() => {
    const map = new Map<string, RegressionItem[]>();
    for (const item of [...regressions, ...improvements]) {
      const list = map.get(item.dataset_example_id) ?? [];
      list.push(item);
      map.set(item.dataset_example_id, list);
    }
    return map;
  }, [regressions, improvements]);

  function selectTab(value: "regressions" | "improvements") {
    setTab(value);
    setEvaluator(null);
    setLimit(PAGE_SIZE);
  }

  return (
    <Box component="section" aria-labelledby="quality-heading">
      <SectionHeading id="quality-heading" count={regressions.length}>
        Quality changes
      </SectionHeading>

      <Tabs
        value={tab}
        onChange={(_, value) => selectTab(value)}
        sx={{ mb: 2 }}
      >
        <Tab value="regressions" label={`Regressions (${regressions.length})`} />
        <Tab value="improvements" label={`Improvements (${improvements.length})`} />
      </Tabs>

      {items.length === 0 ? (
        <Alert severity={tab === "regressions" ? "success" : "info"}>
          {tab === "regressions"
            ? "No evaluator scores regressed beyond the threshold."
            : "No evaluator scores improved beyond the threshold."}
        </Alert>
      ) : (
        <Stack spacing={2}>
          {evaluatorNames.length > 1 && (
            <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: "wrap" }}>
              <Chip
                label={`All evaluators (${items.length})`}
                color={evaluator === null ? "primary" : "default"}
                onClick={() => setEvaluator(null)}
              />
              {evaluatorNames.map((name) => (
                <Chip
                  key={name}
                  label={`${name} (${
                    items.filter((i) => i.evaluator_name === name).length
                  })`}
                  color={evaluator === name ? "primary" : "default"}
                  onClick={() => {
                    setEvaluator(name);
                    setLimit(PAGE_SIZE);
                  }}
                />
              ))}
            </Stack>
          )}

          <Typography variant="body2" color="text.secondary">
            {plural(groups.length, "example")}, most evaluators changed first.
            Expand one to compare the outputs. A filled chip means the
            verdict flipped, an outlined chip means only the score moved
            beyond the threshold, and a grey chip means unchanged.
          </Typography>

          <Box>
            {groups.slice(0, limit).map((group) => (
              <ExampleChangeRow
                key={group.exampleId}
                exampleId={group.exampleId}
                rows={evaluatorRows(
                  allEvaluators,
                  changesByExample.get(group.exampleId) ?? group.items,
                  details.baseline.get(group.exampleId),
                  details.candidate.get(group.exampleId)
                )}
                example={details.examples.get(group.exampleId)}
                output={outputs.get(group.exampleId)}
              />
            ))}
          </Box>

          {groups.length > limit && (
            <Button onClick={() => setLimit(limit + PAGE_SIZE)}>
              Show {Math.min(PAGE_SIZE, groups.length - limit)} more of{" "}
              {groups.length - limit}
            </Button>
          )}
        </Stack>
      )}
    </Box>
  );
}

function ExampleChangeRow({
  exampleId,
  rows,
  example,
  output,
}: {
  exampleId: string;
  rows: EvaluatorRow[];
  example: Example | undefined;
  output: ExampleComparison | undefined;
}) {
  const inputKey = example
    ? sortInputKeys(Object.keys(example.input))[0]
    : undefined;
  const question =
    example && inputKey ? formatCellValue(example.input[inputKey]) : "";

  return (
    <Accordion disableGutters slotProps={{ transition: { unmountOnExit: true } }}>
      <AccordionSummary expandIcon={<ExpandMoreIcon />}>
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: { xs: "1fr", md: "minmax(0, 1fr) auto" },
            gap: 1.5,
            width: "100%",
            alignItems: "center",
            pr: 1,
          }}
        >
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ fontWeight: 600 }}>
              {example?.external_id ?? exampleId}
            </Typography>
            {question && (
              <Typography
                variant="body2"
                color="text.secondary"
                noWrap
                title={question}
              >
                {question}
              </Typography>
            )}
          </Box>
          <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: "wrap" }}>
            {rows.map((row) => (
              <ScoreChange key={row.evaluator_name} row={row} />
            ))}
          </Stack>
        </Box>
      </AccordionSummary>

      <AccordionDetails>
        <Stack spacing={2}>
          <Box
            sx={{
              display: "grid",
              gap: 2,
              gridTemplateColumns: { xs: "1fr", md: "1fr 1fr 1fr" },
            }}
          >
            <TextPanel label="Reference answer" value={example?.reference_answer} />
            <TextPanel label="Baseline output" value={output?.baseline_output} />
            <TextPanel
              label="Candidate output"
              value={output?.candidate_output}
              highlight
            />
          </Box>

          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Evaluator</TableCell>
                <TableCell>Score</TableCell>
                <TableCell>Verdict</TableCell>
                <TableCell>Reason</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((row) => (
                <TableRow
                  key={row.evaluator_name}
                  sx={
                    row.changed
                      ? undefined
                      : { "& td": { color: "text.disabled" } }
                  }
                >
                  <TableCell>{row.evaluator_name}</TableCell>
                  <TableCell sx={{ whiteSpace: "nowrap" }}>
                    {formatScore(row.baseline_score)} →{" "}
                    {formatScore(row.candidate_score)}{" "}
                    <Box
                      component="span"
                      sx={
                        row.changed
                          ? { color: directionColor[direction(row.score_delta, true)] }
                          : undefined
                      }
                    >
                      ({formatSigned(row.score_delta, (n) => n.toFixed(2))})
                    </Box>
                  </TableCell>
                  <TableCell sx={{ whiteSpace: "nowrap" }}>
                    {verdict(row.baseline_passed)} →{" "}
                    {verdict(row.candidate_passed)}
                  </TableCell>
                  <TableCell>{row.reason}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Stack>
      </AccordionDetails>
    </Accordion>
  );
}

function ScoreChange({ row }: { row: EvaluatorRow }) {
  const label = `${row.evaluator_name} ${formatScore(
    row.baseline_score
  )} → ${formatScore(row.candidate_score)}`;

  if (!row.changed) {
    return (
      <Chip
        size="small"
        variant="outlined"
        label={label}
        title={row.reason}
        sx={{ color: "text.disabled", borderColor: "divider" }}
      />
    );
  }

  const flipped =
    row.baseline_passed !== null &&
    row.candidate_passed !== null &&
    row.baseline_passed !== row.candidate_passed;
  const worse = direction(row.score_delta, true) === "worse";

  return (
    <Chip
      size="small"
      variant={flipped ? "filled" : "outlined"}
      color={worse ? "error" : "success"}
      label={label}
      title={row.reason}
    />
  );
}

function TextPanel({
  label,
  value,
  highlight = false,
}: {
  label: string;
  value: string | null | undefined;
  highlight?: boolean;
}) {
  return (
    <Box
      sx={{
        border: 1,
        borderColor: highlight ? "primary.main" : "divider",
        borderRadius: 1,
        p: 1.5,
        minWidth: 0,
      }}
    >
      <Typography variant="caption" color="text.secondary">
        {label}
      </Typography>
      <Typography
        sx={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}
        color={value ? "text.primary" : "text.secondary"}
      >
        {value || "None"}
      </Typography>
    </Box>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <CardContent>
        <Typography variant="h6" sx={{ mb: 1 }}>
          {title}
        </Typography>
        {children}
      </CardContent>
    </Card>
  );
}

function SectionHeading({
  id,
  count,
  children,
}: {
  id: string;
  count: number;
  children: ReactNode;
}) {
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "center", mb: 2 }}>
      <Typography id={id} variant="h6">
        {children}
      </Typography>
      <Chip
        size="small"
        label={count}
        color={count > 0 ? "error" : "success"}
      />
    </Stack>
  );
}

function verdict(passed: boolean | null): string {
  return passed === null ? "no verdict" : passed ? "pass" : "fail";
}

function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}
