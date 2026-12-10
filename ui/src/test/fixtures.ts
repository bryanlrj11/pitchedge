// Small API responses in the shapes the showcase API returns (see showcase/src/pitchedge/api/schemas.py).
const grid = Array.from({ length: 11 }, (_, h) => Array.from({ length: 11 }, (_, a) => (h + a < 6 ? 1 / 21 : 0)));

export const leagues = [
  { league_id: 1, name: "Northern Premier", utc_offset_hours: 0, teams: 20 },
  { league_id: 3, name: "Coastal League", utc_offset_hours: 8, teams: 18 },
];

const summary = {
  match_id: 42,
  league_id: 1,
  league: "Northern Premier",
  season: 4,
  round: 7,
  kickoff_utc: "2024-03-02T15:00:00Z",
  status: "finished",
  home: "Ashford Rovers",
  away: "Bexley Town",
  ft_home: 2,
  ft_away: 1,
  model: "dixon_coles",
  p_model: [0.48, 0.27, 0.25],
  p_close: [0.5, 0.26, 0.24],
};

export const matches = { items: [summary], total: 1, limit: 50, offset: 0 };

export const match = {
  ...summary,
  ht_home: 1,
  ht_away: 0,
  grid,
  markets: { "1x2": [0.48, 0.27, 0.25], "over_under_2.5": [0.55, 0.45], btts: [0.52, 0.48] },
  models: { dixon_coles: [0.48, 0.27, 0.25], lightgbm: [0.51, 0.26, 0.23] },
  market: { open_shin: [0.47, 0.28, 0.25], close_shin: [0.5, 0.26, 0.24], ou25_close_shin: [0.53, 0.47] },
  features: { elo_diff: 41.5, rest_home: 6, rest_away: null },
  events: [{ minute: 23, kind: "goal", team: "Ashford Rovers", player: "J. Doe" }],
  lineups: { "Ashford Rovers": [{ player_id: 1, name: "J. Doe", starter: true }] },
  stats: { away: { shots: 9 }, home: { shots: 14 } }, // API order is not guaranteed
};

const row = (model: string, metric: string, value: number, extra: object = {}) => ({
  model,
  season: 0,
  metric,
  value,
  ci_lo: null,
  ci_hi: null,
  n: 5000,
  detail: {},
  ...extra,
});

export const report = {
  rows: [
    row("lightgbm", "rps", 0.2131),
    row("lightgbm", "log_loss", 0.985),
    row("lightgbm", "rps_vs_close", 0.0036, { ci_lo: 0.0021, ci_hi: 0.0051 }),
    row("lightgbm", "residual_vs_close", -0.4, { detail: { z: -0.4, verdict: "NO SIGNAL" } }),
    row("lightgbm", "calibration_home", 0.97, {
      detail: { slope: 0.97, intercept: 0.01, bins: [{ lo: 0.2, hi: 0.4, n: 500, mean_p: 0.3, freq: 0.31 }] },
    }),
    row("market_close_shin", "rps", 0.2095),
    row("lightgbm", "rps", 0.2201, { season: 4 }),
  ],
};

export const runs = [
  {
    run_id: 9,
    stage: "ingest",
    started_at: "2026-12-10T01:00:00Z",
    ended_at: "2026-12-10T01:03:43Z",
    status: "ok",
    rows_in: 35985,
    rows_out: 7200,
    detail: {},
  },
];

export const quality = {
  checks: [
    { check_name: "no_duplicate_fixtures", severity: "error", passed: true, detail: "0 duplicates", checked_at: "2026-12-10T01:04:00Z" },
    { check_name: "odds_overround_range", severity: "warning", passed: false, detail: "3 prices outside 1.00-1.20", checked_at: "2026-12-10T01:04:00Z" },
  ],
  name_review: [{ league_id: 3, label: "Bexley T.", first_seen: "2026-12-10T01:02:00Z", resolved_team_id: null }],
  collector: {
    runs: [
      { requests: 305, retries: 4, rate_limited: 3, errors: 1, not_found: 0, blocked: 0, fixtures_fetched: 12, started_at: "2026-12-10T01:01:00Z" },
      { requests: 35680, retries: 713, rate_limited: 370, errors: 340, not_found: 271, blocked: 0, fixtures_fetched: 7200, started_at: "2026-12-10T01:00:00Z" },
    ],
  },
};

/** A fetch stand-in that answers by path. Unknown paths get a 404. */
export function fakeFetch(routes: Record<string, unknown>): typeof fetch {
  return (async (input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://ui.test");
    const key = url.pathname.replace(/^\/api/, "");
    if (!(key in routes)) return new Response("not found", { status: 404 });
    return new Response(JSON.stringify(routes[key]), { status: 200, headers: { "content-type": "application/json" } });
  }) as typeof fetch;
}
