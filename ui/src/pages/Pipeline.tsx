import { useQuery } from "@tanstack/react-query";
import { CircleCheck, CircleX } from "lucide-react";

import { qualityQuery, runsQuery, type CollectorRun } from "@/api";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmtTime } from "@/lib/format";
import { Failed, Loading } from "@/pages/common";

const COLLECTOR: [keyof Omit<CollectorRun, "started_at">, string][] = [
  ["requests", "Requests"],
  ["retries", "Retries"],
  ["rate_limited", "Rate-limited"],
  ["errors", "Errors"],
];

const n = (x: number | null) => (x === null ? "–" : x.toLocaleString("en-US"));

function seconds(start: string, end: string | null): string {
  if (!end) return "running";
  return `${((Date.parse(end) - Date.parse(start)) / 1000).toFixed(1)} s`;
}

function Pass({ ok }: { ok: boolean }) {
  return ok ? (
    <Badge variant="good">
      <CircleCheck className="size-3" /> pass
    </Badge>
  ) : (
    <Badge variant="bad">
      <CircleX className="size-3" /> fail
    </Badge>
  );
}

export default function Pipeline() {
  const runs = useQuery(runsQuery());
  const quality = useQuery(qualityQuery());

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader>
          <CardTitle>Pipeline runs</CardTitle>
          <CardDescription>Every stage logs its start, end, status and row counts.</CardDescription>
        </CardHeader>
        <CardContent>
          {runs.isPending && <Loading what="runs" />}
          {runs.isError && <Failed what="runs" error={runs.error} />}
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Run</TableHead>
                <TableHead>Stage</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Started (UTC)</TableHead>
                <TableHead className="text-right">Took</TableHead>
                <TableHead className="text-right">Rows in</TableHead>
                <TableHead className="text-right">Rows out</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {runs.data?.map((r) => (
                <TableRow key={r.run_id}>
                  <TableCell className="tabular-nums">{r.run_id}</TableCell>
                  <TableCell className="font-mono text-xs">{r.stage}</TableCell>
                  <TableCell>
                    <Badge variant={r.status === "ok" ? "good" : r.status === "running" ? "muted" : "bad"}>{r.status}</Badge>
                  </TableCell>
                  <TableCell className="tabular-nums">{fmtTime(r.started_at)}</TableCell>
                  <TableCell className="text-right tabular-nums">{seconds(r.started_at, r.ended_at)}</TableCell>
                  <TableCell className="text-right tabular-nums">{n(r.rows_in)}</TableCell>
                  <TableCell className="text-right tabular-nums">{n(r.rows_out)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {quality.isPending && <Loading what="quality report" />}
      {quality.isError && <Failed what="quality report" error={quality.error} />}
      {quality.data && (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Data-quality checks</CardTitle>
              <CardDescription>An error-level failure stops the pipeline; warnings are reported only.</CardDescription>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Check</TableHead>
                    <TableHead>Severity</TableHead>
                    <TableHead>Result</TableHead>
                    <TableHead>Detail</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {quality.data.checks.map((c) => (
                    <TableRow key={c.check_name}>
                      <TableCell className="font-mono text-xs">{c.check_name}</TableCell>
                      <TableCell>{c.severity}</TableCell>
                      <TableCell>
                        <Pass ok={c.passed} />
                      </TableCell>
                      <TableCell className="text-muted-foreground whitespace-normal">{c.detail}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
          <div className="flex flex-col gap-4">
            <Card>
              <CardHeader>
                <CardTitle>Collector</CardTitle>
                <CardDescription>Collection runs against the provider, newest first.</CardDescription>
              </CardHeader>
              <CardContent>
<Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Started</TableHead>
                      {COLLECTOR.map(([, label]) => (
                        <TableHead key={label} className="text-right">
                          {label}
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {quality.data.collector.runs.map((r) => (
                      <TableRow key={r.started_at}>
                        <TableCell className="tabular-nums">{fmtTime(r.started_at).slice(11)}</TableCell>
                        {COLLECTOR.map(([k]) => (
                          <TableCell key={k} className="text-right tabular-nums">
                            {n(r[k] ?? null)}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                <p className="mt-2 text-xs text-muted-foreground">
                  The second run only asks for what changed since the first, so it makes far fewer requests.
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Team names to review</CardTitle>
                <CardDescription>Labels the resolver could not match with confidence.</CardDescription>
              </CardHeader>
              <CardContent>
                {quality.data.name_review.length === 0 && <p className="text-sm text-muted-foreground">Nothing to review.</p>}
                <ul className="text-sm">
                  {quality.data.name_review.map((r) => (
                    <li key={`${r.league_id}-${r.label}`}>
                      {r.label} <span className="text-muted-foreground">league {r.league_id}</span>{" "}
                      {r.resolved_team_id === null ? <Badge variant="muted">open</Badge> : <Badge variant="good">resolved</Badge>}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
