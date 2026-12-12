"""Load named SQL blocks from src/database/bi/*.sql (DATA_DIR/bi in Docker).

Block format::

    -- name: some_check
    -- desc: Human readable description
    -- severity: error
    SELECT COUNT(*) FROM ...;

Comment lines before the first ``-- name:`` are the file header and ignored.
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.config import settings


@dataclass(frozen=True)
class NamedQuery:
    name: str
    sql: str
    description: str = ""
    severity: str = "error"


def bi_dir() -> Path:
    return Path(settings.DATA_DIR) / "bi"


def parse_named_sql(text: str) -> list[NamedQuery]:
    queries: list[NamedQuery] = []
    current: dict | None = None

    def flush() -> None:
        if current is None:
            return
        sql = "\n".join(current["lines"]).strip().rstrip(";").strip()
        if not sql:
            raise ValueError(f"Khối SQL '{current['name']}' rỗng")
        queries.append(
            NamedQuery(
                name=current["name"],
                sql=sql,
                description=current["desc"],
                severity=current["severity"],
            )
        )

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("-- name:"):
            flush()
            current = {
                "name": line.removeprefix("-- name:").strip(),
                "desc": "",
                "severity": "error",
                "lines": [],
            }
        elif current is None:
            continue
        elif line.startswith("-- desc:"):
            current["desc"] = line.removeprefix("-- desc:").strip()
        elif line.startswith("-- severity:"):
            severity = line.removeprefix("-- severity:").strip()
            if severity not in {"error", "warning"}:
                raise ValueError(f"severity không hợp lệ: {severity}")
            current["severity"] = severity
        elif line.startswith("--") or not line:
            continue
        else:
            current["lines"].append(raw)
    flush()

    names = [query.name for query in queries]
    if len(names) != len(set(names)):
        raise ValueError("Tên khối SQL bị trùng")
    return queries


@cache
def load_queries(filename: str) -> tuple[NamedQuery, ...]:
    return tuple(parse_named_sql((bi_dir() / filename).read_text(encoding="utf-8")))
