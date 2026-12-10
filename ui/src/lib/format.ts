/** Formatting and data-shaping helpers shared by the pages. */

export function toPct(p: number | null | undefined, digits = 1): string {
  if (p === null || p === undefined || Number.isNaN(p)) return "–";
  return `${(p * 100).toFixed(digits)}%`;
}

export function toNum(x: number | null | undefined, digits = 4): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "–";
  return x.toFixed(digits);
}

export function signed(x: number, digits = 4): string {
  return `${x >= 0 ? "+" : ""}${x.toFixed(digits)}`;
}

export interface Cell {
  home: number;
  away: number;
  p: number;
  /** p relative to the largest cell shown, 0..1 (drives the shading). */
  share: number;
}

/** The top-left `max` x `max` corner of an 11x11 scoreline grid (rows = home goals), shaded by size. */
export function gridToCells(grid: number[][] | null | undefined, max = 6): Cell[] {
  if (!grid) return [];
  const cells: Cell[] = [];
  for (let h = 0; h < Math.min(max, grid.length); h++)
    for (let a = 0; a < Math.min(max, grid[h].length); a++) cells.push({ home: h, away: a, p: grid[h][a], share: 0 });
  const top = Math.max(...cells.map((c) => c.p), 0);
  for (const c of cells) c.share = top > 0 ? c.p / top : 0;
  return cells;
}

export interface Bin {
  lo: number;
  hi: number;
  n: number;
  mean_p: number;
  freq: number;
}

/** Reliability-diagram points: mean forecast against observed frequency per non-empty bin. */
export function reliabilityPoints(bins: Bin[] | undefined): { forecast: number; observed: number; n: number }[] {
  return (bins ?? [])
    .filter((b) => b.n > 0)
    .map((b) => ({ forecast: b.mean_p, observed: b.freq, n: b.n }))
    .sort((x, y) => x.forecast - y.forecast);
}

export function fmtTime(iso: string): string {
  return new Date(iso).toISOString().slice(0, 16).replace("T", " ");
}
