"""So sánh theo cặp, lấy mẫu lại cả cụm phiếu của từng khách hàng."""

from collections import Counter, defaultdict

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.evaluation import CASES_PER_USER, TARGET_USERS, VERSION, evaluation_scope
from app.ai.evaluation_models import BlindEvaluation
from app.config import settings
from app.menu.models import CanonicalDish, MenuItem
from app.preferences.models import Preference
from app.restaurants.models import Restaurant, RestaurantStatus
from app.users.models import User, UserRole

MIN_PRECISION = 0.60
MIN_DIFFERENCE = 0.05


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
        "identical_top5": sum(
            len(row.content_ids) == 5 and set(row.content_ids) == set(row.baseline_ids)
            for row in complete
        ),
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


def _study_inputs(db: Session) -> dict:
    """Đếm nguồn trước khi lọc theo giờ mở cửa, vị trí và khẩu vị từng khách."""
    menu_count = db.scalar(
        select(func.count(MenuItem.id))
        .join(MenuItem.restaurant)
        .join(MenuItem.canonical_dish)
        .where(
            MenuItem.is_available.is_(True),
            Restaurant.status == RestaurantStatus.APPROVED,
            Restaurant.accepting_orders.is_(True),
            Restaurant.is_simulated.is_(False),
            MenuItem.is_simulated.is_(False),
            CanonicalDish.is_simulated.is_(False),
        )
    )
    customers = db.scalar(
        select(func.count(User.id))
        .join(Preference, Preference.user_id == User.id)
        .where(User.role == UserRole.CUSTOMER, User.is_simulated.is_(False))
    )
    return {"menu_items": menu_count, "customers_with_preferences": customers}


def _collection(rows: list[BlindEvaluation]) -> dict:
    counts = Counter(row.user_id for row in rows if row.submitted_at is not None)
    # Không bù phiếu còn thiếu của khách này bằng phiếu vượt kế hoạch của khách khác.
    exact = sum(n == CASES_PER_USER for n in counts.values())
    return {
        "target_users": TARGET_USERS,
        "cases_per_user": CASES_PER_USER,
        "target_cases": TARGET_USERS * CASES_PER_USER,
        "participants": len(counts),
        "under_target": sum(n < CASES_PER_USER for n in counts.values()),
        "on_target": exact,
        "over_target": sum(n > CASES_PER_USER for n in counts.values()),
        "matches_plan": len(counts) == exact == TARGET_USERS,
    }


def blind_report(db: Session, *, preview: bool = False) -> dict:
    cutoff = None if preview else settings.EVALUATION_CUTOFF
    inputs = {} if preview else {"study_inputs": _study_inputs(db)}
    if not preview and cutoff is None:
        return {
            "status": "Chưa đặt EVALUATION_CUTOFF. Chỉ có thể chạy thử với --preview.",
            **inputs,
        }
    query = evaluation_scope(cutoff)
    rows = list(db.scalars(query.order_by(BlindEvaluation.user_id, BlindEvaluation.id)))
    report = {
        "mode": "preview" if preview else "study",
        "version": VERSION,
        "cutoff": cutoff.isoformat() if cutoff else None,
        **inputs,
        **summarize(rows),
    }
    if not preview:
        collection = _collection(rows)
        scores = report["all"]["precision@5"]
        meets_targets = None
        if collection["matches_plan"] and scores["cases"]:
            meets_targets = (
                scores["ai"]["mean"] >= MIN_PRECISION
                and scores["difference"]["mean"] >= MIN_DIFFERENCE
            )
        report["collection"] = collection
        report["targets"] = {
            "min_precision": MIN_PRECISION,
            "min_difference": MIN_DIFFERENCE,
            "met": meets_targets,
        }
    return report
