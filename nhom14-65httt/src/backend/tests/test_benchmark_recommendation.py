"""Kiểm tra tập mô phỏng, đối chứng và cách gán nhãn Precision@5."""

from app.ai.config import CONTENT_WEIGHTS
from app.ai.ingredient_names import contains_excluded, exclusion_terms
from scripts.benchmark_recommendation import (
    build_candidate_pool,
    build_test_profiles,
    compare_content_weights,
    is_relevant,
    run_synthetic,
    simulate_history,
)


def test_profiles_are_reproducible_and_consistent():
    profiles = build_test_profiles()
    assert len(profiles) == 30
    assert profiles == build_test_profiles()
    history_ids = {p["user_id"] for p in build_test_profiles(100, seed=2025)}
    for profile in profiles:
        assert profile["user_id"] not in history_ids
        liked = profile["liked_ingredients"]
        assert len(set(liked)) == 2
        terms = exclusion_terms(set(profile["avoided_ingredients"]))
        assert not any(contains_excluded(name, terms) for name in liked)


def test_development_uses_separate_profiles_and_includes_current_weights():
    dev_ids = {p["user_id"] for p in build_test_profiles(seed=2024)}
    assert not dev_ids.intersection(p["user_id"] for p in build_test_profiles())
    results = compare_content_weights()
    assert len(results) == 3 and CONTENT_WEIGHTS in results
    assert all(0 <= precision <= 1 for precision in results.values())


def test_popularity_only_counts_views_and_orders_from_history():
    pool = build_candidate_pool()
    assert all(r["order_count"] == r["view_count"] == 0 for r in pool)
    simulate_history(pool)
    counts = [(r["order_count"], r["view_count"]) for r in pool]
    assert sum(orders for orders, _ in counts) == 100
    assert sum(views for _, views in counts) == 500
    assert all(0 <= orders <= views for orders, views in counts)
    assert all(r["view_count"] == 0 for r in pool if not r["menu_item"]["is_available"])
    simulate_history(pool)
    assert counts == [(r["order_count"], r["view_count"]) for r in pool]


def test_relevance_uses_aliases_and_still_requires_matching_region():
    item = {"region": "north", "spiciness_level": 3, "ingredients": ["thịt heo"]}
    profile = {"regions": ["north"], "spice_level": 0, "liked_ingredients": ["thịt lợn"]}
    assert is_relevant(item, profile)
    assert not is_relevant(item, {**profile, "regions": ["south"]})
    assert not is_relevant(item, {**profile, "liked_ingredients": ["thịt bò"]})


def test_offline_comparison_meets_targets_for_all_profiles(capsys):
    run_synthetic()
    report = capsys.readouterr().out
    assert "30/30" in report
    assert "500 lượt xem, 100 lượt đặt" in report
