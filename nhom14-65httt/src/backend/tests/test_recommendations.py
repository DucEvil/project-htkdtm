"""Gợi ý phải hiểu khẩu vị từ UI và giữ nguồn mô phỏng qua API thật."""

from types import SimpleNamespace
from uuid import UUID, uuid4

import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.feature_encoder import FeatureEncoder
from app.auth.utils import create_token
from app.menu.models import CanonicalDish, MenuItem
from app.preferences.models import Preference
from app.restaurants.models import Restaurant
from app.tracking.models import RecommendationImpression, RecommendationRequest
from app.users.models import User

PATH = "/api/v1/recommendations/"


@pytest.mark.parametrize(
    "label,code",
    [
        ("Bắc", "north"),
        ("Miền Bắc", "north"),
        ("  MIỀN   BẮC ", "north"),
        ("bac", "north"),
        ("Trung", "central"),
        ("miền trung", "central"),
        ("Nam", "south"),
        ("miền nam", "south"),
    ],
)
def test_region_aliases_encode_identically_without_changing_input(label, code):
    preference = dict(regions=[label], spice_level=0, liked_ingredients=[])
    canonical = dict(region=code, spice_level=0, ingredients=[])
    user_vector = FeatureEncoder.encode_user_preference(preference, [])
    dish_vector = FeatureEncoder.encode_dish(canonical, [])
    np.testing.assert_array_equal(user_vector, dish_vector)
    assert FeatureEncoder.cosine_similarity(user_vector, dish_vector) == pytest.approx(1)
    assert preference["regions"] == [label]


def test_duplicate_aliases_do_not_overweight_one_region():
    preference = dict(regions=["Bắc", "north", "Nam"], spice_level=0)
    vector = FeatureEncoder.encode_user_preference(preference, [])
    np.testing.assert_array_equal(vector[:3], [0.5, 0, 0.5])


def test_unknown_region_is_not_inferred_as_north():
    for value in [None, "Chưa xác minh", "Tây Bắc"]:
        vector = FeatureEncoder.encode_dish(dict(region=value, ingredients=[]), [])
        np.testing.assert_array_equal(vector[:3], [0, 0, 0])


def test_orm_spice_level_matches_seed_spiciness_level():
    model = SimpleNamespace(region="Bắc", spice_level=3, ingredients=["bò"])
    seed = dict(region="north", spiciness_level=3, ingredients=["bò"])
    np.testing.assert_array_equal(
        FeatureEncoder.encode_dish(model, ["bò"]), FeatureEncoder.encode_dish(seed, ["bò"])
    )


@pytest.fixture
def recommendation_api(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        for model in (User, Restaurant, MenuItem, CanonicalDish):
            for row in db.scalars(select(model)):
                row.is_simulated = False
        db.get(MenuItem, 2).is_available = True
        db.get(CanonicalDish, 2).region = "Nam"
        db.get(CanonicalDish, 2).ingredients = ["bò", "hành"]
        db.add(
            Preference(
                user_id=1,
                regions=["Bắc"],
                spice_level=0,
                liked_ingredients=[],
                avoided_ingredients=[],
                exploration_level=1,
            )
        )
        db.commit()
    return client, engine


def recommend(client):
    response = client.post(
        PATH,
        headers={"Authorization": "Bearer " + create_token(1, "access")},
        json={"latitude": 21, "longitude": 105, "session_id": str(uuid4())},
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("region", ["Bắc", "north", "Miền Bắc"])
def test_ui_region_changes_ranking_and_explanation(recommendation_api, region):
    client, engine = recommendation_api
    with Session(engine) as db:
        db.get(Preference, 1).regions = [region]
        db.commit()
    result = recommend(client)
    items = result["items"]
    assert result["is_personalized"] and {item["menu_item_id"] for item in items} == {1, 2}
    assert items[0]["menu_item_id"] == 1
    assert items[0]["similarity_score"] > items[1]["similarity_score"]
    assert any("miền Bắc" in reason for reason in items[0]["reasons"])
    with Session(engine) as db:
        assert db.get(Preference, 1).regions == [region]


@pytest.mark.parametrize("source", [None, "user", "restaurant", "menu", "canonical"])
def test_simulated_sources_mark_request_and_affected_impressions(recommendation_api, source):
    client, engine = recommendation_api
    targets = {"user": User, "restaurant": Restaurant, "menu": MenuItem, "canonical": CanonicalDish}
    if source:
        with Session(engine) as db:
            db.get(targets[source], 1).is_simulated = True
            db.commit()
    result = recommend(client)
    with Session(engine) as db:
        request = db.get(RecommendationRequest, UUID(result["request_id"]))
        assert request.is_simulated is (source is not None)
        rows = db.scalars(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == request.id
            )
        ).all()
        assert len(rows) == 2
        for row in rows:
            expected = source in ("user", "restaurant") or (
                row.menu_item_id == 1 and source in ("menu", "canonical")
            )
            assert row.is_simulated is expected
            assert row.displayed_at is None


def test_empty_simulated_user_request_still_keeps_source(recommendation_api):
    client, engine = recommendation_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = True
        db.get(MenuItem, 1).is_available = False
        db.get(MenuItem, 2).is_available = False
        db.commit()
    result = recommend(client)
    assert result["items"] == []
    with Session(engine) as db:
        assert db.get(RecommendationRequest, UUID(result["request_id"])).is_simulated
