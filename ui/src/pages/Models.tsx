import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ReferenceLine,
} from "recharts";

import { reportQuery, type EvalRow } from "@/api";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { reliabilityPoints, signed, toNum } from "@/lib/format";
import { Failed, Loading } from "@/pages/common";

const COLUMNS: [string, string][] = [
  ["rps", "RPS"],
  ["log_loss", "Log loss"],
  ["ou25_log_loss", "O/U 2.5 LL"],
  ["btts_log_loss", "BTTS LL"],
  ["exact_ll", "Exact-score LL"],
  ["kl_truth", "KL from truth"],
];

const isMarket = (m: string) => m.startsWith("market_");

/** model -> metric -> row, for one season (0 = all test seasons pooled). */
export function pivot(rows: EvalRow[], season: number): Map<string, Map<string, EvalRow>> {
  const out = new Map<string, Map<string, EvalRow>>();
  for (const r of rows) {
    if (r.season !== season) continue;
    if (!out.has(r.model)) out.set(r.model, new Map());
    out.get(r.model)!.set(r.metric, r);
  }
  return new Map([...out].sort(([, a], [, b]) => (a.get("rps")?.value ?? 9) - (b.get("rps")?.value ?? 9)));
}

function Verdict({ row }: { row: EvalRow | undefined }) {
  if (!row?.detail.verdict) return <>–</>;
  const adds = row.detail.verdict === "ADDS INFO";
  return (
    <Badge variant={adds ? "good" : "muted"} title={`z = ${row.detail.z?.toFixed(2)}`}>
      {row.detail.verdict}
    </Badge>
  );
}

export default function Models() {
  const q = useQuery(reportQuery());
  const [calModel, setCalModel] = useState<string | null>(null);
  if (q.isPending) return <Loading what="model report" />;
  if (q.isError) return <Failed what="model report" error={q.error} />;

  const pooled = pivot(q.data.rows, 0);
  const seasons = [...new Set(q.data.rows.map((r) => r.season).filter((s) => s > 0))].sort((a, b) => a - b);
  const bySeason = new Map(seasons.map((s) => [s, pivot(q.data.rows, s)]));
  const models = [...pooled.keys()];
  const chart = models
    .filter((m) => pooled.get(m)?.get("rps"))
    .map((m) => ({ model: m, rps: pooled.get(m)!.get("rps")!.value, market: isMarket(m) }));
  const calibrated = models.filter((m) => pooled.get(m)?.get("calibration_home"));
  const shown = calModel ?? calibrated[0];
  const cal = shown ? pooled.get(shown)?.get("calibration_home") : undefined;
  const points = reliabilityPoints(cal?.detail.bins);

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader>
          <CardTitle>Model report</CardTitle>
          <CardDescription>
            Walk-forward test seasons, pooled. Lower is better for every score. “vs close” is the model's RPS minus the
            closing price's on the same matches, with a 95% bootstrap interval: above zero means the market was more
            accurate.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Model</TableHead>
                {COLUMNS.map(([, label]) => (
                  <TableHead key={label} className="text-right">
                    {label}
                  </TableHead>
                ))}
                <TableHead className="text-right">vs close (RPS)</TableHead>
                <TableHead className="text-right">Calib. slope</TableHead>
                <TableHead>Residual test</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[...pooled].map(([model, m]) => {
                const vs = m.get("rps_vs_close");
                return (
                  <TableRow key={model}>
                    <TableCell className={`font-mono text-xs ${isMarket(model) ? "text-muted-foreground" : ""}`}>
                      {model}
                    </TableCell>
                    {COLUMNS.map(([metric]) => (
                      <TableCell key={metric} className="text-right tabular-nums">
                        {toNum(m.get(metric)?.value)}
                      </TableCell>
                    ))}
                    <TableCell className="text-right tabular-nums">
                      {vs ? (
                        <>
                          {signed(vs.value)}{" "}
                          <span className="text-muted-foreground">
                            [{toNum(vs.ci_lo)}, {toNum(vs.ci_hi)}]
                          </span>
                        </>
                      ) : (
                        "–"
                      )}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{toNum(m.get("calibration_home")?.detail.slope, 2)}</TableCell>
                    <TableCell>
                      <Verdict row={m.get("residual_vs_close")} />
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>RPS, all test seasons</CardTitle>
            <CardDescription>Models in blue, market benchmarks in grey. Lower is better.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={40 + chart.length * 28} initialDimension={{ width: 480, height: 240 }}>
              <ScatterChart margin={{ left: 40, right: 16 }}>
                <CartesianGrid horizontal={false} stroke="var(--border)" />
                <XAxis
                  type="number"
                  dataKey="rps"
                  name="RPS"
                  domain={["dataMin - 0.001", "dataMax + 0.001"]}
                  tickFormatter={(v: number) => v.toFixed(3)}
                />
                <YAxis type="category" dataKey="model" width={130} tick={{ fontSize: 11 }} allowDuplicatedCategory={false} reversed />
                <Tooltip formatter={(v) => (typeof v === "number" ? v.toFixed(4) : String(v))} />
                <Scatter name="market" data={chart.filter((d) => d.market)} fill="var(--chart-muted)" isAnimationActive={false} />
                <Scatter name="model" data={chart.filter((d) => !d.market)} fill="var(--chart-1)" isAnimationActive={false} />
              </ScatterChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              Calibration, home win
              <Select aria-label="Model" className="ml-auto" value={shown ?? ""} onChange={(e) => setCalModel(e.target.value)}>
                {calibrated.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </Select>
            </CardTitle>
            <CardDescription>
              Forecast against observed frequency in ten equal-count bins; on the diagonal = calibrated. Slope{" "}
              {toNum(cal?.detail.slope, 2)}, intercept {toNum(cal?.detail.intercept, 2)}.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260} initialDimension={{ width: 480, height: 260 }}>
              <ScatterChart margin={{ left: 0, right: 16, top: 8 }}>
                <CartesianGrid stroke="var(--border)" />
                <XAxis type="number" dataKey="forecast" name="forecast" domain={[0, 1]} tickFormatter={(v: number) => `${v * 100}%`} />
                <YAxis type="number" dataKey="observed" name="observed" domain={[0, 1]} tickFormatter={(v: number) => `${v * 100}%`} />
                <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="var(--chart-muted)" strokeDasharray="4 4" />
                <Tooltip formatter={(v) => `${(Number(v) * 100).toFixed(1)}%`} />
                <Scatter data={points} fill="var(--chart-1)" isAnimationActive={false} />
              </ScatterChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {seasons.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>RPS by test season</CardTitle>
            <CardDescription>Each season is forecast by models trained only on the seasons before it.</CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Model</TableHead>
                  {seasons.map((s) => (
                    <TableHead key={s} className="text-right">
                      Season {s}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {models.map((model) => (
                  <TableRow key={model}>
                    <TableCell className="font-mono text-xs">{model}</TableCell>
                    {seasons.map((s) => (
                      <TableCell key={s} className="text-right tabular-nums">
                        {toNum(bySeason.get(s)?.get(model)?.get("rps")?.value)}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
