from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import Engine, text

from pitchedge.api.deps import engine
from pitchedge.api.schemas import Health, League

router = APIRouter(tags=["meta"])
Db = Annotated[Engine, Depends(engine)]


@router.get("/health", response_model=Health)
def health(db: Db) -> Health:
    try:
        with db.connect() as conn:
            conn.execute(text("select 1"))
        return Health(status="ok", database=True)
    except Exception:
        return Health(status="degraded", database=False)


@router.get("/leagues", response_model=list[League])
def leagues(db: Db) -> list[League]:
    sql = text("""select l.league_id, l.name, l.utc_offset_hours, count(t.team_id) teams
                  from core.league l left join core.team t using (league_id)
                  group by 1, 2, 3 order by 1""")
    with db.connect() as conn:
        return [League(**r) for r in conn.execute(sql).mappings()]
