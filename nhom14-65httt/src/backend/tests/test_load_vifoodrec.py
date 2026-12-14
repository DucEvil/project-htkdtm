"""Exercise the real import path without requiring the external dataset in Git."""

import hashlib
import json
import unicodedata
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.ai.feature_encoder import FeatureEncoder
from app.config import settings
from app.menu.models import CanonicalDish
from scripts import load_vifoodrec as loader

HEADER = "food_id,dish_name,ingredients,cooking_method\n"
ROW = "0,Bánh thử,bột gạo và hành,Hấp trong nồi\n"
OTHER = "2,Canh thử,nấm,Nấu trong nồi\n"
SELECTION = {
    "food_id": 0,
    "canonical_dish_id": "CANON_001",
    "method": "hấp",
    "ingredients": ["bột gạo", "hành"],
    "region": "north",
    "spice_level": 1,
}
SECOND = {
    "food_id": 2,
    "canonical_dish_id": None,
    "method": "nấu",
    "ingredients": ["nấm"],
    "region": None,
    "spice_level": 0,
}


def fixture_files(tmp_path, csv_text=HEADER + ROW, mappings=(SELECTION,)):
    source = tmp_path / "foods.csv"
    source.write_bytes(csv_text.encode("utf-8-sig"))
    manifest = {
        "source_dataset": "ViFoodRec",
        "version_commit": "1" * 40,
        "source_file": "Data/Clean Dataset/foods.csv",
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "total_mapped_dishes": len(mappings),
        "mappings": mappings,
    }
    seed = {
        "canonical_dishes": [
            {
                "id": "CANON_001",
                "name": "Bánh thử",
                "region": "north",
                "spiciness_level": 1,
                "meal_times": ["breakfast"],
            },
        ]
    }
    for name, data in [("vifoodrec/mapping.json", manifest), ("seed/canonical_dishes.json", seed)]:
        path = tmp_path / name
        path.parent.mkdir()
        path.write_text(json.dumps(data), encoding="utf-8")
    return source


def test_checked_in_manifest_has_unique_source_ids_and_real_seed_references():
    data = Path(__file__).resolve().parents[2] / "database"
    manifest = loader.Manifest.model_validate_json((data / "vifoodrec/mapping.json").read_bytes())
    seeds = json.loads((data / "seed/canonical_dishes.json").read_bytes())["canonical_dishes"]
    selected = manifest.mappings
    assert (
        len({r.food_id for r in selected}) == len(selected) == manifest.total_mapped_dishes == 100
    )
    links = [r.canonical_dish_id for r in selected if r.canonical_dish_id]
    assert len(set(links)) == len(links) == 11
    assert set(links) <= {seed["id"] for seed in seeds}


def test_cli_dry_run_real_import_and_replay(restaurant_api, tmp_path, monkeypatch, capsys):
    _, engine = restaurant_api
    factory = sessionmaker(engine)
    monkeypatch.setattr(loader, "SessionLocal", factory)
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    source = fixture_files(
        tmp_path, HEADER + ROW + OTHER + ROW.replace("0,", "3,"), (SELECTION, SECOND)
    )
    before = (tmp_path / "vifoodrec/mapping.json").read_bytes()
    assert loader.main([str(source), "--dry-run"]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert (preview["input_rows"], preview["duplicate_name_groups"]) == (3, 1)
    assert (preview["new"], preview["created"], preview["not_selected"]) == (2, 0, 1)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(CanonicalDish)) == 0
    assert loader.main([str(source)]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["created"] == 2
    assert loader.main([str(source)]) == 0
    again = json.loads(capsys.readouterr().out)
    assert again["canonical_ids"] == first["canonical_ids"]
    assert (again["unchanged"], again["created"]) == (2, 0)
    assert (tmp_path / "vifoodrec/mapping.json").read_bytes() == before
    with factory() as db:
        dish = db.get(CanonicalDish, first["canonical_ids"]["vifoodrec:0"])
        assert dish.source_id == "vifoodrec:0" and not dish.is_simulated
        assert dish.ingredients == ["bột gạo", "hành"]
        assert "Bữa sáng" in dish.labels and dish.method == "hấp"
        vector = FeatureEncoder.encode_dish(dish, ["hành", "nấm"])
        assert vector.tolist() == pytest.approx([1, 0, 0, 1 / 3, 1, 0])
        other = db.get(CanonicalDish, first["canonical_ids"]["vifoodrec:2"])
        assert other.region == "Chưa xác minh"
        assert not FeatureEncoder.encode_dish(other, [])[:3].any()
        for table in ["menu_items", "ingredients", "orders", "reviews", "interaction_events"]:
            assert db.scalar(text(f"SELECT COUNT(*) FROM {table}")) == 0


@pytest.mark.parametrize(
    ("data", "selection", "reason"),
    [
        ("food_id,dish_name\n0,Thử\n", [SELECTION], "thiếu cột"),
        (HEADER + ROW + ROW, [SELECTION], "Trùng food_id"),
        (HEADER + ROW, [SELECTION, SELECTION], "Trùng food_id"),
        (HEADER + ROW, [SECOND], "thiếu food_id"),
        (HEADER + ROW.replace("0,", "VFR_TEST,"), [SELECTION], "food_id không hợp lệ"),
        (HEADER + ROW.replace("Hấp trong nồi", ""), [SELECTION], "thiếu dữ liệu"),
        (HEADER + ROW.replace("hành", "thành"), [SELECTION], "nguyên liệu"),
        (HEADER + ROW.replace("Bánh thử", "Bánh mới"), [SELECTION], "không khớp danh mục"),
        (HEADER + ROW, [{**SELECTION, "spice_level": True}], "spice_level"),
        (HEADER + ROW, [{**SELECTION, "spice_level": 4}], "spice_level"),
        (
            HEADER + ROW + OTHER.replace("Canh thử", unicodedata.normalize("NFD", " BÁNH  thử ")),
            [SELECTION, SECOND],
            "cùng tên món",
        ),
    ],
)
def test_invalid_data_never_yields_partial_catalog(tmp_path, data, selection, reason):
    source = fixture_files(tmp_path, data, selection)
    with pytest.raises(ValueError, match=reason):
        loader.prepare(source, tmp_path)


def test_unexpected_dataset_version(tmp_path):
    source = fixture_files(tmp_path)
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256"):
        loader.prepare(source, tmp_path)


@pytest.mark.parametrize("same_source", [True, False])
def test_never_overwrite_admin_edits_or_bind_by_name(restaurant_api, tmp_path, same_source):
    _, engine = restaurant_api
    source = fixture_files(tmp_path, HEADER + ROW + OTHER, [SELECTION, SECOND])
    records, _ = loader.prepare(source, tmp_path)
    with Session(engine) as db, db.begin():
        db.add(
            CanonicalDish(
                name=" CANH  thử ",
                method="Xào",
                region="Nam",
                source_id="vifoodrec:2" if same_source else "local:2",
            )
        )
    with pytest.raises(ValueError, match="đã thay đổi" if same_source else "mã nguồn khác"):
        with Session(engine) as db, db.begin():
            loader.import_records(db, records, dry_run=False)
    with Session(engine) as db:
        assert db.scalars(select(CanonicalDish)).one().method == "Xào"


def test_cli_rolls_back_entire_batch_on_write_failure(
    restaurant_api, tmp_path, monkeypatch, capsys
):
    _, engine = restaurant_api
    monkeypatch.setattr(loader, "SessionLocal", sessionmaker(engine))
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    source = fixture_files(tmp_path, HEADER + ROW + OTHER, [SELECTION, SECOND])
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TRIGGER fail_second BEFORE INSERT ON canonical_dishes "
                "WHEN NEW.source_id = 'vifoodrec:2' BEGIN SELECT RAISE(ABORT, 'failure'); END"
            )
        )
    assert loader.main([str(source)]) == 1
    assert "Không ghi được" in capsys.readouterr().err
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM canonical_dishes")) == 0
