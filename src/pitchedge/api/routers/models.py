from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import Engine, text

from pitchedge.api.deps import engine
from pitchedge.api.schemas import EvalRow, ModelReport

router = APIRouter(tags=["models"])
Db = Annotated[Engine, Depends(engine)]


@router.get("/models/report", response_model=ModelReport)
def model_report(db: Db) -> ModelReport:
    with db.connect() as conn:
        rows = (
            conn.execute(text("select * from ml.evaluation order by model, season, metric")).mappings().all()
        )
    return ModelReport(rows=[EvalRow(**r) for r in rows])
