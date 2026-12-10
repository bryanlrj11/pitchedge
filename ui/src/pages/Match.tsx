import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { matchQuery, type MatchDetail } from "@/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmtTime, gridToCells, toPct } from "@/lib/format";
import { Failed, Loading, Status } from "@/pages/common";

const MARKET_LABELS: Record<string, string[]> = {
  "1x2": ["Home", "Draw", "Away"],
  "over_under_2.5": ["Over 2.5", "Under 2.5"],
  btts: ["Both score", "Not both"],
  "ah_home_-0.5": ["Home −0.5", "Away +0.5"],
  "ah_home_+0.5": ["Home +0.5", "Away −0.5"],
};

function ProbTable({
  title,
  rows,
  heads = ["Home", "Draw", "Away"],
}: {
  title: string;
  rows: Record<string, number[]>;
  heads?: string[];
}) {
  if (Object.keys(rows).length === 0) return null;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{title}</TableHead>
          {heads.map((h) => (
            <TableHead key={h} className="text-right">
              {h}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {Object.entries(rows).map(([name, p]) => (
          <TableRow key={name}>
            <TableCell className="font-mono text-xs">{name}</TableCell>
            {p.map((x, i) => (
              <TableCell key={i} className="text-right tabular-nums">
                {toPct(x)}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

const pick = (rows: Record<string, number[]>, keep: (k: string) => boolean) =>
  Object.fromEntries(Object.entries(rows).filter(([k]) => keep(k)));

function Grid({ m }: { m: MatchDetail }) {
  const cells = gridToCells(m.grid, 6);
  if (!cells.length) return <p className="text-sm text-muted-foreground">No forecast for this match.</p>;
  const size = 6;
  return (
    <div className="overflow-x-auto">
      <table className="border-separate border-spacing-0.5 text-xs tabular-nums">
        <thead>
          <tr>
            <th className="p-1 text-left font-normal text-muted-foreground">
              {m.home} ↓ / {m.away} →
            </th>
            {Array.from({ length: size }, (_, a) => (
              <th key={a} className="w-14 p-1 font-medium">
                {a}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: size }, (_, h) => (
            <tr key={h}>
              <th className="p-1 text-right font-medium">{h}</th>
              {cells
                .filter((c) => c.home === h)
                .map((c) => {
                  const actual = c.home === m.ft_home && c.away === m.ft_away;
                  return (
                    <td
                      key={c.away}
                      data-testid="grid-cell"
                      title={`${c.home}–${c.away}: ${toPct(c.p, 2)}`}
                      className={`rounded p-1 text-center ${actual ? "ring-2 ring-foreground" : ""}`}
                      style={{ background: `color-mix(in oklab, var(--chart-1) ${Math.round(c.share * 85)}%, transparent)` }}
                    >
                      {toPct(c.p)}
                    </td>
                  );
                })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-xs text-muted-foreground">
        Scoreline probabilities from the selected model{m.ft_home !== null ? "; outlined cell = final score" : ""}.
      </p>
    </div>
  );
}

export default function Match() {
  const id = Number(useParams().id);
  const q = useQuery(matchQuery(id));
  if (q.isPending) return <Loading what="match" />;
  if (q.isError) return <Failed what="match" error={q.error} />;
  const m = q.data;
  const side = (t: string) => (t === "home" ? 0 : t === "away" ? 1 : 2);
  const teams = Object.keys(m.stats).sort((a, b) => side(a) - side(b));
  const statNames = [...new Set(teams.flatMap((t) => Object.keys(m.stats[t])))];

  return (
    <div className="flex flex-col gap-4">
      <Link to="/" className="text-sm text-muted-foreground hover:underline">
        ← All matches
      </Link>
      <Card>
        <CardHeader>
          <CardDescription>
            {m.league} · season {m.season} · round {m.round} · {fmtTime(m.kickoff_utc)} UTC
          </CardDescription>
          <CardTitle className="flex items-center gap-3 text-xl">
            <span>{m.home}</span>
            <span className="tabular-nums">{m.ft_home !== null ? `${m.ft_home} – ${m.ft_away}` : "v"}</span>
            <span>{m.away}</span>
            {m.ft_home === null && <Status status={m.status} />}
          </CardTitle>
          {m.ht_home !== null && (
            <CardDescription className="tabular-nums">
              Half-time {m.ht_home} – {m.ht_away}
            </CardDescription>
          )}
        </CardHeader>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Forecasts</CardTitle>
            <CardDescription>Every model's 1X2 probabilities next to the market's, margin removed.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ProbTable title="Model" rows={m.models} />
            <ProbTable title="Market" rows={pick(m.market, (k) => !k.startsWith("ou25_"))} />
            <ProbTable
              title="Market, goals"
              heads={["Over 2.5", "Under 2.5"]}
              rows={pick(m.market, (k) => k.startsWith("ou25_"))}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Scoreline grid</CardTitle>
            <CardDescription>
              {m.model ?? "Model"}: every market below is priced from this one grid.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Grid m={m} />
            <Table>
              <TableBody>
                {Object.entries(m.markets).map(([k, p]) => (
                  <TableRow key={k}>
                    {p.map((x, i) => (
                      <TableCell key={i} className="tabular-nums">
                        <span className="text-muted-foreground">{MARKET_LABELS[k]?.[i] ?? `${k} ${i}`}</span> {toPct(x)}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Events</CardTitle>
          </CardHeader>
          <CardContent>
            {m.events.length === 0 && <p className="text-sm text-muted-foreground">No events.</p>}
            <ul className="text-sm">
              {m.events.map((e, i) => (
                <li key={i} className="tabular-nums">
                  {e.minute}′ {e.kind} — {e.player ?? "?"} ({e.team})
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Starting line-ups</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 text-sm">
            {Object.entries(m.lineups).map(([team, players]) => (
              <div key={team}>
                <p className="font-medium">{team}</p>
                <ul>
                  {players
                    .filter((p) => p.starter)
                    .map((p) => (
                      <li key={p.player_id}>{p.name}</li>
                    ))}
                </ul>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Match stats</CardTitle>
            <CardDescription>Recorded after the final whistle.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead />
                  {teams.map((t) => (
                    <TableHead key={t} className="text-right">
                      {t}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {statNames.map((s) => (
                  <TableRow key={s}>
                    <TableCell>{s}</TableCell>
                    {teams.map((t) => (
                      <TableCell key={t} className="text-right tabular-nums">
                        {m.stats[t][s] ?? "–"}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <p className="text-sm font-medium">Model inputs, known before kick-off</p>
            <Table>
              <TableBody>
                {Object.entries(m.features).map(([k, v]) => (
                  <TableRow key={k}>
                    <TableCell className="font-mono text-xs">{k}</TableCell>
                    <TableCell className="text-right tabular-nums">{v === null ? "–" : Number(v.toFixed(3))}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
