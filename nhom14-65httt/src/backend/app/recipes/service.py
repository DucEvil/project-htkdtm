"""Xếp hạng theo độ phủ nguyên liệu và Jaccard, thống kê gộp theo ngày."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.recipes.ingredients import accepted_terms, clean, pantry
from app.recipes.models import Recipe, RecipeSearchDaily
from app.recipes.schemas import RecipeQuery, RecipeResults, RecipeStats, Suggestion

LIMIT = 9


def match(available: set[str], terms: list[str]) -> tuple[list[str], list[str]]:
    # Khớp chính xác trước. Một đầu vào chỉ thay thế tối đa một nguyên liệu trong công thức.
    matched = available.intersection(terms)
    remaining = available - matched
    for name in terms:
        if name not in matched and (aliases := remaining & accepted_terms(name)):
            matched.add(name)
            remaining.remove(min(aliases))
    return [t for t in terms if t in matched], [t for t in terms if t not in matched]


def recommend(db: Session, query: RecipeQuery) -> RecipeResults:
    available = pantry(query.ingredients)
    size = db.scalar(select(func.count(Recipe.food_id)))
    stmt = select(Recipe.food_id, Recipe.name, Recipe.minutes, Recipe.terms)
    if query.max_minutes is not None:
        stmt = stmt.where(Recipe.minutes <= query.max_minutes)
    ranked = []
    for food_id, name, minutes, terms in db.execute(stmt):
        matched, missing = match(available, terms)
        if not matched:
            continue
        coverage = len(matched) / len(terms)
        jaccard = len(matched) / (len(available) + len(missing))
        score = 0.6 * coverage + 0.4 * jaccard
        key = (-score, -len(matched), minutes, food_id)
        ranked.append((key, clean(name).casefold(), food_id, matched, missing, coverage))

    # Chọn biến thể khớp nhất của mỗi tên món, chỉ tải hướng dẫn cho các món sẽ trả.
    best = {}
    for _, name, food_id, matched, missing, coverage in sorted(ranked):
        if name not in best:
            best[name] = (food_id, matched, missing, coverage)
        if len(best) == LIMIT:
            break
    ids = [item[0] for item in best.values()]
    recipes = {r.food_id: r for r in db.scalars(select(Recipe).where(Recipe.food_id.in_(ids)))}
    results = []
    for food_id, matched, missing, coverage in best.values():
        recipe = recipes[food_id]
        results.append(
            Suggestion(
                food_id=food_id,
                name=recipe.name,
                minutes=recipe.minutes,
                servings=recipe.servings,
                ingredients=recipe.ingredients,
                steps=recipe.steps,
                matched=matched,
                missing=missing,
                coverage=round(coverage, 4),
            )
        )
    return RecipeResults(catalog_size=size, suggestions=results)


def _today():
    return (datetime.now(UTC) + timedelta(hours=7)).date()


def record_search(db: Session, result: RecipeResults) -> None:
    # Cập nhật nguyên tử, không lưu tên nguyên liệu, vị trí hay tài khoản.
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    table = RecipeSearchDaily
    found = int(bool(result.suggestions))
    full = int(any(not recipe.missing for recipe in result.suggestions))
    stmt = insert(table).values(day=_today(), searches=1, with_results=found, full_matches=full)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[table.day],
            set_={
                "searches": table.searches + 1,
                "with_results": table.with_results + found,
                "full_matches": table.full_matches + full,
            },
        )
    )
    db.commit()


def statistics(db: Session) -> RecipeStats:
    daily = RecipeSearchDaily
    today = _today()
    counts = db.execute(
        select(
            func.sum(daily.searches), func.sum(daily.with_results), func.sum(daily.full_matches)
        ).where(daily.day.between(today - timedelta(days=29), today))
    ).one()
    return RecipeStats(
        catalog_size=db.scalar(select(func.count(Recipe.food_id))),
        searches=counts[0] or 0,
        with_results=counts[1] or 0,
        full_matches=counts[2] or 0,
    )
