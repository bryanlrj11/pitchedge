# Evaluation

The question every model has to answer: **is it better than the closing price?** In real football
markets the answer is almost always no, and the made-up world is built so that it is no here too (the
close is the truth seen through small noise, and no model sees the truth).

## Walk-forward by season

For each test season (3 to 6), every model is fitted on all earlier seasons only and forecasts every match
of the test season. Optuna tunes LightGBM and the net (10 trials each; 3 for `--small`) inside the training
seasons: the last training season is the validation set, so the test season never influences a choice.
The settings it picks are logged with the run. Code: `evaluation/walkforward.py`, `tuning/search.py`.

## One paired set

Every model and both market benchmarks are scored on the same matches: finished matches that have both an
opening and a closing 1X2 price. Without this, a benchmark scored on fewer matches would be compared on a
different sample. Code: `evaluation/report.py`.

## Metrics

All lower-is-better, per match, then averaged (`evaluation/metrics.py`):

| Metric | Market | Why |
|---|---|---|
| RPS (ranked probability score) | 1X2 | the standard for ordered outcomes: calling a home win a draw is less wrong than calling it an away win |
| log loss | 1X2, over/under 2.5, both teams to score | punishes confident mistakes hard |
| exact-score log likelihood | scoreline grid | tests the whole grid, not just three numbers |

## Benchmarks

Opening and closing 1X2 prices with the margin removed by Shin's method (multiplicative is computed for
comparison). Shin puts more of the margin on longshots, which matches how bookmakers price.

## Confidence intervals

Model minus close, per match, with a paired bootstrap: 2,000 resamples of matches, seeded, 95% percentile
interval (`evaluation/bootstrap.py`). A model "beats the close" only if the whole interval is below zero.

## Calibration

Ten-bin reliability for the home-win probability, plus the calibration slope and intercept from a logistic
fit of outcomes on logit(p). Slope 1 and intercept 0 mean the probabilities can be taken at face value
(`evaluation/calibration.py`).

## Residual test: does the model know something the close does not?

An offset multinomial logit. The close's log-probabilities are the offset; the model's opinion (its log-
ratios minus the close's) is the input. It is fitted on all other seasons and scored on the held-out one,
so every row is out of fold. The verdict is **ADDS INFO** only if the model lowers the close's log loss
with z <= -2; otherwise **NO SIGNAL** (`evaluation/residual.py`).

A test that always says NO SIGNAL would be useless, so it has known-answer tests
(`tests/unit/test_residual.py`). The world can plant a hidden effect the market ignores (congested
fixtures score half the goals). A test model learns a rest-day factor from past seasons. With the effect
planted it gets ADDS INFO; without it, the same model gets NO SIGNAL. Both hold on three seeds.

## Distance from the truth

Only possible because the world is made up: the mean KL divergence from each fixture's true 1X2
probabilities, for every model and for the market (`evaluation/truth.py`). It separates "the model is
wrong" from "the result was unlucky".

## Results on the made-up world

From the default demo (seed 7, 4 test seasons, 4,047 paired matches). RPS, lower is better:

| Model | RPS | Minus close [95% CI] | KL from truth | Residual test |
|---|---|---|---|---|
| **Closing price (Shin)** | **0.2095** | reference | 0.0032 | - |
| Opening price (Shin) | 0.2105 | +0.0009 [+0.0002, +0.0017] | 0.0079 | - |
| LightGBM | 0.2121 | +0.0026 [+0.0014, +0.0038] | 0.0109 | NO SIGNAL |
| Neural net | 0.2134 | +0.0039 [+0.0024, +0.0053] | 0.0144 | NO SIGNAL |
| Elo | 0.2164 | +0.0069 [+0.0047, +0.0091] | 0.0273 | NO SIGNAL |
| Dixon-Coles | 0.2197 | +0.0101 [+0.0076, +0.0128] | 0.0324 | NO SIGNAL |
| Base rates | 0.2270 | +0.0174 [+0.0141, +0.0204] | 0.0502 | NO SIGNAL |

The close beats every model, as designed. LightGBM comes nearest, and the residual test finds nothing in any
model that the close does not already know. For results on real football data, see
[results](results.md).
