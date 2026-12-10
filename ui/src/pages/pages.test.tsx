import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { leaguesQuery, matchQuery, matchesQuery, qualityQuery, reportQuery, runsQuery } from "@/api";
import * as fx from "@/test/fixtures";
import { renderPage } from "@/test/render";

import Match from "./Match";
import Matches from "./Matches";
import Models from "./Models";
import Pipeline from "./Pipeline";

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    fx.fakeFetch({
      "/leagues": fx.leagues,
      "/matches": fx.matches,
      "/matches/42": fx.match,
      "/models/report": fx.report,
      "/pipeline/runs": fx.runs,
      "/pipeline/quality": fx.quality,
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe("Matches page", () => {
  it("lists matches with model and closing probabilities and links to the match", async () => {
    const html = await renderPage(<Matches />, {
      path: "/",
      queries: [leaguesQuery(), matchesQuery({ offset: 0 })],
    });
    expect(html).toContain("Ashford Rovers");
    expect(html).toContain("Bexley Town");
    expect(html).toContain("48.0%");
    expect(html).toContain("50.0%");
    expect(html).toContain('href="/match/42"');
    expect(html).toContain("Coastal League");
  });
});

describe("Match page", () => {
  it("shows the score, every model, the market and the scoreline grid", async () => {
    const html = await renderPage(<Match />, {
      path: "/match/42",
      route: "/match/:id",
      queries: [matchQuery(42)],
    });
    expect(html).toContain("2 – 1");
    expect(html).toContain("lightgbm");
    expect(html).toContain("close_shin");
    expect(html).toContain("Over 2.5");
    expect(html).toContain("Market, goals"); // O/U prices get their own Over/Under table
    expect(html).toMatch(/Market, goals.*?Over 2.5.*?Under 2.5.*?ou25_close_shin.*?53.0%/s);
    expect(html).toContain('data-testid="grid-cell"');
    expect(html).toContain("J. Doe");
    expect(html).toMatch(/shots<\/td><td[^>]*>14<\/td><td[^>]*>9</); // home column first
  });
});

describe("Models page", () => {
  it("shows pooled metrics per model, the gap to the close with its interval, and the residual verdict", async () => {
    const html = await renderPage(<Models />, { path: "/models", queries: [reportQuery()] });
    expect(html).toContain("lightgbm");
    expect(html).toContain("0.2131");
    expect(html).toContain("market_close_shin");
    expect(html).toContain("+0.0036");
    expect(html).toContain("0.0021");
    expect(html).toContain("NO SIGNAL");
    expect(html).toContain("Season 4"); // per-season stability table
    expect(html).toContain("0.2201");
  });
});

describe("Pipeline page", () => {
  it("shows runs, quality checks with a text verdict, the name review queue and collector stats", async () => {
    const html = await renderPage(<Pipeline />, {
      path: "/pipeline",
      queries: [runsQuery(), qualityQuery()],
    });
    expect(html).toContain("ingest");
    expect(html).toContain("35,985");
    expect(html).toContain("no_duplicate_fixtures");
    expect(html).toContain("pass");
    expect(html).toContain("fail");
    expect(html).toContain("Bexley T.");
    expect(html).toContain("Rate-limited");
    expect(html).toContain("35,680");
    expect(html).toContain("305");
    expect(html).not.toContain("[object Object]");
  });
});

describe("api", () => {
  it("raises on a non-2xx answer", async () => {
    await expect(matchQuery(999).queryFn!({} as never)).rejects.toThrow(/404/);
  });
});
