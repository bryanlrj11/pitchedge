# Data pipeline

From a messy third-party feed to clean, versioned tables. The feed is fake on purpose (see
[decision 2](decisions/0002-made-up-data.md)), but it misbehaves the way real sports-data sources do.

## 1. The source: a fake provider

`pitchedge provider` serves the made-up world over HTTP, as of a simulated clock: paged fixture lists per
competition, and per-fixture detail, line-ups, events, stats and odds. `pitchedge advance` moves the clock
one round; results arrive, scores get corrected, matches get postponed.

It behaves like a real source on a bad day (`provider/faults.py`): HTTP 429 with `Retry-After`,
occasional 403 blocks, 5xx errors and slow responses. Every fixture carries an update time, so a client
can ask for "changed since".

The feed also misreports things, at rates set to match a real source:

| Problem | Share of fixtures | How the pipeline copes |
|---|---|---|
| Listed twice, under a second (stale) id | 2% | natural-key match collapses both ids into one match |
| Id printed as `1668.0` instead of `1668` | 2% | `ingest/ids.py` normalises every id form |
| Team name variant (case, accents, "FC", aliases) | 5% | normalise + alias table; leftovers queue in `ops.name_review` |
| Score first reported wrong, corrected later | 1% | every version kept; the latest wins; features see the version known at the time |
| Postponed / cancelled | 0.65% / 0.62% | status codes; the kick-off moves, the natural key uses the new date |
| Missing stats / missing odds | 3.7% / 6.8% | stored as absent, never filled with guesses |
| List gives only a local-time date, no kick-off time | 2% | ingest takes the kick-off from the detail record (UTC timestamp), never from a local date (see [leakage](features-and-leakage.md)) |
| Rows from another sport | 0.3% | dropped at ingest |

## 2. Collect

`collect/client.py` wraps httpx:

- a rate limiter, and retries with exponential backoff and jitter (5 retries, 0.2 s base);
- `Retry-After` honoured on 429;
- three 403s in a row stop the run with an error. It never tries to get around a block.

`collect/sync.py` syncs per competition: list the fixtures changed since the last high-water mark, then
fetch each one's detail, line-ups, events, stats and odds. A checkpoint is saved after every fixture, so a
crashed run resumes where it stopped; the high-water mark moves only once a list is fully fetched.

Every raw response lands in `staging.raw_pull` with its endpoint, parameters, status and time. Nothing is
ever updated there.

The demo collects, advances the clock one round and collects again. The second run makes about 300
requests against about 36,000 for the first: only new and changed fixtures come in.

## 3. Ingest

`ingest/load.py` turns raw pulls into `core` tables:

- **Matching.** A provider id maps to one match through `core.match_source_id`. A new id is matched on the
  natural key (league, home team, away team, kick-off date in UTC), so a duplicate id joins the existing
  match instead of creating a second one.
- **Versions.** Every distinct (match, provider update time) is a row in `core.match_history`.
  `core.match` holds the latest. An older or stale version never overwrites a newer one.
- **Names.** Labels are normalised (`ingest/names.py`) and looked up in `core.team_alias`. A label with no
  match goes to `ops.name_review` for a person to resolve.
- **Idempotent.** Running ingest twice on the same pulls leaves the database unchanged (tested in
  `tests/integration/test_ingest.py`).

## 4. Quality checks

Each check in `quality/checks.py` is one SQL query that counts offending rows. Results go to
`ops.quality_result`; any error-level failure stops the run.

| Check | Severity |
|---|---|
| natural key unique | error |
| home and away teams differ | error |
| scores only on finished matches | error |
| all odds above 1.0 | error |
| overround in a sane band | error |
| closing odds taken before kick-off | error |
| unresolved team names below a threshold | warning |
| round sizes as expected | warning |
| data freshness | warning |

## 5. Run log

Every stage writes a row in `ops.pipeline_run`: start, end, status and rows in and out. A stage that fails
is logged as `failed` before the error propagates. The Pipeline screen reads this table.
