"""Công thức tại nhà dùng nguồn riêng, không ghi vào gợi ý đặt món."""

import hashlib
import json
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.recipes.ingredients import pantry, parse_ingredients
from app.recipes.models import Recipe, RecipeSearchDaily
from app.recipes.service import _today, match, statistics
from app.tracking.models import RecommendationRequest
from scripts.load_recipes import import_recipes, read_recipes

URL = "/api/v1/recipes/suggestions"
STATS = "/api/v1/admin/recipes/stats"


def dish(food_id, name, ingredients, minutes=20):
    return Recipe(
        food_id=food_id,
        name=name,
        servings=2,
        minutes=minutes,
        terms=ingredients,
        ingredients=ingredients,
        steps=["Bước một.", "Bước hai."],
    )


def test_import_checks_hash_preserves_quantities_and_skips_existing(restaurant_api, tmp_path):
    _, engine = restaurant_api
    csv = tmp_path / "foods.csv"
    csv.write_text(
        "food_id,dish_name,ingredients,cooking_method,cooking_time,serving_size\n"
        '0,Món thử,"2 quả Trứng gà, Cà chua 1 Trái, Dầu ăn 10 muỗngl",'
        '"Thái nhỏ., Nấu chín.",15,2 người\n',
        encoding="utf-8-sig",
    )
    manifest = tmp_path / "mapping.json"
    manifest.write_text(json.dumps({"sha256": hashlib.sha256(csv.read_bytes()).hexdigest()}))
    rows = read_recipes(csv, manifest)
    assert rows[0].terms == ["trứng gà", "cà chua", "dầu ăn"]
    assert rows[0].ingredients[-1] == "Dầu ăn 10 ml"
    assert rows[0].steps == ["Thái nhỏ.", "Nấu chín."]
    with Session(engine) as db:
        assert import_recipes(db, rows, dry_run=True)["created"] == 0
        assert db.scalar(select(Recipe)) is None
        assert import_recipes(db, rows, dry_run=False)["created"] == 1
        assert import_recipes(db, read_recipes(csv, manifest), dry_run=False)["created"] == 0
        assert db.get(Recipe, 0).servings == 2
    csv.write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        read_recipes(csv, manifest)


def test_aliases_and_single_matching():
    assert pantry(["thit bo", "Thịt bò", "bò", "bơ"]) == {"thịt bò", "bơ"}
    assert pantry([" Trứng ", "trung", "ĐẬU HŨ", "đậu phụ"]) == {"trứng", "đậu phụ"}
    assert match(
        pantry(["bo", "trung"]), ["bơ", "thịt bò", "trứng gà", "trứng vịt", "trứng cá"]
    ) == (["thịt bò", "trứng gà"], ["bơ", "trứng vịt", "trứng cá"])
    assert match(pantry(["cà", "cá", "tôm"]), ["cà chua", "muối tôm", "cà rốt"]) == (
        [],
        ["cà chua", "muối tôm", "cà rốt"],
    )
    assert match(pantry(["trứng", "trứng gà"]), ["trứng gà", "trứng vịt"])[1] == []
    lines, keys = parse_ingredients("Tỏi băm 5g, Gừng 0,5g, đập dập, Tỏi 10g")
    assert len(lines) == 3 and keys == ["tỏi", "gừng"]


@pytest.mark.parametrize(
    "body",
    [
        {"ingredients": []},
        {"ingredients": [" "]},
        {"ingredients": ["123"]},
        {"ingredients": ["a" * 81]},
        {"ingredients": ["trứng"] * 31},
        {"ingredients": ["cà chua"], "max_minutes": 0},
        {"ingredients": ["cà chua"], "user_id": 1},
    ],
)
def test_invalid_params_do_not_count(restaurant_api, body):
    client, engine = restaurant_api
    assert client.post(URL, json=body).status_code == 422
    with Session(engine) as db:
        assert statistics(db).searches == 0


def test_suggestions_and_separate_admin_metrics(restaurant_api):
    client, engine = restaurant_api
    with Session(engine) as db:
        db.add_all(
            [
                dish(0, "Trứng chiên", ["trứng gà", "cà chua"], 30),
                dish(1, " TRỨNG CHIÊN ", ["trứng gà", "hành lá", "tiêu"], 30),
                dish(2, "Trứng luộc", ["trứng gà"], 15),
                dish(3, "Canh", ["cà chua", "trứng gà", "hành lá"], 25),
                dish(4, "Phở", ["thịt bò"]),
            ]
        )
        db.add(
            RecipeSearchDaily(
                day=_today() - timedelta(days=30), searches=6, with_results=3, full_matches=1
            )
        )
        db.commit()
    query = {"ingredients": ["trứng", "ca chua", "trứng"]}
    body = client.post(URL, json=query).json()
    assert body["catalog_size"] == 5
    assert [item["food_id"] for item in body["suggestions"]] == [0, 2, 3]
    first, _, last = body["suggestions"]
    assert (
        first["coverage"] == 1
        and first["servings"] == 2
        and first["steps"] == ["Bước một.", "Bước hai."]
    )
    assert last["matched"] == ["cà chua", "trứng gà"] and last["missing"] == ["hành lá"]
    assert last["coverage"] == 0.6667
    quick = client.post(URL, json={**query, "max_minutes": 20}).json()
    assert [x["food_id"] for x in quick["suggestions"]] == [2]
    assert client.post(URL, json={"ingredients": ["táo"]}).json()["suggestions"] == []
    assert client.get(STATS).status_code == 401
    for uid in [1, 2, 3]:
        response = client.get(
            STATS, headers={"Authorization": "Bearer " + create_token(uid, "access")}
        )
        assert response.status_code == (200 if uid == 3 else 403)
    assert response.json() == {
        "catalog_size": 5,
        "searches": 3,
        "with_results": 2,
        "full_matches": 2,
    }
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(RecommendationRequest)) == 0
        assert db.scalar(select(func.count()).select_from(RecipeSearchDaily)) == 2


def test_empty_catalog_and_result_limit(restaurant_api):
    client, engine = restaurant_api
    body = {"ingredients": ["cơm"]}
    assert client.post(URL, json=body).json() == {"catalog_size": 0, "suggestions": []}
    with Session(engine) as db:
        db.add_all(dish(mid, f"Món {mid}", ["cơm"]) for mid in reversed(range(15)))
        db.commit()
    assert [r["food_id"] for r in client.post(URL, json=body).json()["suggestions"]] == list(
        range(9)
    )
