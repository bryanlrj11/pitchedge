import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { leaguesQuery, matchesQuery, PAGE_SIZE, type MatchFilter } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmtTime, toPct } from "@/lib/format";
import { Status } from "@/pages/common";

function readFilter(sp: URLSearchParams): MatchFilter {
  const f: MatchFilter = { offset: Number(sp.get("offset") ?? 0) };
  if (sp.get("league")) f.league = Number(sp.get("league"));
  if (sp.get("season")) f.season = Number(sp.get("season"));
  if (sp.get("status")) f.status = sp.get("status")!;
  return f;
}

export default function Matches() {
  const [sp, setSp] = useSearchParams();
  const filter = readFilter(sp);
  const leagues = useQuery(leaguesQuery());
  const page = useQuery(matchesQuery(filter));

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(sp);
    if (value) next.set(key, value);
    else next.delete(key);
    next.delete("offset");
    setSp(next);
  };
  const go = (offset: number) => {
    const next = new URLSearchParams(sp);
    next.set("offset", String(offset));
    setSp(next);
  };

  const total = page.data?.total ?? 0;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Matches</CardTitle>
        <CardDescription>
          Model forecast (Dixon–Coles) against the closing price with the margin removed (Shin). Home / draw / away.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Select aria-label="League" value={sp.get("league") ?? ""} onChange={(e) => set("league", e.target.value)}>
            <option value="">All leagues</option>
            {leagues.data?.map((l) => (
              <option key={l.league_id} value={l.league_id}>
                {l.name}
              </option>
            ))}
          </Select>
          <Select aria-label="Season" value={sp.get("season") ?? ""} onChange={(e) => set("season", e.target.value)}>
            <option value="">All seasons</option>
            {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
              <option key={s} value={s}>
                Season {s}
              </option>
            ))}
          </Select>
          <Select aria-label="Status" value={sp.get("status") ?? ""} onChange={(e) => set("status", e.target.value)}>
            <option value="">Any status</option>
            <option value="finished">Finished</option>
            <option value="scheduled">Scheduled</option>
            <option value="postponed">Postponed</option>
          </Select>
          <span className="ml-auto text-muted-foreground">
            {total.toLocaleString("en-US")} matches
          </span>
        </div>
        {page.isError && <p className="text-bad">Could not load matches: {String(page.error)}</p>}
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Kick-off (UTC)</TableHead>
              <TableHead>League</TableHead>
              <TableHead>Match</TableHead>
              <TableHead className="text-center">Score</TableHead>
              <TableHead className="text-right">Model H / D / A</TableHead>
              <TableHead className="text-right">Close H / D / A</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {page.data?.items.map((m) => (
              <TableRow key={m.match_id}>
                <TableCell className="tabular-nums">{fmtTime(m.kickoff_utc)}</TableCell>
                <TableCell>
                  {m.league} <span className="text-muted-foreground">S{m.season} R{m.round}</span>
                </TableCell>
                <TableCell>
                  <Link className="font-medium underline-offset-2 hover:underline" to={`/match/${m.match_id}`}>
                    {m.home} v {m.away}
                  </Link>
                </TableCell>
                <TableCell className="text-center tabular-nums">
                  {m.ft_home !== null ? `${m.ft_home} – ${m.ft_away}` : <Status status={m.status} />}
                </TableCell>
                <TableCell className="text-right tabular-nums">{m.p_model?.map((p) => toPct(p)).join(" / ") ?? "–"}</TableCell>
                <TableCell className="text-right tabular-nums">{m.p_close?.map((p) => toPct(p)).join(" / ") ?? "–"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <div className="flex items-center justify-end gap-2 text-sm">
          <Button size="sm" disabled={filter.offset === 0} onClick={() => go(Math.max(0, filter.offset - PAGE_SIZE))}>
            <ChevronLeft className="size-4" /> Previous
          </Button>
          <span className="tabular-nums text-muted-foreground">
            {total ? `${filter.offset + 1}–${Math.min(filter.offset + PAGE_SIZE, total)}` : "0"}
          </span>
          <Button size="sm" disabled={filter.offset + PAGE_SIZE >= total} onClick={() => go(filter.offset + PAGE_SIZE)}>
            Next <ChevronRight className="size-4" />
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
