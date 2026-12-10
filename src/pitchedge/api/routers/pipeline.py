from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine, text

from pitchedge.api.deps import engine
from pitchedge.api.schemas import NameReview, PipelineRun, QualityCheck, QualityReport

router = APIRouter(tags=["pipeline"])
Db = Annotated[Engine, Depends(engine)]


@router.get("/pipeline/runs", response_model=list[PipelineRun])
def runs(db: Db, limit: Annotated[int, Query(ge=1, le=500)] = 100) -> list[PipelineRun]:
    with db.connect() as conn:
        rows = conn.execute(
            text("select * from ops.pipeline_run order by run_id desc limit :n"), {"n": limit}
        )
        return [PipelineRun(**{**r, "detail": r["detail"] or {}}) for r in rows.mappings()]


@router.get("/pipeline/quality", response_model=QualityReport)
def quality(db: Db) -> QualityReport:
    with db.connect() as conn:
        checks = (
            conn.execute(
                text("""select distinct on (check_name) check_name, severity, passed, detail, checked_at
            from ops.quality_result order by check_name, result_id desc""")
            )
            .mappings()
            .all()
        )
        names = (
            conn.execute(
                text("""select league_id, label, first_seen, resolved_team_id from ops.name_review
            order by resolved_team_id nulls first, first_seen""")
            )
            .mappings()
            .all()
        )
        collect = (
            conn.execute(
                text("""select detail, rows_out, started_at from ops.pipeline_run
            where stage = 'collect' and status = 'ok' order by run_id desc limit 2""")
            )
            .mappings()
            .all()
        )
    collector: dict[str, Any] = {
        "runs": [
            {**(c["detail"] or {}), "requests": c["rows_out"], "started_at": c["started_at"].isoformat()}
            for c in collect
        ]
    }
    return QualityReport(
        checks=[QualityCheck(**c) for c in checks],
        name_review=[NameReview(**n) for n in names],
        collector=collector,
    )
