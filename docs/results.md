# Results on real football data (reported, not reproduced)

This repo runs on made-up data. The numbers below come from the private research system it was built
from, on real matches. They are reported here because they answer the question the whole project
asks, but the data and the models that produced them are not in this repo (see the README for why).

**Headline: no model beats the closing price.**

## Setup

- **Test season:** 2025/26 (9 October 2025 to 31 May 2026), held back as a final test. It was never used to
  choose a feature, a setting or a model.
- **Matches:** 2,831 fixtures in 12 leagues. 674 of them, in 7 leagues, have a Pinnacle closing price.
- **Models** (input counts only; the inputs themselves stay private):

| Model | What it is |
|---|---|
| Base rates | each league's home/draw/away rates before July 2024 |
| Elo | multinomial logit on the Elo difference (1 input), fitted on matches before July 2024 |
| Dixon-Coles | as-of Dixon-Coles team ratings, used as they are |
| Elo + Dixon-Coles | multinomial logit on 3 inputs |
| Gradient boosting | LightGBM scoreline model, 116 inputs |
| Neural net | average of 9 small nets (3 settings x 3 seeds), 50 inputs |
| Local bookmaker | the bookmaker's own prices, margin removed |
| Pinnacle close | the sharpest widely used closing price, margin removed |

- **Intervals:** model minus reference, per match, with a paired bootstrap that resamples whole weeks
  (4,000 resamples), 95%. `*` = the interval excludes zero.

## A. Matches with a Pinnacle close (n = 674): reference = Pinnacle close

| Model | RPS | Log loss | RPS minus Pinnacle close [95% CI] |
|---|---|---|---|
| Local bookmaker | 0.19857 | 0.99056 | -0.00095 [-0.00292, +0.00081] |
| **Pinnacle close** | **0.19952** | **0.99219** | reference |
| Elo | 0.20181 | 1.00064 | +0.00229 [-0.00152, +0.00533] |
| Elo + Dixon-Coles | 0.20246 | 1.00358 | +0.00293 [+0.00033, +0.00557] * |
| Gradient boosting | 0.20299 | 1.00378 | +0.00347 [+0.00138, +0.00549] * |
| Neural net | 0.20309 | 1.00480 | +0.00357 [+0.00222, +0.00489] * |
| Dixon-Coles | 0.20438 | 1.00981 | +0.00486 [+0.00245, +0.00738] * |
| Base rates | 0.22647 | 1.07571 | +0.02695 [+0.02020, +0.03532] * |

## B. All matches (n = 2,831): reference = local bookmaker

| Model | RPS | Log loss | RPS minus local bookmaker [95% CI] |
|---|---|---|---|
| **Local bookmaker** | **0.20647** | **1.00732** | reference |
| Neural net | 0.20775 | 1.01248 | +0.00128 [-0.00030, +0.00285] |
| Gradient boosting | 0.20825 | 1.01234 | +0.00178 [+0.00011, +0.00334] * |
| Elo + Dixon-Coles | 0.21110 | 1.02189 | +0.00463 [+0.00307, +0.00617] * |
| Elo | 0.21136 | 1.02289 | +0.00489 [+0.00317, +0.00648] * |
| Dixon-Coles | 0.21206 | 1.02488 | +0.00560 [+0.00353, +0.00757] * |
| Base rates | 0.23013 | 1.07744 | +0.02366 [+0.01997, +0.02734] * |

## What the intervals support

- No model is better than the Pinnacle close. The gradient-boosting model and the neural net are worse by
  about 0.0035 RPS, and the intervals exclude zero.
- Elo alone cannot be told apart from the close on 674 matches (its interval includes zero). That is a
  statement about sample size, not a claim that Elo is as good as the close.
- On all 2,831 matches the neural net is within noise of the local bookmaker's margin-removed price;
  every other model is worse.
- The heavy models beat the simple ones by about 0.003 RPS on all matches (intervals exclude zero), but not
  on the smaller Pinnacle subset. So the extra complexity buys something, just not enough to reach the market.
- The local bookmaker's margin-removed price and the Pinnacle close cannot be told apart. Removing the
  margin is not the same as being able to bet at that price: the local bookmaker's margin on 1X2 is about
  12%, so its actual prices are far worse than either line in table A.

## Residual tests

Twenty groups of candidate inputs, built from public pre-match data, were each tested against the
Pinnacle close with the residual test in `evaluation/residual.py` (seasons 2019 to 2024, top five
leagues, out of fold by season). **None added information.** A deliberately leaked input, used as a check
that the test can say yes, scored z = -12.9. Public pre-match information appears to be fully priced into
the close.

## Calibration of the neural net

On 42,000 matches from three development seasons:

- calibration slopes between 0.97 and 1.05; expected calibration error at most 1 percentage point;
- the best temperature for the 1X2 probabilities was 1.00, and recalibration (temperature, draw boost,
  per-competition tilt) gave no gain out of sample;
- against the Pinnacle close it was about 0.003 RPS worse, and when it disagreed with the close, about none
  of the disagreement came true.

So the net is well calibrated and still adds nothing beyond the closing price: calibration is necessary,
not sufficient.

## The leak that made models look better than they were

See [features and leakage](features-and-leakage.md): before a timezone date shift was fixed, the gradient-
boosting models appeared to beat the market on the test season. On clean data they did not.
