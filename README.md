# pitchedge

[![ci](https://github.com/bryanlrj11/pitchedge/actions/workflows/ci.yml/badge.svg)](https://github.com/bryanlrj11/pitchedge/actions/workflows/ci.yml)

A football forecasting research system, end to end: a messy sports-data API, a collector, a Postgres
pipeline with quality checks, leak-safe features, five forecasting models, walk-forward evaluation against
the bookmaker's closing price, a read-only API and a small web app. It runs on a **made-up world**
generated from a seed, so it needs no accounts, keys or licensed data. Real-data results from the private
research it grew out of are reported below. Their headline: **no model beats the closing price.**

![Match screen: scoreline grid, model vs market, features as of kick-off](docs/images/match.png)

## Architecture

```mermaid
flowchart LR
    W[made-up world] --> P[fake provider API]
    P -- HTTP: 429s, 403s, 5xx --> C[collector]
    C --> S[(staging: raw pulls)]
    S --> I[ingest: ids, names, versions]
    I --> CORE[(core)]
    CORE --> Q[quality checks]
    CORE --> F[as-of features]
    F --> M[5 models -> scoreline grids]
    M --> E[walk-forward evaluation]
    CORE & E & Q --> API[FastAPI, read-only]
    API --> UI[React app]
```

More in [docs/architecture.md](docs/architecture.md).

## Results on real football data

2025/26 season, held back as a final test and never used to choose anything. 674 matches in 7 leagues
that have a Pinnacle closing price. RPS (ranked probability score), lower is better; 95% intervals from a
paired bootstrap over weeks.

| Model | Inputs | RPS | Minus Pinnacle close [95% CI] |
|---|---|---|---|
| Local bookmaker, margin removed | - | 0.19857 | -0.00095 [-0.00292, +0.00081] |
| **Pinnacle close, margin removed** | - | **0.19952** | reference |
| Elo | 1 | 0.20181 | +0.00229 [-0.00152, +0.00533] |
| Elo + Dixon-Coles | 3 | 0.20246 | +0.00293 [+0.00033, +0.00557] |
| Gradient boosting | 116 | 0.20299 | +0.00347 [+0.00138, +0.00549] |
| Neural net | 50 | 0.20309 | +0.00357 [+0.00222, +0.00489] |
| Dixon-Coles | - | 0.20438 | +0.00486 [+0.00245, +0.00738] |
| Base rates | - | 0.22647 | +0.02695 [+0.02020, +0.03532] |

No model is better than the close; the two heavy models are measurably worse. Twenty groups of candidate
inputs were also tested against the close and none added information. Full tables, calibration and the
leak that once made the models look better than the market: [docs/results.md](docs/results.md).

## What it shows

**Data engineering:** a rate-limited, retrying, resumable, incremental collector; an append-only raw layer;
idempotent loads; deduplication on a natural key; versioned rows with late corrections; team-name
resolution with a review queue; nine data-quality checks that can stop a run; a run log for every stage;
Alembic migrations.

**Software:** a typed Python package (mypy strict, ruff), a FastAPI service with typed response models,
a React 19 + TypeScript app, about 125 tests across unit, integration (real Postgres) and an end-to-end
smoke run, Docker Compose, and CI.

**ML and statistics:** as-of features with four kinds of leak test; base rates, Elo, Dixon-Coles
(maximum likelihood on scipy), LightGBM and a PyTorch net under one scoreline-grid contract; Optuna tuning
inside training seasons only; walk-forward evaluation; RPS, log loss and exact-score likelihood; Shin
margin removal; paired bootstrap intervals; calibration; a residual test against the closing price with
known-answer tests; distance from the true probabilities.

## Quick start

With Docker (builds the images; the first build downloads them):

```bash
cp .env.example .env        # then set POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB
docker compose up --build
```

The pipeline runs once (about 10 minutes), then the app is at http://localhost:5180 and the API docs at
http://localhost:8100/docs.

On the host, with Python 3.12+ and Node 24, and Postgres 16 in Docker:

```bash
docker run -d --name pitchedge-db -p 55432:5432 \
  -e POSTGRES_USER=pitchedge -e POSTGRES_PASSWORD=pitchedge -e POSTGRES_DB=pitchedge postgres:16-alpine
pip install --extra-index-url https://download.pytorch.org/whl/cpu -e ".[dev]"
export PITCHEDGE_DATABASE_URL=postgresql+psycopg://pitchedge:pitchedge@localhost:55432/pitchedge

pitchedge demo --small      # whole pipeline on a small world, about a minute
pitchedge demo              # default world: 3 leagues x 20 teams x 6 seasons, about 10 minutes
pitchedge serve             # API on :8100
(cd ui && npm ci && npm run dev)   # app on :5180

pytest                      # integration tests skip if PITCHEDGE_DATABASE_URL is unset
pytest -m "not slow"        # quick loop: skips the ~7 min residual known-answer test
```

Each stage is also its own command: `simulate`, `provider`, `advance`, `collect`, `ingest`, `check`,
`features`, `train`, `evaluate`. For a tour without a database, open
[notebooks/walkthrough.ipynb](notebooks/walkthrough.ipynb).

## The app

| Matches | Models | Pipeline |
|---|---|---|
| ![Matches](docs/images/matches.png) | ![Models](docs/images/models.png) | ![Pipeline](docs/images/pipeline.png) |

Read-only: forecasts, market prices, evaluation and pipeline health. There is no betting in it.

## How the made-up world works

Three fictional leagues of 20 teams play six seasons. Team strengths drift slowly; goals come from Poisson
rates with the Dixon-Coles low-score correction, so every match has a true scoreline grid. Bookmaker prices
are the true probabilities seen through noise, plus a margin; the close has less noise than the open,
which is why it is hard to beat. Averages such as goals per match, draw rate and bookmaker margins were set
to look like real top-flight football; no real rows, teams or matches are used.

The fake provider also misbehaves at realistic rates: duplicate ids, ids printed as floats, team-name
variants, late score corrections, postponements, missing stats and odds, rows from another sport, and some
fixtures listed with only a local-time date. See [docs/data-pipeline.md](docs/data-pipeline.md).

## Layout

```
src/pitchedge/   world/ provider/ collect/ db/ ingest/ quality/ features/ markets/
                 models/ tuning/ evaluation/ api/ ops/   cli.py  pipeline.py
tests/           unit/  integration/  smoke/
ui/              React app (Matches, Match, Models, Pipeline)
docs/            architecture, data pipeline, features and leakage, evaluation, results, decisions/
notebooks/       walkthrough.ipynb
research/        where later deep learning, NLP and clustering studies go
docker/          Dockerfiles; docker-compose.yml at the top
```

## What is private, and why

This is a small, fresh rebuild of a larger private project. Kept private: the real data and the code that
collects it, the real models' inputs and settings, and everything to do with betting. Real data cannot be
republished under its sources' terms, and the models' inputs are the research itself. The real results
above are reported with their sample sizes and intervals, so they can be judged without them. Why the
data here is made up: [decision 2](docs/decisions/0002-made-up-data.md).

## Disclaimer

Research and education only, not betting advice. If gambling is a problem for you or someone you know,
the National Problem Gambling Helpline in Singapore is 1800-6-668-668.

## Licence

[MIT](LICENSE)
