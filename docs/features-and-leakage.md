# Features and leakage

## The features

Textbook inputs only, written from scratch for this project (`features/build.py`):

| Group | Columns |
|---|---|
| Elo before the match (K 20, home advantage 60, start 1500, 0.8 pull back to 1500 between seasons) | `elo_home`, `elo_away`, `elo_diff` |
| Goals for and against over the last 5 and last 10 matches | `gf5_*`, `ga5_*`, `gf10_*`, `ga10_*` |
| Rest days since the last match (capped at 30) | `rest_home`, `rest_away` |
| League's average home and away goals so far | `league_home_rate`, `league_away_rate` |
| Opening price with the margin removed (optional input) | `open_p_home`, `open_p_draw`, `open_p_away` |

## The as-of rule

A match's features may use only what was **known before its kick-off**. "Known" means the provider's own
update time for that version of a result, not the time the collector received it: a backfill receives
years of history at once, so receive times cannot date old facts.

So a score that was corrected after kick-off counts as first reported until the correction's own time.

The feature build enforces this by construction: one sweep through time over two kinds of events,
kick-offs and result versions. At equal times a kick-off comes first, so it reads state before any
version stamped at the same moment. State only changes on a version, and a kick-off only reads state.

## The leak tests

| Test | What it proves | Where |
|---|---|---|
| Truncation | features from the full history equal features rebuilt from history cut at each kick-off | `tests/integration/test_leakage.py` |
| Canary | changing a future score changes no earlier match's features | `tests/integration/test_leakage.py` |
| Late correction | a correction received after kick-off is not used | `tests/unit/test_features.py` |
| Timezone | in a UTC+8 league, a 20:00 match never feeds a 12:30 match on the same local date | `tests/unit/test_features.py` |

## Why these tests exist: a real leak

This project grew out of a private research system on real football data. A data audit there in
September 2026 found a leak that had quietly flattered every model.

**What happened.** Sources stored match dates as local calendar dates: one used UTC+8, another put
American matches on the day after the UTC day. The as-of joins were keyed on calendar date ("use
everything before this date"). For many fixtures, "before this date" therefore took in results from the
same real-world day, and for some, from the match itself.

**How it was found.** Not from a metric. The share of test matches with one day or less of rest was
37.8%, which is impossible in football. After the fix it was 0.6%.

**The fix.** Every fixture's cut-off became the earlier of its listed date and its own kick-off date in
UTC. The feature tables were rebuilt from scratch. The same audit matched up the same fixture arriving
from different sources: about 27,000 duplicate pairs fell to about 700.

**What it changed.** Before the fix, the gradient-boosting models looked better than the market's margin-
removed price on the test season. On clean data every variant was 0.0015 to 0.0036 RPS *behind* it. The
apparent edge was the leak.

**Later audits** added what this repo now tests on every run:

- a truncation test on 41,000 real fixtures (clean); it also caught cup scores that included extra time,
  now cut to 90 minutes (test-season RPS moved by less than 0.0001);
- planted-leak canaries: six deliberate leaks, all six caught at four different cut-off dates;
- one more real leak, found only by the harness: an input built from team news counted a player as
  "missing" only if he did not appear in the match itself, which uses the line-up. Its fix is tracked in the
  private project.

**Lessons this repo applies.** Store times in UTC, never local dates. Date every fact by when it became
known. Test for leaks with truncation and canaries rather than trusting a good score.
