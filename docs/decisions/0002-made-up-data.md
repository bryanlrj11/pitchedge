# 2. A made-up world instead of real data

**Decision:** every match, team, player and price in this repo is generated from a seed. The generator is
tuned so that averages (goals per match, home advantage, draw rate, bookmaker margins, how far prices move
before kick-off, how often the feed misbehaves) look like real top-flight football.

**Why:**
- Real football data comes with licence terms that do not allow republishing it.
- A made-up world knows the truth. Models can be scored against the true probabilities, not just results,
  and a hidden effect can be planted to prove the residual test can find one.
- It runs anywhere from `git clone`, with no accounts or keys, and gives the same numbers on every machine.

**Cost:** results on made-up data say nothing about real markets. The real results are reported separately
in [results](../results.md), with the private research they came from.
