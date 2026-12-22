# Architecture

One Python package (`src/pitchedge`), one Postgres database, one React app. Every stage is a CLI
subcommand, so each can run on its own or all together as `pitchedge demo`.

```mermaid
flowchart LR
    W[world<br/>made-up truth] --> P[provider<br/>fake sports API]
    P -- HTTP, faults --> C[collect<br/>rate limit, retries,<br/>checkpoints]
    C --> S[(staging.raw_pull)]
    S --> I[ingest<br/>ids, names, versions]
    I --> CORE[(core)]
    CORE --> Q[quality checks]
    CORE --> F[features<br/>as-of]
    F --> M[models<br/>scoreline grids]
    M --> E[evaluation<br/>walk-forward]
    E --> ML[(ml)]
    Q --> OPS[(ops)]
    CORE & ML & OPS --> API[FastAPI<br/>read-only]
    API --> UI[React app<br/>4 screens]
```

## Modules

| Module | Job | Start reading at |
|---|---|---|
| `world/` | Generates leagues, teams, players, fixtures, events, stats and odds from a seed, plus the mess | `engine.py` |
| `provider/` | FastAPI app serving the world as of a simulated clock, with rate limits, blocks and errors | `app.py`, `faults.py` |
| `collect/` | httpx client (rate limit, backoff with jitter, stops on repeated 403s) and incremental, resumable sync | `client.py`, `sync.py` |
| `db/` | SQLAlchemy Core tables in four schemas; one Alembic migration | `tables.py` |
| `ingest/` | Raw pulls to clean tables: id normalisation, team-name resolution, versioned upserts | `load.py` |
| `quality/` | Nine SQL checks with severities; an error stops the run | `checks.py` |
| `features/` | Elo, rolling form, rest days, league rates, opening price; as-of by construction | `build.py` |
| `markets/` | Margin removal (Shin, multiplicative) and grid -> market prices | `devig.py`, `grid.py` |
| `models/` | Base rates, Elo, Dixon-Coles, LightGBM, a small PyTorch net; one grid contract | `registry.py`, `grid.py` |
| `tuning/` | Optuna search inside training seasons only | `search.py` |
| `evaluation/` | Walk-forward, metrics, bootstrap, calibration, residual test, distance from truth | `walkforward.py`, `report.py` |
| `api/` | Read-only FastAPI app with typed response models | `app.py`, `schemas.py` |
| `ops/` | Run log: one row per stage in `ops.pipeline_run` | `run_log.py` |
| `ui/` | React 19 + Vite + Tailwind: Matches, Match, Models, Pipeline | `ui/src/pages/` |

## Database schemas

| Schema | Holds | Rule |
|---|---|---|
| `staging` | `raw_pull`: every provider response with its request | append-only |
| `core` | leagues, teams, aliases, players, matches, match versions, source ids, line-ups, events, stats, odds | latest version wins in `match`; every version kept in `match_history` |
| `ops` | pipeline runs, quality results, name-review queue | one row per stage run |
| `ml` | features, predictions (with grids), evaluation rows | rebuilt per run |

## Processes

`docker compose up` runs four services: `db` (Postgres 16), `pipeline` (one-shot `pitchedge demo`), `api`
(port 8100, waits for the pipeline to finish) and `ui` (nginx on port 5180, proxying `/api/` to the API).
The demo runs its own in-process provider. A fifth service, `provider`, is for running the stages one at a
time; it sits behind the `stages` profile (`docker compose --profile stages up provider`) because it writes
the same truth file as the pipeline, so the two must not run together.

See also: [data pipeline](data-pipeline.md), [features and leakage](features-and-leakage.md),
[evaluation](evaluation.md), [decisions](decisions/).
