# 3. Every model outputs a scoreline grid

**Decision:** every model returns an 11x11 grid of scoreline probabilities (0 to 10 goals each side, sums
to 1). Every market price, 1X2, over/under, both teams to score, Asian handicap, is read off the grid
(`markets/grid.py`).

**Why:**
- Markets stay consistent with each other: a model cannot say "home win 60%" and "over 2.5 30%" from two
  unrelated heads.
- One contract (`models/grid.py`) means a new model plugs into evaluation, the API and the app with no
  other change.
- Exact-score log likelihood scores the whole grid, which is a stricter test than three 1X2 numbers.

**Cost:** models that would predict one market directly must go through goal rates. Earlier private
experiments found direct over/under and both-teams-to-score models did not beat grids, so the cost is small.
