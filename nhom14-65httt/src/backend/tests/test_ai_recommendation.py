"""Unit and scorer integration regression tests for AI region normalization (BIZ-01)."""

from __future__ import annotations

import unicodedata
from types import SimpleNamespace

import numpy as np
import pytest

from app.ai.explainer import Explainer
from app.ai.feature_encoder import FeatureEncoder
from app.ai.region_normalizer import normalize_region, normalize_regions
from app.ai.scorer import RecommendationScorer, ScoredCandidate


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("north", "north"),
        ("central", "central"),
        ("south", "south"),
        ("Bắc", "north"),
        ("Trung", "central"),
        ("Nam", "south"),
        ("Miền Bắc", "north"),
        ("Miền Trung", "central"),
        ("Miền Nam", "south"),
        ("  BẮC  ", "north"),
        ("\tMiền trung\n", "central"),
        (" SOUTH ", "south"),
        (unicodedata.normalize("NFD", "Miền Bắc"), "north"),
        (unicodedata.normalize("NFD", "Bắc"), "north"),
        (None, None),
        ("", None),
        ("   \t\n ", None),
        ("Chưa xác minh", None),
        ("Bắc Trung Bộ", None),
        ("west", None),
        (123, None),
        (["north"], None),
    ],
)
def test_normalize_region_maps_supported_aliases_and_rejects_unknowns(raw_value, expected):
    assert normalize_region(raw_value) == expected


def test_normalize_regions_deduplicates_aliases_and_preserves_input():
    raw_input = ["Bắc", "north", "  Miền Bắc ", "Chưa xác minh", "Nam", None]
    snapshot = list(raw_input)
    result = normalize_regions(raw_input)
    assert result == {"north", "south"}
    assert raw_input == snapshot
    assert normalize_regions(None) == set()
    # Must not iterate characters of a single string
    assert normalize_regions("north") == set()


@pytest.mark.parametrize(
    ("region_value", "expected_region_vec"),
    [
        ("north", [1.0, 0.0, 0.0]),
        ("Bắc", [1.0, 0.0, 0.0]),
        ("Miền Bắc", [1.0, 0.0, 0.0]),
        ("central", [0.0, 1.0, 0.0]),
        ("Trung", [0.0, 1.0, 0.0]),
        ("south", [0.0, 0.0, 1.0]),
        ("Nam", [0.0, 0.0, 1.0]),
        ("Chưa xác minh", [0.0, 0.0, 0.0]),
        ("", [0.0, 0.0, 0.0]),
        (None, [0.0, 0.0, 0.0]),
    ],
)
def test_encode_dish_region_vector_for_dict_and_object_inputs(region_value, expected_region_vec):
    vocab = ["bò", "hành"]
    dict_vec = FeatureEncoder.encode_dish(
        {"region": region_value, "spiciness_level": 0, "ingredients": []},
        vocab,
    )
    obj_vec = FeatureEncoder.encode_dish(
        SimpleNamespace(region=region_value, spiciness_level=0, ingredients=[]),
        vocab,
    )
    for vec in (dict_vec, obj_vec):
        assert vec.dtype == np.float32
        assert vec.shape == (4 + len(vocab),)
        np.testing.assert_allclose(vec[:3], np.array(expected_region_vec, dtype=np.float32))


def test_encode_dish_missing_region_does_not_default_to_north():
    dict_vec = FeatureEncoder.encode_dish({"spiciness_level": 0, "ingredients": []}, [])
    obj_vec = FeatureEncoder.encode_dish(SimpleNamespace(spiciness_level=0, ingredients=[]), [])
    np.testing.assert_allclose(dict_vec[:3], np.array([0.0, 0.0, 0.0], dtype=np.float32))
    np.testing.assert_allclose(obj_vec[:3], np.array([0.0, 0.0, 0.0], dtype=np.float32))


@pytest.mark.parametrize(
    ("regions", "expected_region_vec"),
    [
        (["Bắc"], [1.0, 0.0, 0.0]),
        (["Trung"], [0.0, 1.0, 0.0]),
        (["Nam"], [0.0, 0.0, 1.0]),
        (["Bắc", "north", "Nam"], [0.5, 0.0, 0.5]),
        (["Trung", "central", "BẮC"], [0.5, 0.5, 0.0]),
        (["Bắc", "Miền Bắc", "north"], [1.0, 0.0, 0.0]),
        (["Nam", "Chưa xác minh"], [0.0, 0.0, 1.0]),
        ([], [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0]),
        (None, [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0]),
        (["Chưa xác minh", "west"], [0.0, 0.0, 0.0]),
    ],
)
def test_encode_user_preference_region_weights_and_immutability(regions, expected_region_vec):
    original = list(regions) if isinstance(regions, list) else regions
    dict_vec = FeatureEncoder.encode_user_preference(
        {"regions": regions, "spice_level": 0, "liked_ingredients": []},
        [],
    )
    obj_vec = FeatureEncoder.encode_user_preference(
        SimpleNamespace(regions=regions, spice_level=0, liked_ingredients=[]),
        [],
    )
    for vec in (dict_vec, obj_vec):
        assert vec.dtype == np.float32
        assert vec.shape == (4,)
        np.testing.assert_allclose(
            vec[:3], np.array(expected_region_vec, dtype=np.float32), atol=1e-6
        )
    if isinstance(regions, list):
        assert regions == original


def test_non_region_feature_dimensions_and_semantics_are_preserved():
    vocab = ["bò", "gà", "ớt"]
    dish_vec = FeatureEncoder.encode_dish(
        {"region": "Miền Trung", "spiciness_level": 2, "ingredients": ["Bò", "ớt"]},
        vocab,
    )
    user_vec = FeatureEncoder.encode_user_preference(
        {"regions": ["Trung"], "spice_level": 3, "liked_ingredients": ["bò", "gà"]},
        vocab,
    )
    assert dish_vec.dtype == np.float32
    assert user_vec.dtype == np.float32
    assert dish_vec.shape == (4 + len(vocab),)
    assert user_vec.shape == (4 + len(vocab),)
    np.testing.assert_allclose(
        dish_vec, np.array([0.0, 1.0, 0.0, 2.0 / 3.0, 1.0, 0.0, 1.0], dtype=np.float32)
    )
    np.testing.assert_allclose(
        user_vec, np.array([0.0, 1.0, 0.0, 1.0, 0.5, 0.5, 0.0], dtype=np.float32)
    )


@pytest.mark.parametrize(
    ("dish_region", "user_regions", "expected_similarity"),
    [
        ("Bắc", ["Bắc"], 1.0),
        ("Bắc", ["north"], 1.0),
        ("north", ["Miền Bắc"], 1.0),
        ("Miền Trung", ["central"], 1.0),
        ("Nam", ["south"], 1.0),
        ("Nam", ["Bắc"], 0.0),
        ("Chưa xác minh", ["Bắc"], 0.0),
    ],
)
def test_cosine_similarity_region_only_matches_across_aliases(
    dish_region, user_regions, expected_similarity
):
    dish_vec = FeatureEncoder.encode_dish(
        {"region": dish_region, "spiciness_level": 0, "ingredients": []},
        [],
    )
    user_vec = FeatureEncoder.encode_user_preference(
        {"regions": user_regions, "spice_level": 0, "liked_ingredients": []},
        [],
    )
    sim = FeatureEncoder.cosine_similarity(dish_vec, user_vec)
    assert sim == pytest.approx(expected_similarity, abs=1e-6)


def test_production_scorer_ranks_matching_vietnamese_region_first():
    scorer = RecommendationScorer()
    # Put non-matching dish BEFORE matching dish to rule out input-order bias
    candidates = [
        {
            "menu_item_id": 201,
            "restaurant_id": 10,
            "canonical_dish_id": 2,
            "dish_name": "Cơm tấm sườn",
            "price": 50000,
            "distance_km": 1.0,
            "region": "Nam",
            "spiciness_level": 0,
            "ingredients": [],
            "restaurant_name": "Quán Nam",
        },
        {
            "menu_item_id": 202,
            "restaurant_id": 11,
            "canonical_dish_id": 1,
            "dish_name": "Phở bò tái",
            "price": 45000,
            "distance_km": 1.0,
            "region": "Bắc",
            "spiciness_level": 0,
            "ingredients": [],
            "restaurant_name": "Quán Bắc",
        },
    ]
    user_preference = {
        "regions": ["Bắc"],
        "spice_level": 0,
        "liked_ingredients": [],
    }

    scored = scorer.score_candidates(candidates, user_preference, feedback_map={})
    assert [item.menu_item_id for item in scored] == [202, 201]

    north_item, south_item = scored
    assert north_item.similarity_score == pytest.approx(1.0, abs=1e-4)
    assert south_item.similarity_score == pytest.approx(0.0, abs=1e-4)
    # distance_score = 1 - 1.0/5.0 = 0.8; no feedback -> (0.70*sim + 0.20*dist) / 0.90
    expected_north_total = round((0.70 * 1.0 + 0.20 * 0.8) / 0.90, 4)
    expected_south_total = round((0.70 * 0.0 + 0.20 * 0.8) / 0.90, 4)
    assert north_item.total_score == pytest.approx(expected_north_total, abs=1e-4)
    assert south_item.total_score == pytest.approx(expected_south_total, abs=1e-4)
    assert north_item.total_score > south_item.total_score


def _candidate(
    region: str, *, spice: int = 1, ingredients: list[str] | None = None
) -> ScoredCandidate:
    return ScoredCandidate(
        menu_item_id=1,
        restaurant_id=1,
        canonical_dish_id=1,
        dish_name="Món thử nghiệm",
        price=45000,
        distance_km=1.2,
        region=region,
        spiciness_level=spice,
        ingredients=ingredients if ingredients is not None else ["bò"],
        restaurant_name="Quán thử nghiệm",
    )


@pytest.mark.parametrize(
    ("dish_region", "user_pref", "expected_region_reason"),
    [
        ("Bắc", {"regions": ["north"]}, "Phù hợp sở thích ẩm thực miền Bắc của bạn."),
        ("north", {"regions": ["Bắc"]}, "Phù hợp sở thích ẩm thực miền Bắc của bạn."),
        ("Miền Bắc", {"regions": ["BẮC"]}, "Phù hợp sở thích ẩm thực miền Bắc của bạn."),
        ("Trung", {"regions": ["central"]}, "Phù hợp sở thích ẩm thực miền Trung của bạn."),
        ("south", {"regions": ["Miền Nam"]}, "Phù hợp sở thích ẩm thực miền Nam của bạn."),
        (
            "Bắc",
            {"regions": ["Bắc", "north", "Miền Bắc"]},
            "Phù hợp sở thích ẩm thực miền Bắc của bạn.",
        ),
        ("Bắc", {"region": "north"}, "Phù hợp sở thích ẩm thực miền Bắc của bạn."),
    ],
)
def test_explainer_generates_single_vietnamese_region_reason_for_matching_aliases(
    dish_region, user_pref, expected_region_reason
):
    cand = _candidate(dish_region)
    reasons = Explainer.explain(cand, user_pref)
    region_reasons = [r for r in reasons if r.startswith("Phù hợp sở thích ẩm thực ")]
    assert region_reasons == [expected_region_reason]
    # Explainer must not mutate candidate.region
    assert cand.region == dish_region


@pytest.mark.parametrize(
    ("dish_region", "user_pref"),
    [
        ("Nam", {"regions": ["Bắc"]}),
        ("Chưa xác minh", {"regions": ["Bắc"]}),
        ("Bắc", {"regions": ["Chưa xác minh"]}),
        ("Chưa xác minh", {"regions": ["Chưa xác minh"]}),
        ("Bắc", {"regions": []}),
        ("Bắc", {}),
    ],
)
def test_explainer_omits_region_reason_when_unmatched_or_unknown(dish_region, user_pref):
    cand = _candidate(dish_region, spice=2, ingredients=["bò"])
    reasons = Explainer.explain(
        cand,
        user_pref | {"spice_level": 2, "liked_ingredients": ["bò"]},
    )
    assert not any(r.startswith("Phù hợp sở thích ẩm thực ") for r in reasons)
    assert any("Mức độ cay phù hợp" in r for r in reasons)
    assert any("Có nguyên liệu bạn yêu thích: bò." in r for r in reasons)
    assert any("Cách bạn khoảng 1.2 km" in r for r in reasons)
