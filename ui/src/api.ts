/** Typed client for the read-only showcase API (proxied at /api in dev). */
import { queryOptions } from "@tanstack/react-query";

import type { Bin } from "@/lib/format";

export type Triple = [number, number, number];

export interface League {
  league_id: number;
  name: string;
  utc_offset_hours: number;
  teams: number;
}

export interface MatchSummary {
  match_id: number;
  league_id: number;
  league: string;
  season: number;
  round: number;
  kickoff_utc: string;
  status: string;
  home: string;
  away: string;
  ft_home: number | null;
  ft_away: number | null;
  model: string | null;
  p_model: Triple | null;
  p_close: Triple | null;
}

export interface MatchPage {
  items: MatchSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface MatchDetail extends MatchSummary {
  ht_home: number | null;
  ht_away: number | null;
  grid: number[][] | null;
  markets: Record<string, number[]>;
  models: Record<string, number[]>;
  market: Record<string, number[]>;
  features: Record<string, number | null>;
  events: { minute: number; kind: string; team: string; player: string | null }[];
  lineups: Record<string, { player_id: number; name: string; starter: boolean }[]>;
  stats: Record<string, Record<string, number | null>>;
}

export interface EvalRow {
  model: string;
  season: number;
  metric: string;
  value: number;
  ci_lo: number | null;
  ci_hi: number | null;
  n: number;
  detail: { z?: number; verdict?: string; slope?: number; intercept?: number; bins?: Bin[] };
}

export interface PipelineRun {
  run_id: number;
  stage: string;
  started_at: string;
  ended_at: string | null;
  status: string;
  rows_in: number | null;
  rows_out: number | null;
  detail: Record<string, unknown>;
}

export interface QualityReport {
  checks: { check_name: string; severity: string; passed: boolean; detail: string; checked_at: string }[];
  name_review: { league_id: number; label: string; first_seen: string; resolved_team_id: number | null }[];
  collector: { runs: CollectorRun[] };
}

/** One collector run, newest first: request counts and what went wrong on the way. */
export interface CollectorRun {
  started_at: string;
  requests: number;
  fixtures_fetched?: number;
  retries?: number;
  rate_limited?: number;
  errors?: number;
  not_found?: number;
  blocked?: number;
}

export async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`/api${path}`);
  if (!res.ok) throw new Error(`GET ${path} failed: ${res.status}`);
  return (await res.json()) as T;
}

export interface MatchFilter {
  league?: number;
  season?: number;
  status?: string;
  offset: number;
}

export const PAGE_SIZE = 50;

export const leaguesQuery = () => queryOptions({ queryKey: ["leagues"], queryFn: () => getJson<League[]>("/leagues") });

export const matchesQuery = (f: MatchFilter) =>
  queryOptions({
    queryKey: ["matches", f],
    queryFn: () => {
      const q = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(f.offset) });
      if (f.league !== undefined) q.set("league", String(f.league));
      if (f.season !== undefined) q.set("season", String(f.season));
      if (f.status) q.set("status", f.status);
      return getJson<MatchPage>(`/matches?${q}`);
    },
  });

export const matchQuery = (id: number) =>
  queryOptions({ queryKey: ["match", id], queryFn: () => getJson<MatchDetail>(`/matches/${id}`) });

export const reportQuery = () =>
  queryOptions({ queryKey: ["report"], queryFn: () => getJson<{ rows: EvalRow[] }>("/models/report") });

export const runsQuery = () =>
  queryOptions({ queryKey: ["runs"], queryFn: () => getJson<PipelineRun[]>("/pipeline/runs") });

export const qualityQuery = () =>
  queryOptions({ queryKey: ["quality"], queryFn: () => getJson<QualityReport>("/pipeline/quality") });
