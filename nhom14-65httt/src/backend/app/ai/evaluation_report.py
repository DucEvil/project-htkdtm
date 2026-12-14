"""So sánh theo cặp, lấy mẫu lại cả cụm phiếu của từng khách hàng."""

from collections import defaultdict
from datetime import UTC

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.evaluation import VERSION
from app.ai.evaluation_models import BlindEvaluation
from app.config import settings


def _precision(ids: list[int], ratings: dict[str, bool]) -> float:
    return sum(ratings[str(mid)] for mid in ids) / len(ids)


def _scores(rows: list[BlindEvaluation]) -> dict:
    users = defaultdict(lambda: np.zeros(3))
    for row in rows:
        if row.ratings is None or not (1 <= len(row.content_ids) == len(row.baseline_ids) <= 5):
            raise ValueError("Phiếu đã nộp bị thiếu câu trả lời hoặc hai danh sách lệch độ dài.")
        users[row.user_id] += (
            _precision(row.content_ids, row.ratings),
            _precision(row.baseline_ids, row.ratings),
            1,
        )
    result = {"cases": len(rows), "users": len(users)}
    if not rows:
        return result

    clusters = np.array(list(users.values()))
    ai, baseline, count = clusters.sum(axis=0)
    estimates = [ai / count, baseline / count, (ai - baseline) / count]
    intervals = [None] * 3
    if len(users) >= 2:
        rng = np.random.default_rng(42)
        draws = rng.integers(len(users), size=(2000, len(users)))
        ai, baseline, count = clusters[draws].sum(axis=1).T
        samples = np.array([ai, baseline, ai - baseline]) / count
        intervals = np.quantile(samples, [0.025, 0.975], axis=1).T.round(6).tolist()
    for name, estimate, interval in zip(
        ("ai", "baseline", "difference"), estimates, intervals, strict=True
    ):
        result[name] = {"mean": round(float(estimate), 6), "ci95": interval}
    return result


def summarize(rows: list[BlindEvaluation]) -> dict:
    complete = [row for row in rows if row.submitted_at is not None]
    short = sum(len(row.content_ids) < 5 for row in rows)
    report = {
        "started": len(rows),
        "empty": sum(not row.content_ids for row in rows),
        "submitted": len(complete),
        "shortage_rate": round(short / len(rows), 6) if rows else None,
        "fixed_order_submissions": sum(row.fallback for row in complete),
    }
    for name, group in (
        ("all", complete),
        ("new", [row for row in complete if not row.has_history]),
        ("returning", [row for row in complete if row.has_history]),
    ):
        report[name] = {
            f"precision@{k}": _scores([row for row in group if len(row.content_ids) == k])
            for k in range(5, 0, -1)
            if k == 5 or any(len(row.content_ids) == k for row in group)
        }
    return report


def blind_report(db: Session, *, preview: bool = False) -> dict:
    cutoff = settings.EVALUATION_CUTOFF
    if preview:
        cutoff = None
    elif cutoff is None:
        return {"status": "Chưa đặt EVALUATION_CUTOFF. Chỉ có thể chạy thử với --preview."}
    query = select(BlindEvaluation).where(
        BlindEvaluation.version == VERSION, BlindEvaluation.is_simulated.is_(preview)
    )
    if cutoff is not None:
        query = query.where(BlindEvaluation.cutoff == cutoff.astimezone(UTC))
    rows = list(db.scalars(query.order_by(BlindEvaluation.user_id, BlindEvaluation.id)))
    return {
        "mode": "preview" if preview else "study",
        "version": VERSION,
        "cutoff": cutoff.isoformat() if cutoff else None,
        **summarize(rows),
    }
