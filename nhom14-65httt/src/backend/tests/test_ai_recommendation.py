"""Unit and scorer integration regression tests for AI region normalization (BIZ-01)."""

from __future__ import annotations

import math
import unicodedata
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import numpy as np
import pytest
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.ai.baseline import BaselineRecommender
from app.ai.candidate_filter import CandidateFilter, haversine_distance
from app.ai.config import DEFAULT_TOP_K, MAX_TOP_K
from app.ai.diversifier import Diversifier
from app.ai.explainer import Explainer
from app.ai.feature_encoder import FeatureEncoder
from app.ai.region_normalizer import normalize_region, normalize_regions
from app.ai.schemas import (
    RecommendationRequestSchema,
    RecommendationResponseSchema,
    RecommendedItemSchema,
)
from app.ai.scorer import RecommendationScorer, ScoredCandidate, compute_distance_score
from app.ai.service import RecommendationService
from app.ai.taste_history import TasteHistory
from app.auth.utils import create_token
from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.preferences.models import Preference
from app.restaurants.models import Restaurant
from app.tracking.models import (
    EventType,
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)
from app.tracking.simulation import simulated_menu_ids
from app.users.models import User, UserRole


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


@pytest.mark.parametrize(
    ("level", "expected"),
    [(None, 0.0), (-1, 0.0), (0, 0.0), (1, 1 / 3), (2, 2 / 3), (3, 1.0), (4, 1.0)],
)
def test_dish_and_preference_use_the_same_spice_scale(level, expected):
    dish = FeatureEncoder.encode_dish({"spiciness_level": level}, [])
    preference = FeatureEncoder.encode_user_preference({"spice_level": level}, [])
    assert dish[3] == pytest.approx(expected)
    assert preference[3] == pytest.approx(expected)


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
    # Hai món cùng mức không cay. Món miền Nam chỉ khớp nhóm độ cay.
    spice_only = 0.25 / (0.35 + 0.25)
    assert south_item.similarity_score == pytest.approx(spice_only, abs=1e-4)
    # distance_score = 1 - 1.0/5.0 = 0.8; no feedback -> (0.70*sim + 0.20*dist) / 0.90
    expected_north_total = round((0.70 * 1.0 + 0.20 * 0.8) / 0.90, 4)
    expected_south_total = round((0.70 * spice_only + 0.20 * 0.8) / 0.90, 4)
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


def test_aliases_share_one_feature_and_explanation_uses_menu_name():
    dishes = [{"ingredients": ["thịt heo"]}, {"ingredients": ["thịt lợn"]}]
    vocab = RecommendationScorer()._build_ingredient_vocab(dishes)
    assert vocab == ["thịt lợn"]
    preference = {"liked_ingredients": ["pork"]}
    assert FeatureEncoder.encode_user_preference(preference, vocab)[-1] == 1
    assert FeatureEncoder.encode_dish(dishes[0], vocab)[-1] == 1
    candidate = _candidate("Bắc", ingredients=["thịt lợn"])
    reasons = Explainer.explain(candidate, preference, actual_ingredients=["thịt heo"])
    assert "Có nguyên liệu bạn yêu thích: thịt heo." in reasons
    missing = Explainer.explain(candidate, preference, actual_ingredients=[])
    assert not any("nguyên liệu" in reason for reason in missing)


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


def _sample_item(rank: int, menu_item_id: int) -> RecommendedItemSchema:
    return RecommendedItemSchema(
        rank=rank,
        menu_item_id=menu_item_id,
        canonical_dish_id=menu_item_id,
        dish_name=f"Món {menu_item_id}",
        restaurant_id=1,
        restaurant_name="Quán 1",
        price=45000,
        distance_km=1.0,
        score=0.9,
        similarity_score=0.9,
        distance_score=0.8,
        feedback_score=0.0,
        reasons=["Cách bạn khoảng 1.0 km – trong vùng giao hàng."],
    )


def test_top_k_config_constants_match_top_5_contract():
    assert DEFAULT_TOP_K == 5
    assert MAX_TOP_K == 5


@pytest.mark.parametrize(
    ("extra", "expected_top_k"),
    [
        ({}, 5),
        ({"top_k": None}, None),
        ({"top_k": 1}, 1),
        ({"top_k": 3}, 3),
        ({"top_k": 5}, 5),
    ],
)
def test_request_schema_accepts_valid_top_k_values(extra, expected_top_k):
    payload = RecommendationRequestSchema(
        latitude=21.0285,
        longitude=105.8542,
        session_id=str(uuid4()),
        **extra,
    )
    assert payload.top_k == expected_top_k


@pytest.mark.parametrize("invalid_top_k", [-1, 0, 6, 10])
def test_request_schema_rejects_invalid_top_k_values(invalid_top_k):
    with pytest.raises(ValidationError) as exc_info:
        RecommendationRequestSchema(
            latitude=21.0285,
            longitude=105.8542,
            session_id=str(uuid4()),
            top_k=invalid_top_k,
        )
    assert any(err["loc"] == ("top_k",) for err in exc_info.value.errors())


def test_response_item_rank_and_items_boundaries():
    assert _sample_item(rank=1, menu_item_id=1).rank == 1
    assert _sample_item(rank=5, menu_item_id=5).rank == 5

    for invalid_rank in (0, 6):
        with pytest.raises(ValidationError) as exc_info:
            _sample_item(rank=invalid_rank, menu_item_id=1)
        assert any(err["loc"] == ("rank",) for err in exc_info.value.errors())

    valid_response = RecommendationResponseSchema(
        request_id=str(uuid4()),
        algorithm_version="content_v1",
        is_personalized=True,
        items=[_sample_item(rank=i, menu_item_id=i) for i in range(1, 6)],
        total_candidates_after_filter=7,
    )
    assert len(valid_response.items) == 5

    with pytest.raises(ValidationError) as exc_info:
        RecommendationResponseSchema(
            request_id=str(uuid4()),
            algorithm_version="content_v1",
            is_personalized=True,
            items=[_sample_item(rank=(i % 5) + 1, menu_item_id=i) for i in range(1, 7)],
            total_candidates_after_filter=7,
        )
    assert any(err["loc"] == ("items",) for err in exc_info.value.errors())


@pytest.fixture
def recommendation_pool_api(restaurant_api):
    client, engine = restaurant_api
    dishes = [
        ("Phở bò tái", "Bắc", 0),
        ("Bún chả Hà Nội", "Bắc", 0),
        ("Bún bò Huế", "Trung", 2),
        ("Mì Quảng gà", "Trung", 1),
        ("Cơm tấm sườn", "Nam", 0),
        ("Bánh xèo", "Nam", 0),
        ("Miến lươn Nghệ An", "Trung", 1),
    ]
    with Session(engine) as db:
        canonical_ids = []
        for idx, (name, region, spice) in enumerate(dishes, start=101):
            canon = CanonicalDish(
                id=idx,
                name=name,
                region=region,
                spice_level=spice,
                method="nước",
                ingredients=["bò"] if idx % 2 == 1 else ["heo"],
            )
            db.add(canon)
            canonical_ids.append((idx, name))
        db.flush()
        for item_idx, (canon_id, name) in enumerate(canonical_ids, start=201):
            db.add(
                MenuItem(
                    id=item_idx,
                    restaurant_id=1,
                    canonical_dish_id=canon_id,
                    name=f"{name} đặc biệt",
                    price=45000 + item_idx * 100,
                    is_available=True,
                    ingredients_verified=True,
                )
            )
        db.commit()
    return client, engine


def _auth_headers(user_id: int = 1) -> dict[str, str]:
    return {"Authorization": "Bearer " + create_token(user_id, "access")}


def _assert_persisted_tracking(
    engine,
    body: dict,
    *,
    user_id: int,
    session_id: str,
    expected_simulated: bool | None = None,
    simulated_items: frozenset[int] | None = None,
) -> list[RecommendationImpression]:
    request_uuid = UUID(body["request_id"])
    with Session(engine) as db:
        rec_request = db.get(RecommendationRequest, request_uuid)
        assert rec_request is not None
        assert rec_request.user_id == user_id
        assert rec_request.session_id == UUID(session_id)
        assert rec_request.algorithm_version == body["algorithm_version"]

        impressions = db.scalars(
            select(RecommendationImpression)
            .where(RecommendationImpression.request_id == request_uuid)
            .order_by(RecommendationImpression.rank.asc())
        ).all()
        expected_pairs = [(item["rank"], item["menu_item_id"]) for item in body["items"]]
        actual_pairs = [(imp.rank, imp.menu_item_id) for imp in impressions]
        assert len(impressions) == len(body["items"])
        assert actual_pairs == expected_pairs
        assert len({imp.rank for imp in impressions}) == len(impressions)
        assert len({imp.menu_item_id for imp in impressions}) == len(impressions)
        assert all(imp.displayed_at is None for imp in impressions)
        if expected_simulated is not None:
            assert rec_request.is_simulated is expected_simulated
            assert all(imp.is_simulated is expected_simulated for imp in impressions)
        else:
            user = db.get(User, user_id)
            user_simulated = bool(user.is_simulated) if user is not None else False
            sim_items = simulated_menu_ids(db, (imp.menu_item_id for imp in impressions))
            if simulated_items is not None:
                expected_sim_set = set(
                    simulated_items.intersection(imp.menu_item_id for imp in impressions)
                )
                assert sim_items == expected_sim_set
            assert rec_request.is_simulated is bool(user_simulated or sim_items)
            assert all(
                imp.is_simulated is bool(user_simulated or imp.menu_item_id in sim_items)
                for imp in impressions
            )
        return impressions


@pytest.mark.parametrize(
    ("top_k_field", "expected_count"),
    [
        ({}, 5),
        ({"top_k": None}, 5),
        ({"top_k": 1}, 1),
        ({"top_k": 3}, 3),
        ({"top_k": 5}, 5),
    ],
)
def test_cold_start_recommendations_respect_top_k_and_persist_impressions(
    recommendation_pool_api, top_k_field, expected_count
):
    client, engine = recommendation_pool_api
    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, **top_k_field},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == "explore_v1"
    assert body["is_personalized"] is False
    assert body["total_candidates_after_filter"] == 7
    assert len(body["items"]) == expected_count
    assert [item["rank"] for item in body["items"]] == list(range(1, expected_count + 1))
    assert len({item["menu_item_id"] for item in body["items"]}) == expected_count
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


@pytest.mark.parametrize("top_k", [1, 5])
def test_personalized_recommendations_respect_top_k_and_persist_impressions(
    recommendation_pool_api, top_k
):
    client, engine = recommendation_pool_api
    with Session(engine) as db:
        db.add(
            Preference(
                user_id=1,
                regions=["Bắc"],
                spice_level=0,
                liked_ingredients=["bò"],
                avoided_ingredients=[],
                exploration_level=1,
            )
        )
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": top_k},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == "content_v2"
    assert body["is_personalized"] is True
    assert body["total_candidates_after_filter"] == 7
    assert len(body["items"]) == top_k
    assert [item["rank"] for item in body["items"]] == list(range(1, top_k + 1))
    assert len({item["menu_item_id"] for item in body["items"]}) == top_k
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


@pytest.mark.parametrize("invalid_top_k", [0, 6, 10])
def test_invalid_top_k_http_requests_return_422_without_persisting_tracking(
    recommendation_pool_api, invalid_top_k
):
    client, engine = recommendation_pool_api
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={
            "latitude": 21.0,
            "longitude": 105.0,
            "session_id": str(uuid4()),
            "top_k": invalid_top_k,
        },
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert any("top_k" in item["field"] for item in error["details"])

    with Session(engine) as db:
        assert db.scalars(select(RecommendationRequest)).all() == []
        assert db.scalars(select(RecommendationImpression)).all() == []


def test_insufficient_candidates_returns_available_items_and_matching_impressions(
    recommendation_pool_api,
):
    client, engine = recommendation_pool_api
    with Session(engine) as db:
        for item in db.scalars(select(MenuItem).where(MenuItem.id > 202)).all():
            item.is_available = False
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_candidates_after_filter"] == 2
    assert len(body["items"]) == 2
    assert [item["rank"] for item in body["items"]] == [1, 2]
    assert body["note"]
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


def test_empty_candidates_returns_empty_list_and_persists_request_without_impressions(
    recommendation_pool_api,
):
    client, engine = recommendation_pool_api
    with Session(engine) as db:
        for item in db.scalars(select(MenuItem)).all():
            item.is_available = False
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_candidates_after_filter"] == 0
    assert body["items"] == []
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


def test_top_5_recommendations_are_fully_trackable_through_tracking_api(recommendation_pool_api):
    client, engine = recommendation_pool_api
    session_id = str(uuid4())
    rec_response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert rec_response.status_code == 200
    body = rec_response.json()
    assert len(body["items"]) == 5
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)

    now = datetime.now(UTC)
    impression_time = (now - timedelta(seconds=2)).isoformat()
    click_time = (now - timedelta(seconds=1)).isoformat()
    request_id = body["request_id"]
    rank_5_item = body["items"][-1]
    assert rank_5_item["rank"] == 5

    events = [
        {
            "event_id": str(uuid4()),
            "session_id": session_id,
            "event_type": "impression",
            "request_id": request_id,
            "menu_item_id": item["menu_item_id"],
            "occurred_at": impression_time,
        }
        for item in body["items"]
    ]
    events.append(
        {
            "event_id": str(uuid4()),
            "session_id": session_id,
            "event_type": "click",
            "request_id": request_id,
            "menu_item_id": rank_5_item["menu_item_id"],
            "occurred_at": click_time,
        }
    )

    track_response = client.post(
        "/api/v1/tracking/events",
        headers=_auth_headers(1),
        json={"events": events},
    )
    assert track_response.status_code == 200, track_response.text
    assert track_response.json() == {"accepted": 6, "duplicates": 0}

    with Session(engine) as db:
        impressions = db.scalars(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == UUID(request_id)
            )
        ).all()
        assert len(impressions) == 5
        assert all(imp.displayed_at is not None for imp in impressions)

        persisted_events = db.scalars(
            select(InteractionEvent).where(InteractionEvent.request_id == UUID(request_id))
        ).all()
        assert len(persisted_events) == 6
        assert all(ev.user_id == 1 and ev.session_id == UUID(session_id) for ev in persisted_events)


def test_save_tracking_rejects_invalid_internal_invariants_before_db_writes(
    recommendation_pool_api,
):
    _, engine = recommendation_pool_api
    # 1. Rank gap (valid schema items, but non-contiguous ranks 1 and 3)
    with Session(engine) as db:
        with pytest.raises(ValueError, match="contiguous"):
            RecommendationService._save_tracking(
                db,
                1,
                uuid4(),
                "content_v1",
                [_sample_item(1, 201), _sample_item(3, 202)],
                is_simulated=False,
            )

    # 2. Duplicate menu_item_id
    with Session(engine) as db:
        with pytest.raises(ValueError, match="Duplicate menu_item_id"):
            RecommendationService._save_tracking(
                db,
                1,
                uuid4(),
                "content_v1",
                [_sample_item(1, 201), _sample_item(2, 201)],
                is_simulated=False,
            )

    # 3. Exceeds MAX_TOP_K (uses model_construct strictly to test internal defensive boundary)
    overflow_items = [_sample_item(i, 200 + i) for i in range(1, 6)] + [
        RecommendedItemSchema.model_construct(rank=6, menu_item_id=206)
    ]
    with Session(engine) as db:
        with pytest.raises(ValueError, match="exceeds MAX_TOP_K"):
            RecommendationService._save_tracking(
                db, 1, uuid4(), "content_v1", overflow_items, is_simulated=False
            )

    with Session(engine) as verify_db:
        assert verify_db.scalars(select(RecommendationRequest)).all() == []
        assert verify_db.scalars(select(RecommendationImpression)).all() == []

    # 4. Empty list is accepted and creates 1 Request with 0 Impressions
    session_uuid = uuid4()
    with Session(engine) as db:
        req_id = RecommendationService._save_tracking(
            db, 1, session_uuid, "explore_v1", [], is_simulated=False
        )
    with Session(engine) as verify_db:
        assert verify_db.get(RecommendationRequest, req_id) is not None
        assert verify_db.scalars(select(RecommendationImpression)).all() == []


@pytest.mark.parametrize(
    ("distance_km", "radius_km", "expected"),
    [
        (0.0, 5.0, 1.0),
        (1.0, 5.0, 0.8),
        (2.5, 5.0, 0.5),
        (5.0, 5.0, 0.0),
        (6.0, 5.0, 0.0),
        (6.0, 10.0, 0.4),
        (8.0, 10.0, 0.2),
        (1.5, 2.0, 0.25),
        (25.0, 50.0, 0.5),
        (0.05, 0.1, 0.5),
    ],
)
def test_compute_distance_score_scales_with_actual_radius(distance_km, radius_km, expected):
    assert compute_distance_score(distance_km, radius_km) == pytest.approx(expected, abs=1e-9)


def test_compute_distance_score_default_radius_compatibility():
    assert compute_distance_score(1.0) == pytest.approx(0.8, abs=1e-9)
    assert RecommendationScorer._compute_distance_score(1.0) == pytest.approx(0.8, abs=1e-9)


@pytest.mark.parametrize(
    ("distance_km", "radius_km"),
    [
        (1.0, 0.0),
        (1.0, -5.0),
        (1.0, math.nan),
        (1.0, math.inf),
        (1.0, -math.inf),
        (-0.1, 5.0),
        (math.nan, 5.0),
        (math.inf, 5.0),
    ],
)
def test_compute_distance_score_rejects_invalid_numeric_inputs(distance_km, radius_km):
    with pytest.raises(ValueError):
        compute_distance_score(distance_km, radius_km)


def test_scorer_propagates_custom_radius_and_breaks_distance_ties_above_5km():
    scorer = RecommendationScorer()
    # Put farther candidate BEFORE closer candidate to rule out input-order bias
    candidates = [
        {
            "menu_item_id": 301,
            "restaurant_id": 21,
            "canonical_dish_id": 1,
            "dish_name": "Phở xa 8km",
            "price": 45000,
            "distance_km": 8.0,
            "region": "Bắc",
            "spiciness_level": 0,
            "ingredients": [],
            "restaurant_name": "Quán 8km",
        },
        {
            "menu_item_id": 302,
            "restaurant_id": 22,
            "canonical_dish_id": 2,
            "dish_name": "Phở gần 6km",
            "price": 45000,
            "distance_km": 6.0,
            "region": "Bắc",
            "spiciness_level": 0,
            "ingredients": [],
            "restaurant_name": "Quán 6km",
        },
    ]
    user_pref = {"regions": ["Bắc"], "spice_level": 0, "liked_ingredients": []}

    scored = scorer.score_candidates(candidates, user_pref, feedback_map={}, radius_km=10.0)
    assert [item.menu_item_id for item in scored] == [302, 301]

    closer, farther = scored
    assert closer.distance_score == pytest.approx(0.4, abs=1e-4)
    assert farther.distance_score == pytest.approx(0.2, abs=1e-4)
    assert closer.total_score == pytest.approx(round((0.70 * 1.0 + 0.20 * 0.4) / 0.90, 4), abs=1e-4)
    assert farther.total_score == pytest.approx(
        round((0.70 * 1.0 + 0.20 * 0.2) / 0.90, 4), abs=1e-4
    )
    assert closer.total_score > farther.total_score


def test_scorer_preserves_feedback_weighted_formula_with_custom_radius():
    scorer = RecommendationScorer()
    candidates = [
        {
            "menu_item_id": 303,
            "restaurant_id": 23,
            "canonical_dish_id": 1,
            "dish_name": "Phở có feedback",
            "price": 45000,
            "distance_km": 6.0,
            "region": "Bắc",
            "spiciness_level": 0,
            "ingredients": [],
            "restaurant_name": "Quán Feedback",
        }
    ]
    user_pref = {"regions": ["Bắc"], "spice_level": 0, "liked_ingredients": []}
    scored = scorer.score_candidates(candidates, user_pref, {1: 0.5}, radius_km=10.0)
    assert len(scored) == 1
    item = scored[0]
    assert item.similarity_score == pytest.approx(1.0, abs=1e-4)
    assert item.distance_score == pytest.approx(0.4, abs=1e-4)
    assert item.feedback_score == pytest.approx(0.5, abs=1e-4)
    assert item.total_score == pytest.approx(
        round(0.70 * 1.0 + 0.20 * 0.4 + 0.10 * 0.5, 4), abs=1e-4
    )


@pytest.fixture
def distance_recommendation_api(restaurant_api):
    """Fixture with non-zero-distance restaurants (~1.5 km and ~6.0 km from (21.0, 105.0))."""
    client, engine = restaurant_api
    with Session(engine) as db:
        db.add_all(
            [
                Restaurant(
                    id=101,
                    name="Quán Gần 1.5km",
                    address="Hà Nội",
                    latitude=21.0135,
                    longitude=105.0,
                    delivery_radius_km=15.0,
                    status="approved",
                    opens_at=time(8),
                    closes_at=time(22),
                    accepting_orders=True,
                ),
                Restaurant(
                    id=102,
                    name="Quán Xa 6km",
                    address="Hà Nội",
                    latitude=21.0540,
                    longitude=105.0,
                    delivery_radius_km=15.0,
                    status="approved",
                    opens_at=time(8),
                    closes_at=time(22),
                    accepting_orders=True,
                ),
                Restaurant(
                    id=103,
                    name="Quán Ngoài Phạm Vi Giao",
                    address="Hà Nội",
                    latitude=21.0540,
                    longitude=105.0,
                    delivery_radius_km=3.0,
                    status="approved",
                    opens_at=time(8),
                    closes_at=time(22),
                    accepting_orders=True,
                ),
            ]
        )
        db.add_all(
            [
                CanonicalDish(
                    id=201,
                    name="Phở Gần",
                    region="Bắc",
                    spice_level=0,
                    method="nước",
                    ingredients=[],
                ),
                CanonicalDish(
                    id=202,
                    name="Phở Xa",
                    region="Bắc",
                    spice_level=0,
                    method="nước",
                    ingredients=[],
                ),
                CanonicalDish(
                    id=203,
                    name="Món Ngoài Giao",
                    region="Bắc",
                    spice_level=0,
                    method="nước",
                    ingredients=[],
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                MenuItem(
                    id=301,
                    restaurant_id=101,
                    canonical_dish_id=201,
                    name="Phở Gần 1.5km",
                    price=45000,
                    is_available=True,
                    ingredients_verified=True,
                ),
                MenuItem(
                    id=302,
                    restaurant_id=102,
                    canonical_dish_id=202,
                    name="Phở Xa 6km",
                    price=45000,
                    is_available=True,
                    ingredients_verified=True,
                ),
                MenuItem(
                    id=303,
                    restaurant_id=103,
                    canonical_dish_id=203,
                    name="Món Ngoài Giao 6km",
                    price=45000,
                    is_available=True,
                    ingredients_verified=True,
                ),
            ]
        )
        db.commit()
    return client, engine


def _seed_north_preference(engine, user_id: int = 1) -> None:
    with Session(engine) as db:
        db.add(
            Preference(
                user_id=user_id,
                regions=["Bắc"],
                spice_level=0,
                liked_ingredients=[],
                avoided_ingredients=[],
                exploration_level=1,
            )
        )
        db.commit()


@pytest.mark.parametrize("personalized", [True, False])
def test_http_recommendations_custom_large_radius_for_personalized_and_cold_start(
    distance_recommendation_api, personalized
):
    client, engine = distance_recommendation_api
    if personalized:
        _seed_north_preference(engine, user_id=1)

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={
            "latitude": 21.0,
            "longitude": 105.0,
            "session_id": session_id,
            "radius_km": 10.0,
            "top_k": 5,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == ("content_v2" if personalized else "explore_v1")
    assert body["is_personalized"] is personalized

    by_id = {item["menu_item_id"]: item for item in body["items"]}
    # Restaurant 103 (delivery_radius_km=3.0 < 6.0 km) must still be excluded
    assert set(by_id) == {301, 302}

    far_item = by_id[302]
    assert far_item["distance_km"] > 5.0
    expected_far_dist = round(1.0 - far_item["distance_km"] / 10.0, 4)
    assert far_item["distance_score"] > 0.0
    assert far_item["distance_score"] == pytest.approx(expected_far_dist, abs=1e-4)

    if personalized:
        expected_total = round(
            (0.70 * far_item["similarity_score"] + 0.20 * (1.0 - far_item["distance_km"] / 10.0))
            / 0.90,
            4,
        )
        assert far_item["score"] == pytest.approx(expected_total, abs=1e-4)
        assert [item["menu_item_id"] for item in body["items"]] == [301, 302]
    else:
        assert far_item["score"] == pytest.approx(far_item["distance_score"], abs=1e-4)
        assert far_item["similarity_score"] == 0.0
        assert far_item["feedback_score"] == 0.0

    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


@pytest.mark.parametrize("personalized", [True, False])
def test_http_recommendations_small_radius_and_hard_filter_preservation(
    distance_recommendation_api, personalized
):
    client, engine = distance_recommendation_api
    if personalized:
        _seed_north_preference(engine, user_id=1)

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={
            "latitude": 21.0,
            "longitude": 105.0,
            "session_id": session_id,
            "radius_km": 2.0,
            "top_k": 5,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["menu_item_id"] for item in body["items"]] == [301]
    near_item = body["items"][0]
    assert 1.0 < near_item["distance_km"] < 2.0
    expected_dist_score = round(1.0 - near_item["distance_km"] / 2.0, 4)
    assert near_item["distance_score"] == pytest.approx(expected_dist_score, abs=1e-4)
    if not personalized:
        assert near_item["score"] == pytest.approx(expected_dist_score, abs=1e-4)
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


@pytest.mark.parametrize("radius_field", [{}, {"radius_km": None}, {"radius_km": 5.0}])
def test_http_recommendations_default_radius_compatibility(
    distance_recommendation_api, radius_field
):
    client, engine = distance_recommendation_api
    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, **radius_field},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["menu_item_id"] for item in body["items"]] == [301]
    near_item = body["items"][0]
    expected_dist_score = round(1.0 - near_item["distance_km"] / 5.0, 4)
    assert near_item["distance_score"] == pytest.approx(expected_dist_score, abs=1e-4)
    assert near_item["score"] == pytest.approx(expected_dist_score, abs=1e-4)
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


def _filter_context(
    *,
    verified: object = True,
    include_verified_key: bool = True,
    actual_ingredients: object = ("thịt bò", "bánh phở"),
    include_actual_key: bool = True,
    actual_incomplete: bool = False,
    feature_ingredients: list[str] | None = None,
    canonical_ingredients: list[str] | None = None,
    canonical_allergens: object = None,
) -> dict:
    menu_item: dict = {"id": 1, "name": "Phở bò", "price": 45000, "is_available": True}
    if include_verified_key:
        menu_item["ingredients_verified"] = verified
    canonical: dict = {
        "id": 1,
        "region": "Bắc",
        "spiciness_level": 0,
        "ingredients": canonical_ingredients if canonical_ingredients is not None else ["thịt bò"],
    }
    if canonical_allergens is not None:
        canonical["allergens"] = canonical_allergens
    ctx: dict = {
        "menu_item": menu_item,
        "restaurant": {
            "id": 1,
            "name": "Quán 1",
            "latitude": 21.0,
            "longitude": 105.0,
            "delivery_radius_km": 5.0,
            "status": "approved",
            "accepting_orders": True,
        },
        "canonical_dish": canonical,
        "ingredients": feature_ingredients if feature_ingredients is not None else ["thịt bò"],
    }
    if include_actual_key:
        ctx["actual_ingredients"] = (
            list(actual_ingredients)
            if isinstance(actual_ingredients, tuple)
            else actual_ingredients
        )
    if actual_incomplete:
        ctx["actual_ingredients_incomplete"] = True
    return ctx


@pytest.mark.parametrize(
    ("avoided", "ingredient", "kept"),
    [
        ("đậu phộng", "Lạc rang", False),
        ("peanut", "đậu phộng", False),
        ("thịt bò", "bò viên", False),
        ("beef", "thịt bò", False),
        ("thịt heo", "thịt lợn", False),
        ("pork", "thịt ba chỉ", False),
        ("hải sản", "tôm khô", False),
        ("seafood", "nước mắm", False),
        ("cá", "cánh gà", True),
        ("dứa", "rau thơm", True),
        ("dứa", "thơm", False),
        ("ngô", "bắp bò", True),
    ],
)
def test_candidate_filter_matches_names_and_groups(avoided, ingredient, kept):
    ctx = _filter_context(actual_ingredients=[ingredient])
    result = CandidateFilter.filter_candidates([ctx], 21.0, 105.0, avoided_ingredients=[avoided])
    assert bool(result) is kept


@pytest.mark.parametrize(
    ("verified", "actual", "avoid", "ingredients_ok"),
    [
        (False, [], [], True),
        (True, ["thịt gà"], ["thịt heo"], True),
        (True, ["cánh gà"], ["cá"], True),
        (True, ["bún", "rau thơm"], ["dứa", "hải sản"], True),
        (True, ["đậu phụ"], ["đậu phộng"], True),
        (False, ["thịt gà"], ["lạc"], False),
        (True, [], ["thịt bò"], False),
        (True, ["lạc rang"], ["đậu phộng"], False),
        (True, ["bún", "tôm"], ["hải sản"], False),
        (True, ["thịt lợn"], ["bò", "thịt heo"], False),
    ],
)
@pytest.mark.parametrize(
    ("available", "accepting", "status", "delivery_margin", "search_margin", "service_ok"),
    [
        (True, True, "approved", 1, 1, True),
        (True, True, "approved", 0, 1, True),
        (True, True, "approved", 1, 0, True),
        (True, True, "approved", 0, 0, True),
        (True, True, "approved", -1, 1, False),
        (True, True, "approved", 1, -1, False),
        (False, True, "approved", 1, 1, False),
        (True, False, "approved", 1, 1, False),
        (True, True, "pending", 1, 1, False),
        (True, True, "suspended", 1, 1, False),
    ],
)
def test_candidate_filter_constraints(
    verified,
    actual,
    avoid,
    ingredients_ok,
    available,
    accepting,
    status,
    delivery_margin,
    search_margin,
    service_ok,
):
    """10 tình huống thành phần × 10 điều kiện bán và giao. Sai lệch biên tính bằng mét."""
    ctx = _filter_context(verified=verified, actual_ingredients=actual)
    distance = haversine_distance(21.01, 105.0, 21.0, 105.0)
    ctx["menu_item"]["is_available"] = available
    ctx["restaurant"].update(
        status=status,
        accepting_orders=accepting,
        delivery_radius_km=distance + delivery_margin / 1000,
    )
    result = CandidateFilter.filter_candidates(
        [ctx],
        21.01,
        105.0,
        max_radius_km=distance + search_margin / 1000,
        avoided_ingredients=avoid,
    )
    assert bool(result) is (ingredients_ok and service_ok)


@pytest.mark.parametrize("avoided", [None, []])
def test_candidate_filter_no_avoidance_keeps_unverified_and_missing_actual(avoided):
    unverified_ctx = _filter_context(verified=False, include_actual_key=False)
    result = CandidateFilter.filter_candidates(
        [unverified_ctx], user_lat=21.0, user_lng=105.0, avoided_ingredients=avoided
    )
    assert len(result) == 1


@pytest.mark.parametrize(
    ("actual_list", "avoided_list"),
    [
        (["đậu phộng", "bún"], ["đậu phộng"]),
        (["  ĐẬU PHỘNG  ", "bún"], ["đậu phộng"]),
        ([unicodedata.normalize("NFD", "đậu phộng"), "bún"], ["đậu phộng"]),
        (["dầu đậu phộng", "bún"], ["đậu phộng"]),
    ],
)
def test_candidate_filter_rejects_actual_ingredient_match_across_normalizations(
    actual_list, avoided_list
):
    ctx = _filter_context(verified=True, actual_ingredients=actual_list)
    result = CandidateFilter.filter_candidates(
        [ctx], user_lat=21.0, user_lng=105.0, avoided_ingredients=avoided_list
    )
    assert result == []


def test_candidate_filter_keeps_verified_candidate_without_avoided_match():
    ctx = _filter_context(verified=True, actual_ingredients=["thịt bò", "bánh phở"])
    result = CandidateFilter.filter_candidates(
        [ctx], user_lat=21.0, user_lng=105.0, avoided_ingredients=["đậu phộng"]
    )
    assert len(result) == 1


@pytest.mark.parametrize(
    ("verified", "include_key"),
    [
        (False, True),
        (None, True),
        (False, False),
        ("true", True),
        (1, True),
    ],
)
def test_candidate_filter_rejects_unverified_or_non_boolean_verified_when_avoiding(
    verified, include_key
):
    ctx = _filter_context(
        verified=verified,
        include_verified_key=include_key,
        actual_ingredients=["thịt bò", "bánh phở"],
    )
    result = CandidateFilter.filter_candidates(
        [ctx], user_lat=21.0, user_lng=105.0, avoided_ingredients=["đậu phộng"]
    )
    assert result == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"actual_ingredients": []},
        {"actual_ingredients": None},
        {"include_actual_key": False},
        {"actual_ingredients": ["thịt bò"], "actual_incomplete": True},
    ],
)
def test_candidate_filter_rejects_missing_actual_ingredients_without_canonical_fallback(kwargs):
    ctx = _filter_context(
        verified=True,
        feature_ingredients=["thịt bò", "bánh phở"],
        canonical_ingredients=["thịt bò", "bánh phở"],
        **kwargs,
    )
    result = CandidateFilter.filter_candidates(
        [ctx], user_lat=21.0, user_lng=105.0, avoided_ingredients=["đậu phộng"]
    )
    assert result == []


def test_candidate_filter_actual_precedence_over_canonical_contradiction():
    # Scenario A: canonical does not contain avoided ingredient, but actual does -> reject
    ctx_a = _filter_context(
        verified=True,
        actual_ingredients=["đậu phộng", "bún"],
        canonical_ingredients=["thịt bò"],
    )
    assert (
        CandidateFilter.filter_candidates(
            [ctx_a], user_lat=21.0, user_lng=105.0, avoided_ingredients=["đậu phộng"]
        )
        == []
    )

    # Scenario B: canonical lists avoided ingredient, but verified actual does not -> keep
    ctx_b = _filter_context(
        verified=True,
        actual_ingredients=["thịt bò", "bánh phở"],
        canonical_ingredients=["đậu phộng"],
    )
    assert (
        len(
            CandidateFilter.filter_candidates(
                [ctx_b], user_lat=21.0, user_lng=105.0, avoided_ingredients=["đậu phộng"]
            )
        )
        == 1
    )


@pytest.mark.parametrize(
    "bad_actual",
    [
        ["thịt bò", "   "],
        ["thịt bò", 123],
        "thịt bò",
    ],
)
def test_candidate_filter_rejects_malformed_actual_ingredients(bad_actual):
    ctx = _filter_context(verified=True, actual_ingredients=bad_actual)
    result = CandidateFilter.filter_candidates(
        [ctx], user_lat=21.0, user_lng=105.0, avoided_ingredients=["đậu phộng"]
    )
    assert result == []


@pytest.mark.parametrize("bad_avoided", [[""], ["   "], [123], "đậu phộng"])
def test_candidate_filter_rejects_malformed_avoided_input(bad_avoided):
    ctx = _filter_context(verified=True, actual_ingredients=["thịt bò"])
    with pytest.raises(ValueError):
        CandidateFilter.filter_candidates(
            [ctx], user_lat=21.0, user_lng=105.0, avoided_ingredients=bad_avoided
        )


def test_candidate_filter_benchmark_synthetic_dict_contract():
    safe_ctx = _filter_context(
        verified=True,
        actual_ingredients=["bánh phở", "thịt bò"],
        canonical_allergens=["gluten"],
    )
    allergen_hit_ctx = _filter_context(
        verified=True,
        actual_ingredients=["bánh phở", "thịt bò"],
        canonical_allergens=["peanut"],
    )
    no_allergen_ctx = _filter_context(
        verified=True,
        actual_ingredients=["bánh phở", "thịt bò"],
        canonical_allergens=None,
    )
    unverified_dict_ctx = _filter_context(
        verified=False,
        actual_ingredients=["bánh phở", "thịt bò"],
        canonical_allergens=[],
    )

    assert (
        len(
            CandidateFilter.filter_candidates(
                [safe_ctx, allergen_hit_ctx, no_allergen_ctx, unverified_dict_ctx],
                user_lat=21.0,
                user_lng=105.0,
                avoided_ingredients=["peanut"],
            )
        )
        == 2
    )


@pytest.fixture
def ingredient_filter_api(restaurant_api):
    """Seed 6 representative MenuItems testing actual ingredient provenance & verification."""
    client, engine = restaurant_api
    with Session(engine) as db:
        ing_beef = Ingredient(id=501, name="thịt bò")
        ing_pho = Ingredient(id=502, name="bánh phở")
        ing_peanut = Ingredient(id=503, name="đậu phộng")
        ing_peanut_oil = Ingredient(id=504, name="dầu đậu phộng")
        ing_bun = Ingredient(id=505, name="bún")
        db.add_all([ing_beef, ing_pho, ing_peanut, ing_peanut_oil, ing_bun])

        dishes = [
            (401, "Phở bò sạch", ["đậu phộng"]),  # canonical contradicts clean actual
            (402, "Bún đậu phộng", ["thịt bò"]),  # canonical clean, actual has peanut
            (403, "Phở chưa xác minh", ["thịt bò"]),
            (404, "Phở thiếu nguyên liệu", ["thịt bò"]),
            (405, "Phở cờ verified rỗng links", ["thịt bò"]),
            (406, "Bún dầu đậu phộng", ["bún"]),
        ]
        for cid, name, canon_ings in dishes:
            db.add(
                CanonicalDish(
                    id=cid,
                    name=name,
                    region="Bắc",
                    spice_level=0,
                    method="nước",
                    ingredients=canon_ings,
                )
            )
        db.flush()

        items_spec = [
            (401, True, [501, 502]),  # A: verified, clean actual
            (402, True, [503, 505]),  # B: verified, actual contains avoided
            (403, False, [501, 502]),  # C: unverified, clean actual
            (404, False, []),  # D: unverified, no actual links (canonical fallback only)
            (405, True, []),  # E: verified flag True, no actual links (legacy inconsistency)
            (406, True, [504, 505]),  # F: verified, compound avoided match ("dầu đậu phộng")
        ]
        for mid, verified, ing_ids in items_spec:
            db.add(
                MenuItem(
                    id=mid,
                    restaurant_id=1,
                    canonical_dish_id=mid,
                    name=f"Món {mid}",
                    price=45000,
                    is_available=True,
                    ingredients_verified=verified,
                )
            )
        db.flush()
        for mid, _verified, ing_ids in items_spec:
            for iid in ing_ids:
                db.add(MenuItemIngredient(menu_item_id=mid, ingredient_id=iid))
        db.commit()
    return client, engine


def test_http_personalized_with_avoided_ingredients_enforces_strict_verified_policy(
    ingredient_filter_api,
):
    client, engine = ingredient_filter_api
    with Session(engine) as db:
        db.add(
            Preference(
                user_id=1,
                regions=["Bắc"],
                spice_level=0,
                # Include avoided ingredient in liked_ingredients to prove avoidance precedence
                liked_ingredients=["thịt bò", "đậu phộng"],
                avoided_ingredients=["đậu phộng"],
                exploration_level=1,
            )
        )
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_personalized"] is True
    assert body["algorithm_version"] == "content_v2"
    assert body["total_candidates_after_filter"] == 1
    assert [item["menu_item_id"] for item in body["items"]] == [401]
    assert any("Có nguyên liệu bạn yêu thích: thịt bò." in r for r in body["items"][0]["reasons"])
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


@pytest.mark.parametrize("personalized", [True, False])
def test_http_no_avoidance_and_cold_start_keep_discovery_and_truthful_reasons(
    ingredient_filter_api, personalized
):
    client, engine = ingredient_filter_api
    if personalized:
        with Session(engine) as db:
            db.add(
                Preference(
                    user_id=1,
                    regions=["Bắc"],
                    spice_level=0,
                    liked_ingredients=["thịt bò"],
                    avoided_ingredients=[],
                    exploration_level=1,
                )
            )
            db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_candidates_after_filter"] == 6
    assert len(body["items"]) == 5
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)

    if personalized:
        by_id = {item["menu_item_id"]: item for item in body["items"]}
        if 401 in by_id:
            assert any("Có nguyên liệu bạn yêu thích: thịt bò." in r for r in by_id[401]["reasons"])
        # Unverified (403, 404) or missing actual links (405) must NOT claim actual ingredient match
        for unverified_id in (403, 404, 405):
            if unverified_id in by_id:
                assert not any(
                    r.startswith("Có nguyên liệu bạn yêu thích:")
                    for r in by_id[unverified_id]["reasons"]
                )


def test_http_all_candidates_excluded_by_avoidance_returns_empty_without_relaxation(
    ingredient_filter_api,
):
    client, engine = ingredient_filter_api
    with Session(engine) as db:
        db.add(
            Preference(
                user_id=1,
                regions=["Bắc"],
                spice_level=0,
                liked_ingredients=[],
                avoided_ingredients=["đậu phộng", "thịt bò"],
                exploration_level=1,
            )
        )
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_personalized"] is True
    assert body["algorithm_version"] == "content_v2"
    assert body["total_candidates_after_filter"] == 0
    assert body["items"] == []
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


# ---------------------------------------------------------------------------
# BIZ-11: Recommendation Popularity Scoring & Aggregation Correctness
# ---------------------------------------------------------------------------


def _seed_order_with_items(
    db: Session,
    *,
    status: OrderStatus,
    items: list[tuple[int, int, int]],
    is_simulated: bool = False,
    user_id: int = 1,
    restaurant_id: int = 1,
) -> Order:
    """Create a valid Order + OrderItem rows satisfying all DB/ORM constraints."""
    total = sum(qty * price for _mid, qty, price in items)
    order = Order(
        user_id=user_id,
        restaurant_id=restaurant_id,
        status=status,
        total=total,
        delivery_address="123 Phố Huế, Hai Bà Trưng, Hà Nội",
        latitude=21.0,
        longitude=105.0,
        session_id=uuid4(),
        idempotency_key=uuid4(),
        payload_hash="a" * 64,
        is_simulated=is_simulated,
        created_at=datetime.now(UTC),
    )
    db.add(order)
    db.flush()
    for mid, qty, price in items:
        db.add(
            OrderItem(
                order_id=order.id,
                menu_item_id=mid,
                quantity=qty,
                snapshot_price=price,
                snapshot_name=f"Món {mid}",
            )
        )
    db.flush()
    return order


def _seed_request_with_impressions(
    db: Session,
    *,
    menu_item_ids: list[int],
    user_id: int = 1,
    is_simulated: bool = False,
) -> RecommendationRequest:
    """Create a RecommendationRequest and up to 5 impressions for FK-backed events."""
    req = RecommendationRequest(
        id=uuid4(),
        user_id=user_id,
        session_id=uuid4(),
        algorithm_version="explore_v1",
        is_simulated=is_simulated,
    )
    db.add(req)
    db.flush()
    for rank, mid in enumerate(menu_item_ids[:5], start=1):
        db.add(
            RecommendationImpression(
                request_id=req.id,
                menu_item_id=mid,
                rank=rank,
                is_simulated=is_simulated,
            )
        )
    db.flush()
    return req


def _seed_interaction(
    db: Session,
    *,
    event_type: EventType,
    menu_item_id: int | None = None,
    request: RecommendationRequest | None = None,
    is_simulated: bool = False,
    user_id: int = 1,
    value: int | None = None,
) -> InteractionEvent:
    """Create a valid InteractionEvent satisfying context/feedback constraints."""
    event = InteractionEvent(
        event_id=uuid4(),
        user_id=user_id,
        session_id=request.session_id if request is not None else uuid4(),
        event_type=event_type,
        request_id=request.id if request is not None else None,
        menu_item_id=menu_item_id,
        value=value,
        occurred_at=datetime.now(UTC),
        is_simulated=is_simulated,
    )
    db.add(event)
    db.flush()
    return event


@pytest.fixture
def popularity_api(restaurant_api):
    """Seed 6 eligible MenuItems (incl. 1 simulated catalog item) + 1 unavailable item."""
    client, engine = restaurant_api
    with Session(engine) as db:
        specs = [
            (601, "Phở bò đặc biệt", True, False),
            (602, "Bún chả Hà Nội", True, False),
            (603, "Bún bò Huế", True, False),
            (604, "Cơm tấm sườn", True, False),
            (605, "Mì Quảng mô phỏng", True, True),  # simulated catalog item, still eligible
            (606, "Cháo sườn", True, False),
            (607, "Bánh cuốn tạm ngưng", False, False),  # unavailable -> filtered out
        ]
        for mid, name, is_available, is_sim_catalog in specs:
            db.add(
                CanonicalDish(
                    id=mid,
                    name=name,
                    region="Bắc",
                    spice_level=1,
                    method="nước",
                    ingredients=["thịt bò", "hành lá"],
                )
            )
            db.flush()
            db.add(
                MenuItem(
                    id=mid,
                    restaurant_id=1,
                    canonical_dish_id=mid,
                    name=name,
                    price=45000,
                    is_available=is_available,
                    is_simulated=is_sim_catalog,
                    ingredients_verified=False,
                )
            )
        db.commit()
    return client, engine


def test_history_personalizes_exploration_in_api(popularity_api):
    client, engine = popularity_api
    with Session(engine) as db:
        db.add(Preference(user_id=1, regions=["Bắc"], spice_level=1, exploration_level=1))
        order = _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(602, 2, 45000), (606, 1, 45000)]
        )
        db.add(OrderStatusHistory(order_id=order.id, actor_id=2, status=OrderStatus.COMPLETED))
        db.commit()

    def results(level):
        with Session(engine) as db:
            db.get(Preference, 1).exploration_level = level
            db.commit()
        res = client.post(
            "/api/v1/recommendations/",
            headers=_auth_headers(1),
            json={"latitude": 21, "longitude": 105, "session_id": str(uuid4())},
        )
        assert res.status_code == 200, res.text
        assert res.json()["algorithm_version"] == "content_v2"
        return res.json()["items"]

    familiar, balanced, explore = map(results, [0, 1, 2])
    assert [i["menu_item_id"] for i in familiar] == [602, 606, 601, 603, 604]
    assert [i["menu_item_id"] for i in balanced] == [601, 602, 603, 604, 605]
    assert [i["menu_item_id"] for i in explore] == [601, 603, 604, 605, 602]
    assert "từng đặt" in familiar[0]["reasons"][0]
    assert "thử món mới" in explore[0]["reasons"][0]
    assert "cùng cách chế biến" in explore[0]["reasons"][1].lower()
    assert familiar[0]["score"] == balanced[1]["score"] == explore[-1]["score"]
    with Session(engine) as db:
        assert not TasteHistory.load(db, 2).ordered


def test_history_cutoff_and_negative_feedback_override_purchases(popularity_api):
    _, engine = popularity_api
    with Session(engine) as db:
        cutoff = datetime.now(UTC) + timedelta(days=1)
        for mid, method in ((601, "Nướng"), (602, "Rán"), (603, "Xào"), (604, "Hấp")):
            db.get(CanonicalDish, mid).method = method
        for mid in [601, 602, 603]:
            order = _seed_order_with_items(
                db, status=OrderStatus.COMPLETED, items=[(mid, 2, 45000)]
            )
            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    actor_id=2,
                    status=OrderStatus.COMPLETED,
                    created_at=cutoff if mid == 603 else cutoff - timedelta(hours=1),
                )
            )
        _seed_order_with_items(db, status=OrderStatus.CANCELLED, items=[(604, 1, 45000)])
        request = _seed_request_with_impressions(db, menu_item_ids=[601, 602, 603, 604, 605])
        for mid in [601, 602, 603, 604, 605]:
            event = _seed_interaction(
                db,
                event_type=EventType.FEEDBACK,
                menu_item_id=mid,
                request=request,
                value=int(mid != 601),
                is_simulated=mid == 605,
            )
            if mid == 603:
                event.occurred_at = cutoff
            if mid == 604:
                event.received_at = cutoff
        db.commit()
        history = TasteHistory.load(db, 1, cutoff)
        assert history.ordered == {601, 602}
        assert history.feedback == {601: 0.0, 602: 1.0}
        assert history.method_vector == {"chiên": 1.0}
        assert TasteHistory.load(db, 2, cutoff).feedback == {}
        assert 603 not in TasteHistory.load(db, 1).feedback
        assert 604 not in TasteHistory.load(db, 1).feedback


def test_method_feedback_and_exploration_do_not_override_strong_preference():
    scorer = RecommendationScorer()
    candidates = [
        dict(
            menu_item_id=i,
            canonical_dish_id=i,
            restaurant_id=i,
            region="Bắc",
            spiciness_level=0,
            method=method,
            distance_km=0.0,
        )
        for i, method in enumerate(["chiên", "rán", "hấp", "Chưa xác minh"], 1)
    ]
    profile = {"spice_level": 0, "method_vector": {"chiên": 1.0}, "ordered_dishes": {1}}
    scored = scorer.score_candidates(candidates, profile, feedback_map={1: 0.0})
    by_id = {c.menu_item_id: c for c in scored}
    assert by_id[2].similarity_score == by_id[1].similarity_score == 1.0
    assert by_id[1].total_score == 0.9 and by_id[2].total_score == 1.0
    assert not by_id[1].familiar and not by_id[1].unseen
    assert not by_id[4].method_matched
    assert by_id[2].similarity_score > by_id[3].similarity_score
    for level in (0, 1, 2):
        result = Diversifier.diversify(scored, top_k=1, exploration_level=level)
        assert result.items == [by_id[2]]


def test_zero_spice_is_distinct_from_unknown_and_nearby_levels():
    candidates = [
        dict(menu_item_id=i, canonical_dish_id=i, restaurant_id=i, spiciness_level=level)
        for i, level in enumerate([None, 3, 2, 1, 0], 1)
    ]
    profile = {"regions": [], "spice_level": 0}
    scored = RecommendationScorer().score_candidates(candidates, profile)
    assert [r.similarity_score for r in scored] == [1.0, 0.866, 0.5, 0.0, 0.0]
    unknown = next(r for r in scored if r.spiciness_level is None)
    assert all("cay" not in reason for reason in Explainer.explain(unknown, profile))


def test_exploration_never_promotes_a_distant_score_over_a_strong_match():
    good, weaker = _candidate("Bắc"), _candidate("Nam")
    weaker.menu_item_id = weaker.canonical_dish_id = 2
    good.total_score, weaker.total_score = 0.94, 0.78
    for level in (0, 2):
        good.ordered, weaker.ordered = level == 2, level == 0
        result = Diversifier.diversify([good, weaker], top_k=1, exploration_level=level)
        assert result.items == [good]


def test_unverified_default_spice_does_not_produce_a_reason(popularity_api):
    client, engine = popularity_api
    with Session(engine) as db:
        dish = db.get(CanonicalDish, 601)
        dish.labels = ["Chưa xác minh khẩu vị"]
        dish.spice_level = 0
        db.get(MenuItem, 601).is_available = True
        db.add(Preference(user_id=1, regions=["Bắc"], spice_level=0))
        db.commit()
    res = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21, "longitude": 105, "session_id": str(uuid4())},
    )
    assert res.status_code == 200, res.text
    # Cùng vùng miền, món có mức cay đã biết lệch một cấp được ưu tiên hơn món thiếu nhãn.
    assert 601 not in [item["menu_item_id"] for item in res.json()["items"]]
    with Session(engine) as db:
        db.get(MenuItem, 606).is_available = False
        db.commit()
    res = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21, "longitude": 105, "session_id": str(uuid4())},
    )
    assert res.status_code == 200, res.text
    item = next(item for item in res.json()["items"] if item["menu_item_id"] == 601)
    assert all("cay" not in reason for reason in item["reasons"])


def test_load_popularity_counts_sums_completed_non_simulated_order_quantities(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as db:
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 2, 45000)])
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 3, 45000)])
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(602, 4, 45000)])
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        assert counts == {601: (5, 0), 602: (4, 0)}


def test_load_popularity_counts_excludes_all_non_completed_order_statuses(popularity_api):
    _client, engine = popularity_api
    non_completed_statuses = [
        OrderStatus.PENDING,
        OrderStatus.CONFIRMED,
        OrderStatus.PREPARING,
        OrderStatus.DELIVERING,
        OrderStatus.CANCELLED,
        OrderStatus.REJECTED,
    ]
    with Session(engine) as db:
        for order_status in non_completed_statuses:
            _seed_order_with_items(db, status=order_status, items=[(602, 10, 45000)])
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 1, 45000)])
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        assert counts == {601: (1, 0)}
        assert 602 not in counts


def test_load_popularity_counts_excludes_simulated_completed_orders(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as db:
        _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(601, 2, 45000)], is_simulated=False
        )
        _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(601, 20, 45000)], is_simulated=True
        )
        _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(602, 15, 45000)], is_simulated=True
        )
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        assert counts == {601: (2, 0)}
        assert 602 not in counts


def test_load_popularity_counts_filters_interaction_events_strictly(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as db:
        req_real = _seed_request_with_impressions(db, menu_item_ids=[601, 602], is_simulated=False)
        req_sim = _seed_request_with_impressions(db, menu_item_ids=[601, 602], is_simulated=True)

        # Valid counted events for 601: 2 real CLICK + 1 real ADD_TO_CART = 3
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=601, request=req_real)
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=601, request=req_real)
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=601)

        # Excluded events for 601: IMPRESSION, FEEDBACK, simulated CLICK/ADD_TO_CART
        _seed_interaction(db, event_type=EventType.IMPRESSION, menu_item_id=601, request=req_real)
        _seed_interaction(
            db, event_type=EventType.FEEDBACK, menu_item_id=601, request=req_real, value=1
        )
        _seed_interaction(
            db,
            event_type=EventType.CLICK,
            menu_item_id=601,
            request=req_sim,
            is_simulated=True,
        )
        _seed_interaction(
            db,
            event_type=EventType.ADD_TO_CART,
            menu_item_id=601,
            is_simulated=True,
        )

        # Excluded-only events for 602
        _seed_interaction(db, event_type=EventType.IMPRESSION, menu_item_id=602, request=req_real)
        _seed_interaction(
            db, event_type=EventType.FEEDBACK, menu_item_id=602, request=req_real, value=0
        )
        _seed_interaction(
            db,
            event_type=EventType.CLICK,
            menu_item_id=602,
            request=req_sim,
            is_simulated=True,
        )
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=602, is_simulated=True)

        # Session-level events with menu_item_id=None (real and simulated)
        _seed_interaction(db, event_type=EventType.SESSION_START, is_simulated=False)
        _seed_interaction(db, event_type=EventType.SESSION_END, is_simulated=True)
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        assert counts == {601: (0, 3)}
        assert 602 not in counts


def test_load_popularity_counts_union_and_zero_fallback_in_flatten(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as db:
        req = _seed_request_with_impressions(db, menu_item_ids=[601, 603, 604])
        # 601: both orders and interactions
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 3, 45000)])
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=601, request=req)
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=601)
        # 602: orders only
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(602, 4, 45000)])
        # 603: interactions only
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=603, request=req)
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=603)
        # 604: excluded-only history
        _seed_order_with_items(db, status=OrderStatus.CANCELLED, items=[(604, 8, 45000)])
        _seed_interaction(
            db, event_type=EventType.CLICK, menu_item_id=604, request=req, is_simulated=True
        )
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        assert counts == {601: (3, 2), 602: (4, 0), 603: (0, 2)}

        context = RecommendationService._load_menu_context(db)
        filtered = CandidateFilter.filter_candidates(
            context, user_lat=21.0, user_lng=105.0, max_radius_km=5.0
        )
        flattened = {
            c["menu_item_id"]: (c["order_count"], c["view_count"])
            for c in RecommendationService._flatten_candidates(filtered, counts)
        }
        assert flattened[601] == (3, 2)
        assert flattened[602] == (4, 0)
        assert flattened[603] == (0, 2)
        assert flattened[604] == (0, 0)
        assert flattened[606] == (0, 0)


def test_load_popularity_counts_has_no_join_fan_out(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as db:
        req = _seed_request_with_impressions(db, menu_item_ids=[601])
        # 3 completed orders with quantities 2 + 3 + 4 = 9
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 2, 45000)])
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 3, 45000)])
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 4, 45000)])
        # 4 real interactions (2 CLICK + 2 ADD_TO_CART)
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=601, request=req)
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=601, request=req)
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=601)
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=601)
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        # No fan-out: must be (9, 4), not (36, 12)
        assert counts == {601: (9, 4)}


def test_baseline_ranking_orders_by_real_completed_quantity_interactions_and_id(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as db:
        req = _seed_request_with_impressions(db, menu_item_ids=[603, 604])
        # 601: 7 real completed (3 + 4)
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 3, 45000)])
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 4, 45000)])
        # 602: 3 real completed + 50 cancelled + 40 simulated completed
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(602, 3, 45000)])
        _seed_order_with_items(db, status=OrderStatus.CANCELLED, items=[(602, 50, 45000)])
        _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(602, 40, 45000)], is_simulated=True
        )
        # 603 & 604: 0 orders, 2 real interactions each -> tiebreak menu_item_id ASC
        for mid in (603, 604):
            _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=mid, request=req)
            _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=mid)
        # 605: 0 real orders/interactions, 99 simulated completed -> stays last
        _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(605, 99, 45000)], is_simulated=True
        )
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        context = RecommendationService._load_menu_context(db)
        filtered = CandidateFilter.filter_candidates(
            context, user_lat=21.0, user_lng=105.0, max_radius_km=5.0
        )
        # Feed candidates in reverse ID order to rule out input-order bias
        flat_reversed = sorted(
            RecommendationService._flatten_candidates(filtered, counts),
            key=lambda c: -c["menu_item_id"],
        )
        res = BaselineRecommender.recommend(flat_reversed, top_k=5)
        assert [c["menu_item_id"] for c in res.items] == [601, 602, 603, 604, 605]


def test_baseline_ranking_interaction_tiebreak_when_order_counts_equal(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as db:
        req = _seed_request_with_impressions(db, menu_item_ids=[601, 602, 603])
        for mid in (601, 602, 603):
            _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(mid, 2, 45000)])
        # 601: 1 click; 602 & 603: 3 interactions each
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=601, request=req)
        for mid in (602, 603):
            _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=mid, request=req)
            _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=mid, request=req)
            _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=mid)
        db.commit()

        counts = RecommendationService._load_popularity_counts(db)
        candidates = [
            {"menu_item_id": mid, "order_count": counts[mid][0], "view_count": counts[mid][1]}
            for mid in (603, 602, 601)
        ]
        res = BaselineRecommender.recommend(candidates, top_k=3)
        assert [c["menu_item_id"] for c in res.items] == [602, 603, 601]


def test_http_cold_start_ranking_excludes_fake_popularity_and_respects_hard_filter(popularity_api):
    client, engine = popularity_api
    with Session(engine) as db:
        req_real = _seed_request_with_impressions(db, menu_item_ids=[603, 604], is_simulated=False)
        req_sim = _seed_request_with_impressions(db, menu_item_ids=[604, 605], is_simulated=True)

        # 607 is unavailable -> must NOT appear despite 50 real completed orders
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(607, 50, 45000)])
        # 601: 6 real completed (2 + 4) -> Rank 1
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 2, 45000)])
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(601, 4, 45000)])
        # 602: 2 real completed + 20 cancelled + 20 simulated -> Rank 2
        _seed_order_with_items(db, status=OrderStatus.COMPLETED, items=[(602, 2, 45000)])
        _seed_order_with_items(db, status=OrderStatus.CANCELLED, items=[(602, 20, 45000)])
        _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(602, 20, 45000)], is_simulated=True
        )
        # 603: 0 real orders + 3 real interactions -> Rank 3
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=603, request=req_real)
        _seed_interaction(db, event_type=EventType.CLICK, menu_item_id=603, request=req_real)
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=603)
        # 604: 0 real orders + 1 real interaction + 5 simulated clicks -> Rank 4
        _seed_interaction(db, event_type=EventType.ADD_TO_CART, menu_item_id=604)
        for _ in range(5):
            _seed_interaction(
                db,
                event_type=EventType.CLICK,
                menu_item_id=604,
                request=req_sim,
                is_simulated=True,
            )
        # 605 (simulated catalog item): 0 real orders/interactions, 30 simulated orders -> Rank 5
        _seed_order_with_items(
            db, status=OrderStatus.COMPLETED, items=[(605, 30, 45000)], is_simulated=True
        )
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == "explore_v1"
    assert body["is_personalized"] is False
    assert body["total_candidates_after_filter"] == 6
    assert len(body["items"]) == 5
    assert [item["menu_item_id"] for item in body["items"]] == [601, 602, 603, 604, 605]
    assert 607 not in [item["menu_item_id"] for item in body["items"]]
    assert body["note"] == "Chưa có hồ sơ khẩu vị cá nhân, đang gợi ý các món phù hợp gần bạn."
    assert "phổ biến" not in body["note"].lower()

    by_id = {item["menu_item_id"]: item for item in body["items"]}
    for item in body["items"]:
        assert item["score"] == item["distance_score"]
        for reason in item["reasons"]:
            assert "nhiều khách hàng" not in reason.lower()
            assert "gần đây" not in reason.lower()
            assert "phổ biến" not in reason.lower()

    assert by_id[601]["reasons"][0] == "Món ăn đã có lượt mua hoàn tất."
    assert by_id[602]["reasons"][0] == "Món ăn đã có lượt mua hoàn tất."
    assert by_id[603]["reasons"][0] == "Món ăn đã có lượt tương tác."
    assert by_id[604]["reasons"][0] == "Món ăn đã có lượt tương tác."
    assert by_id[605]["reasons"][0] == "Món ăn phù hợp với phạm vi tìm kiếm của bạn."

    _assert_persisted_tracking(
        engine, body, user_id=1, session_id=session_id, simulated_items=frozenset({605})
    )


def test_http_personalized_skips_popularity_query(popularity_api, monkeypatch):
    client, engine = popularity_api
    with Session(engine) as db:
        db.add(
            Preference(
                user_id=1,
                regions=["Bắc"],
                spice_level=1,
                liked_ingredients=["thịt bò"],
                avoided_ingredients=[],
                exploration_level=1,
            )
        )
        db.commit()

    calls = 0

    def _spy_load_popularity(_db: Session) -> dict[int, tuple[int, int]]:
        nonlocal calls
        calls += 1
        return {}

    monkeypatch.setattr(RecommendationService, "_load_popularity_counts", _spy_load_popularity)

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == "content_v2"
    assert body["is_personalized"] is True
    assert len(body["items"]) == 5
    assert calls == 0
    _assert_persisted_tracking(
        engine, body, user_id=1, session_id=session_id, simulated_items=frozenset({605})
    )


def test_http_cold_start_empty_pool_skips_popularity_query(popularity_api, monkeypatch):
    client, engine = popularity_api
    calls = 0

    def _spy_load_popularity(_db: Session) -> dict[int, tuple[int, int]]:
        nonlocal calls
        calls += 1
        return {}

    monkeypatch.setattr(RecommendationService, "_load_popularity_counts", _spy_load_popularity)

    session_id = str(uuid4())
    # Coordinates far from Hanoi restaurant (21.0, 105.0) -> empty filtered candidate pool
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={
            "latitude": 10.77,
            "longitude": 106.70,
            "radius_km": 1.0,
            "session_id": session_id,
            "top_k": 5,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == "explore_v1"
    assert body["is_personalized"] is False
    assert body["total_candidates_after_filter"] == 0
    assert body["items"] == []
    assert calls == 0
    _assert_persisted_tracking(engine, body, user_id=1, session_id=session_id)


@pytest.mark.parametrize(
    ("order_count", "view_count", "dist_km", "expected_first", "expected_distance"),
    [
        (
            3,
            0,
            0.2,
            "Món ăn đã có lượt mua hoàn tất.",
            "Rất gần bạn – chỉ cách khoảng 200 mét.",
        ),
        (
            0,
            2,
            1.4,
            "Món ăn đã có lượt tương tác.",
            "Cách bạn khoảng 1.4 km – trong vùng giao hàng.",
        ),
        (
            0,
            0,
            0.45,
            "Món ăn phù hợp với phạm vi tìm kiếm của bạn.",
            "Rất gần bạn – chỉ cách khoảng 450 mét.",
        ),
    ],
)
def test_cold_start_reasons_reflect_actual_history_and_preserve_distance(
    order_count, view_count, dist_km, expected_first, expected_distance
):
    reasons = RecommendationService._cold_start_reasons(
        {"order_count": order_count, "view_count": view_count}, dist_km
    )
    assert reasons == [expected_first, expected_distance]
    for reason in reasons:
        assert "nhiều khách hàng" not in reason.lower()
        assert "gần đây" not in reason.lower()
        assert "phổ biến" not in reason.lower()


def test_http_cold_start_zero_history_returns_neutral_reasons_and_note(popularity_api):
    client, engine = popularity_api
    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == "explore_v1"
    assert body["is_personalized"] is False
    assert [item["menu_item_id"] for item in body["items"]] == [601, 602, 603, 604, 605]
    assert body["note"] == "Chưa có hồ sơ khẩu vị cá nhân, đang gợi ý các món phù hợp gần bạn."
    assert "phổ biến" not in body["note"].lower()
    for item in body["items"]:
        assert item["reasons"][0] == "Món ăn phù hợp với phạm vi tìm kiếm của bạn."
        for reason in item["reasons"]:
            assert "nhiều khách hàng" not in reason.lower()
            assert "gần đây" not in reason.lower()
            assert "phổ biến" not in reason.lower()
    _assert_persisted_tracking(
        engine, body, user_id=1, session_id=session_id, simulated_items=frozenset({605})
    )


# ---------------------------------------------------------------------------
# BIZ-13 (Part 1): Recommendation Simulated Data Propagation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("user_simulated", "personalized"),
    [
        (False, True),
        (True, True),
        (False, False),
        (True, False),
    ],
)
def test_http_recommendation_inherits_user_simulated_provenance(
    popularity_api, user_simulated, personalized
):
    client, engine = popularity_api
    with Session(engine) as db:
        # Đảm bảo toàn bộ danh mục trong ca này là dữ liệu thật để cô lập cờ từ User.
        for model in (Restaurant, MenuItem, CanonicalDish):
            for row in db.scalars(select(model)):
                row.is_simulated = False
        db.get(User, 1).is_simulated = user_simulated
        if personalized:
            db.add(
                Preference(
                    user_id=1,
                    regions=["Bắc"],
                    spice_level=1,
                    liked_ingredients=["thịt bò"],
                    avoided_ingredients=[],
                    exploration_level=1,
                )
            )
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["algorithm_version"] == ("content_v2" if personalized else "explore_v1")
    assert body["is_personalized"] is personalized
    assert len(body["items"]) == 5
    assert "is_simulated" not in body
    assert all("is_simulated" not in item for item in body["items"])

    _assert_persisted_tracking(
        engine, body, user_id=1, session_id=session_id, expected_simulated=user_simulated
    )
    with Session(engine) as db:
        reqs = db.scalars(select(RecommendationRequest)).all()
        assert len(reqs) == 1
        assert reqs[0].is_simulated is user_simulated
        imps = db.scalars(
            select(RecommendationImpression).order_by(RecommendationImpression.rank)
        ).all()
        assert len(imps) == 5
        assert all(imp.is_simulated is user_simulated for imp in imps)
        assert all(imp.displayed_at is None for imp in imps)


@pytest.mark.parametrize("user_simulated", [False, True])
def test_http_empty_recommendation_persists_user_simulated_flag(popularity_api, user_simulated):
    client, engine = popularity_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = user_simulated
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={
            "latitude": 10.77,
            "longitude": 106.70,
            "radius_km": 1.0,
            "session_id": session_id,
            "top_k": 5,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["items"] == []
    assert body["total_candidates_after_filter"] == 0

    with Session(engine) as db:
        reqs = db.scalars(select(RecommendationRequest)).all()
        assert len(reqs) == 1
        assert reqs[0].is_simulated is user_simulated
        assert db.scalars(select(RecommendationImpression)).all() == []


@pytest.mark.parametrize("user_simulated", [False, True])
def test_http_recommendation_provenance_with_mixed_catalog(popularity_api, user_simulated):
    """popularity_api includes real items (601-604) and simulated catalog item (605).

    Unified provenance: Request is simulated if user OR any returned item is simulated;
    each Impression is simulated if user OR that item's catalog is simulated.
    """
    client, engine = popularity_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = user_simulated
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    # Ranking and mixed-catalog eligibility remain unchanged regardless of User.is_simulated
    assert [item["menu_item_id"] for item in body["items"]] == [601, 602, 603, 604, 605]

    with Session(engine) as db:
        req = db.get(RecommendationRequest, UUID(body["request_id"]))
        assert req is not None and req.is_simulated is True
        imps = db.scalars(
            select(RecommendationImpression).where(RecommendationImpression.request_id == req.id)
        ).all()
        assert len(imps) == 5
        flags_by_item = {imp.menu_item_id: imp.is_simulated for imp in imps}
        assert flags_by_item == {
            601: user_simulated,
            602: user_simulated,
            603: user_simulated,
            604: user_simulated,
            605: True,
        }


@pytest.mark.parametrize(
    ("user_simulated", "client_payload_flag"),
    [(True, False), (False, True)],
)
def test_http_recommendation_ignores_client_is_simulated_override(
    popularity_api, user_simulated, client_payload_flag
):
    client, engine = popularity_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = user_simulated
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={
            "latitude": 21.0,
            "longitude": 105.0,
            "session_id": session_id,
            "top_k": 3,
            "is_simulated": client_payload_flag,
        },
    )
    assert response.status_code == 200, response.text
    req_id = UUID(response.json()["request_id"])

    with Session(engine) as db:
        req = db.get(RecommendationRequest, req_id)
        assert req is not None and req.is_simulated is user_simulated
        imps = db.scalars(
            select(RecommendationImpression).where(RecommendationImpression.request_id == req_id)
        ).all()
        assert len(imps) == 3
        assert all(imp.is_simulated is user_simulated for imp in imps)


def test_http_recommendation_does_not_backfill_historical_records(popularity_api):
    client, engine = popularity_api
    with Session(engine) as db:
        old_req = _seed_request_with_impressions(
            db, menu_item_ids=[601, 602], user_id=1, is_simulated=False
        )
        old_req_id = old_req.id
        db.get(User, 1).is_simulated = True
        db.commit()

    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": session_id, "top_k": 2},
    )
    assert response.status_code == 200, response.text
    new_req_id = UUID(response.json()["request_id"])

    with Session(engine) as db:
        old_req = db.get(RecommendationRequest, old_req_id)
        new_req = db.get(RecommendationRequest, new_req_id)
        assert old_req is not None and old_req.is_simulated is False
        assert new_req is not None and new_req.is_simulated is True

        old_imps = db.scalars(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == old_req_id
            )
        ).all()
        new_imps = db.scalars(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == new_req_id
            )
        ).all()
        assert len(old_imps) == 2 and all(imp.is_simulated is False for imp in old_imps)
        assert len(new_imps) == 2 and all(imp.is_simulated is True for imp in new_imps)


def test_service_recommend_refreshes_stale_user_is_simulated_from_db(popularity_api):
    _client, engine = popularity_api
    with Session(engine) as stale_db:
        cached_user = stale_db.get(User, 1)
        assert cached_user is not None and cached_user.is_simulated is False

        with Session(engine) as writer_db:
            writer_db.get(User, 1).is_simulated = True
            writer_db.commit()

        payload = RecommendationRequestSchema(
            latitude=21.0,
            longitude=105.0,
            session_id=str(uuid4()),
            top_k=2,
        )
        result = RecommendationService().recommend(db=stale_db, user_id=1, payload=payload)

    with Session(engine) as verify_db:
        req = verify_db.get(RecommendationRequest, UUID(result.request_id))
        assert req is not None and req.is_simulated is True
        imps = verify_db.scalars(
            select(RecommendationImpression).where(RecommendationImpression.request_id == req.id)
        ).all()
        assert len(imps) == 2 and all(imp.is_simulated is True for imp in imps)


def test_fact_rec_impression_bi_view_reflects_real_vs_simulated_recommendations(popularity_api):
    client, engine = popularity_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = False
        db.add(
            User(
                id=10,
                email="sim_rec_user@example.vn",
                full_name="Khách mô phỏng",
                role=UserRole.CUSTOMER,
                hashed_password="fixture",
                is_simulated=True,
            )
        )
        db.commit()

    real_resp = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(1),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": str(uuid4()), "top_k": 2},
    )
    sim_resp = client.post(
        "/api/v1/recommendations/",
        headers=_auth_headers(10),
        json={"latitude": 21.0, "longitude": 105.0, "session_id": str(uuid4()), "top_k": 2},
    )
    assert real_resp.status_code == 200 and sim_resp.status_code == 200

    with Session(engine) as db:
        real_only = db.execute(
            text("SELECT user_id, is_simulated FROM fact_rec_impression WHERE is_simulated = FALSE")
        ).all()
        all_rows = db.execute(
            text("SELECT user_id, is_simulated FROM fact_rec_impression ORDER BY user_id")
        ).all()
        assert len(real_only) == 2
        assert all(row[0] == 1 and bool(row[1]) is False for row in real_only)
        assert len(all_rows) == 4
        assert sum(1 for row in all_rows if row[0] == 10 and bool(row[1]) is True) == 2
