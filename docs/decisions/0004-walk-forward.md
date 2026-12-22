# 4. Walk-forward evaluation by season

**Decision:** each test season is forecast by models fitted only on earlier seasons. Tuning happens inside
the training seasons (the last one validates). Nothing is shuffled. Models without as-of inputs
(Dixon-Coles, base rates) are also refitted weekly inside the test season on results already known, so
they are compared on equal terms with the models whose features update every match.

**Why:**
- Football changes over time: teams improve, leagues score more or less. A random split would let a model
  learn from the future and look better than it can be.
- It is how the model would be used: fit on the past, forecast the next season.
- A season is a natural block: one table, one set of promotions.

**Cost:** fewer test rows than cross-validation, and early seasons are only ever training data. Paired
bootstrap intervals make the uncertainty visible instead of hiding it.
