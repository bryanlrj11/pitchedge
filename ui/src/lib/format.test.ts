import { describe, expect, it } from "vitest";

import { gridToCells, reliabilityPoints, toPct } from "./format";

describe("toPct", () => {
  it("formats a probability as a percentage with one decimal", () => {
    expect(toPct(0.4567)).toBe("45.7%");
    expect(toPct(1)).toBe("100.0%");
  });
  it("takes a digit count", () => {
    expect(toPct(0.12345, 2)).toBe("12.35%");
  });
  it("shows a dash for missing values", () => {
    expect(toPct(null)).toBe("–");
    expect(toPct(undefined)).toBe("–");
    expect(toPct(Number.NaN)).toBe("–");
  });
});

describe("gridToCells", () => {
  const grid = Array.from({ length: 11 }, (_, h) =>
    Array.from({ length: 11 }, (_, a) => (h === 1 && a === 0 ? 0.5 : 0.5 / 120)),
  );

  it("keeps the top-left max x max corner, home goals first", () => {
    const cells = gridToCells(grid, 6);
    expect(cells).toHaveLength(36);
    expect(cells[0]).toMatchObject({ home: 0, away: 0 });
    expect(cells.find((c) => c.home === 1 && c.away === 0)?.p).toBe(0.5);
  });

  it("scales each cell against the largest one", () => {
    const cells = gridToCells(grid, 6);
    expect(Math.max(...cells.map((c) => c.share))).toBe(1);
    expect(cells.find((c) => c.home === 0 && c.away === 0)?.share).toBeCloseTo(1 / 120);
  });

  it("returns nothing for a missing grid", () => {
    expect(gridToCells(null)).toEqual([]);
  });
});

describe("reliabilityPoints", () => {
  it("maps bins to (forecast, observed) points sorted by forecast, skipping empty bins", () => {
    const pts = reliabilityPoints([
      { lo: 0.5, hi: 0.7, n: 10, mean_p: 0.6, freq: 0.55 },
      { lo: 0, hi: 0.1, n: 0, mean_p: 0, freq: 0 },
      { lo: 0.1, hi: 0.3, n: 12, mean_p: 0.2, freq: 0.25 },
    ]);
    expect(pts).toEqual([
      { forecast: 0.2, observed: 0.25, n: 12 },
      { forecast: 0.6, observed: 0.55, n: 10 },
    ]);
  });
  it("tolerates a missing bin list", () => {
    expect(reliabilityPoints(undefined)).toEqual([]);
  });
});
