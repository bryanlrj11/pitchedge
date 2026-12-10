# Research

Studies that go beyond the core pipeline live here, one folder each, each with its own short README:
question, data, method, result. They read from the same database and reuse `pitchedge` (features,
grids, evaluation) instead of copying it.

Planned:

- **Deep learning:** sequence models over a team's match history, compared with the small net in
  `models/nn.py` under the same walk-forward evaluation.
- **NLP:** turning text (match previews, team news) into inputs, then asking the residual test whether
  they add anything the closing price does not already know.
- **Clustering:** grouping teams by playing style from match stats, and checking whether the groups help
  forecasts or only describe them.

Rules for every study: made-up or openly licensed data only; walk-forward evaluation; results reported with
confidence intervals, including the ones that find nothing.
