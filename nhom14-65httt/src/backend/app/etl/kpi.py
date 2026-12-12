"""KPI summary from bi/kpi_queries.sql (simulated data excluded unless asked)."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.etl.fact_builders import scalar
from app.etl.sql_files import load_queries

KPI_FILE = "kpi_queries.sql"


@dataclass(frozen=True)
class Kpi:
    name: str
    description: str
    value: float | None


def compute_kpis(db: Session, include_simulated: bool = False) -> list[Kpi]:
    params = {"include_simulated": int(include_simulated)}
    result = []
    for query in load_queries(KPI_FILE):
        value = scalar(db, query.sql, params)
        result.append(
            Kpi(
                name=query.name,
                description=query.description,
                value=None if value is None else float(value),
            )
        )
    return result
