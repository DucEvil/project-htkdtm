"""Reconcile OLTP sources with the BI views (bi/reconciliation.sql)."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.etl.sql_files import load_queries

RECONCILIATION_FILE = "reconciliation.sql"


def scalar(db: Session, sql: str, params: dict | None = None):
    return db.execute(text(sql), params or {}).scalar_one()


def _number(value) -> Decimal:
    return Decimal(0) if value is None else Decimal(str(value))


@dataclass(frozen=True)
class ReconciliationCheck:
    name: str
    description: str
    source: Decimal
    fact: Decimal

    @property
    def passed(self) -> bool:
        return self.source == self.fact


@dataclass(frozen=True)
class ReconciliationResult:
    checks: tuple[ReconciliationCheck, ...]

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def failures(self) -> list[ReconciliationCheck]:
        return [check for check in self.checks if not check.passed]

    def get(self, name: str) -> ReconciliationCheck:
        return next(check for check in self.checks if check.name == name)


def reconcile(db: Session) -> ReconciliationResult:
    queries = {query.name: query for query in load_queries(RECONCILIATION_FILE)}
    names = sorted({name.rsplit(".", 1)[0] for name in queries})
    checks = []
    for name in names:
        source, fact = queries.get(f"{name}.source"), queries.get(f"{name}.fact")
        if source is None or fact is None:
            raise ValueError(f"Đối soát '{name}' thiếu cặp .source/.fact")
        checks.append(
            ReconciliationCheck(
                name=name,
                description=source.description or fact.description,
                source=_number(scalar(db, source.sql)),
                fact=_number(scalar(db, fact.sql)),
            )
        )
    return ReconciliationResult(checks=tuple(checks))
