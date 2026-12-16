"""
benchmark_recommendation.py – Đánh giá offline Precision@5 và độ trễ p95
cho mô hình cá nhân hóa so với BaselineRecommender trên dữ liệu seed.

Chạy từ thư mục src/backend:
    python -m scripts.benchmark_recommendation
    python -m scripts.benchmark_recommendation --development
    python -m scripts.benchmark_recommendation --api
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.baseline import BaselineRecommender  # noqa: E402
from app.ai.candidate_filter import CandidateFilter  # noqa: E402
from app.ai.config import ALGORITHM_VERSION_CONTENT  # noqa: E402
from app.ai.diversifier import Diversifier  # noqa: E402
from app.ai.ingredient_names import contains_excluded, exclusion_terms, ingredient_key  # noqa: E402
from app.ai.scorer import RecommendationScorer  # noqa: E402

SEED_DIR = BACKEND_DIR.parent / "database" / "seed"

# Tọa độ gốc: ĐH Thủy Lợi (175 Tây Sơn, Đống Đa, Hà Nội)
BASE_LAT = 21.0084
BASE_LNG = 105.8242


def _load_json(filename: str) -> dict:
    with (SEED_DIR / filename).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def build_candidate_pool() -> list[dict]:
    """Dựng danh sách menu_items_with_context từ JSON seed (20 quán, 200 món)."""
    ing_data = _load_json("ingredients.json")
    dishes_data = _load_json("canonical_dishes.json")
    rest_data = _load_json("sample_restaurants.json")
    menu_data = _load_json("sample_menu_items.json")

    ing_code_to_name = {
        item["id"]: item["name"].strip().lower() for item in ing_data.get("common_ingredients", [])
    }
    dish_by_id = {d["id"]: d for d in dishes_data.get("canonical_dishes", [])}
    rest_by_id = {r["id"]: r for r in rest_data.get("restaurants", [])}

    rest_int_id = {rid: idx + 1 for idx, rid in enumerate(rest_by_id)}
    dish_int_id = {did: idx + 1 for idx, did in enumerate(dish_by_id)}

    pool: list[dict] = []
    for idx, mi in enumerate(menu_data.get("menu_items", []), start=1):
        rest = rest_by_id.get(mi["restaurant_id"])
        dish = dish_by_id.get(mi["canonical_dish_id"])
        if rest is None or dish is None:
            continue

        ing_names = [ing_code_to_name.get(code, code) for code in dish.get("ingredients", [])]
        # Giả định đánh giá synthetic offline: bộ seed chuẩn hóa cung cấp nguyên liệu đầy đủ
        # để benchmark kiểm thử lọc dị ứng (không áp dụng làm bằng chứng xác minh production).
        pool.append(
            {
                "menu_item": {
                    "id": idx,
                    "name": mi["name"],
                    "price": mi["price"],
                    "is_available": mi.get("is_available", True),
                    "ingredients_verified": bool(ing_names),
                },
                "restaurant": {
                    "id": rest_int_id[rest["id"]],
                    "name": rest["name"],
                    "latitude": rest["latitude"],
                    "longitude": rest["longitude"],
                    "delivery_radius_km": rest.get("delivery_radius_km", 5.0),
                    "status": rest.get("status", "approved"),
                    "is_accepting_orders": rest.get("is_accepting_orders", True),
                },
                "canonical_dish": {
                    "id": dish_int_id[dish["id"]],
                    "region": dish["region"],
                    "spiciness_level": dish.get("spiciness_level", 0),
                    "ingredients": ing_names,
                    "allergens": dish.get("allergens", []),
                },
                "actual_ingredients": list(ing_names),
                "ingredients": ing_names,
                "order_count": 0,
                "view_count": 0,
            }
        )
    return pool


def build_test_profiles(n: int = 30, *, seed: int = 2026) -> list[dict]:
    """Sinh hồ sơ mô phỏng có hai nguyên liệu yêu thích, không trùng nhóm cần tránh."""
    rng = random.Random(seed)
    region_choices = [["north"], ["central"], ["south"], ["north", "central"], ["south", "north"]]
    ing_pools = {
        "north": ["thịt bò", "bánh phở", "thịt lợn", "bún tươi", "đậu phụ"],
        "central": ["bún tươi", "thịt bò", "ớt", "tôm", "cá"],
        "south": [
            "gạo / cơm",
            "thịt lợn",
            "tôm",
            "nước cốt dừa",
            "rau thơm (húng quế, ngò gai, kinh giới)",
        ],
    }
    avoid_options = [[], ["đậu phộng"], ["hải sản"], ["thịt bò"], ["thịt lợn"], ["gluten"]]

    profiles: list[dict] = []
    for i in range(n):
        regions = region_choices[i % len(region_choices)]
        primary_region = regions[0]
        avoided = avoid_options[i % len(avoid_options)]
        terms = exclusion_terms(set(avoided))
        choices = [name for name in ing_pools[primary_region] if not contains_excluded(name, terms)]
        liked = rng.sample(choices, k=2)

        profiles.append(
            {
                "user_id": f"TEST_USER_{seed}_{i + 1:02d}",
                "lat": BASE_LAT + rng.uniform(-0.008, 0.008),
                "lng": BASE_LNG + rng.uniform(-0.008, 0.008),
                "regions": regions,
                "spice_level": i % 4,
                "liked_ingredients": liked,
                "avoided_ingredients": avoided,
            }
        )
    return profiles


def simulate_history(pool: list[dict]) -> None:
    """Tính lượt xem và đặt trong bộ nhớ, tách các phiên lịch sử khỏi hồ sơ đánh giá."""
    by_id = {row["menu_item"]["id"]: row for row in pool}
    for row in pool:
        row["order_count"] = 0
        row["view_count"] = 0

    rng = random.Random(42)
    for profile in build_test_profiles(100, seed=2025):
        eligible = CandidateFilter.filter_candidates(
            pool,
            profile["lat"],
            profile["lng"],
            avoided_ingredients=profile["avoided_ingredients"],
        )
        choices = [r for r in eligible if r["canonical_dish"]["region"] in profile["regions"]]
        if not choices:
            continue
        viewed = rng.sample(choices, k=min(5, len(choices)))
        for row in viewed:
            by_id[row["menu_item"]["id"]]["view_count"] += 1
        # Trong các món đã xem, đặt ở quán gần nhất, ưu tiên món rẻ hơn khi cùng khoảng cách.
        ordered = min(viewed, key=lambda r: (r["distance_km"], r["menu_item"]["price"]))
        by_id[ordered["menu_item"]["id"]]["order_count"] += 1


def flatten_for_ranking(filtered: list[dict]) -> list[dict]:
    flat: list[dict] = []
    for item in filtered:
        mi = item["menu_item"]
        rest = item["restaurant"]
        canon = item["canonical_dish"]
        flat.append(
            {
                "menu_item_id": mi["id"],
                "restaurant_id": rest["id"],
                "restaurant_name": rest["name"],
                "canonical_dish_id": canon["id"],
                "dish_name": mi["name"],
                "price": mi["price"],
                "distance_km": item["distance_km"],
                "region": canon["region"],
                "spiciness_level": canon["spiciness_level"],
                "ingredients": item["ingredients"],
                "allergens": canon.get("allergens", []),
                "order_count": item.get("order_count", 0),
                "view_count": item.get("view_count", 0),
            }
        )
    return flat


def is_relevant(item: dict, profile: dict) -> bool:
    """
    Tiêu chí relevant cho offline evaluation:
      - Khớp vùng miền ưa thích CỦA user, VÀ
      - Độ cay chênh lệch <= 1 cấp so với khẩu vị,
      - Hoặc có ít nhất 1 nguyên liệu yêu thích + cùng vùng miền.
    """
    region_ok = item["region"] in profile["regions"]
    spice_ok = abs(int(item["spiciness_level"]) - int(profile["spice_level"])) <= 1
    ing_set = {ingredient_key(s) for s in item["ingredients"]}
    liked_hit = any(ingredient_key(ing) in ing_set for ing in profile["liked_ingredients"])
    return region_ok and (spice_ok or liked_hit)


def percentile_95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))
    return ordered[idx]


def compare_content_weights() -> dict[tuple[float, float, float], float]:
    """So sánh trọng số trên hồ sơ phát triển riêng, giữ nguyên quy tắc gán nhãn."""
    pool = build_candidate_pool()
    profiles = build_test_profiles(30, seed=2024)
    trials = {
        weights: RecommendationScorer(weights=weights)
        for weights in ((0.35, 0.25, 0.40), (0.40, 0.30, 0.30), (0.45, 0.25, 0.30))
    }
    hits = dict.fromkeys(trials, 0)
    slots = 0
    for profile in profiles:
        eligible = CandidateFilter.filter_candidates(
            pool,
            profile["lat"],
            profile["lng"],
            avoided_ingredients=profile["avoided_ingredients"],
        )
        flat = flatten_for_ranking(eligible)
        if len(flat) < 5:
            continue
        by_id = {item["menu_item_id"]: item for item in flat}
        slots += 5
        for weights, scorer in trials.items():
            ranked = Diversifier.diversify(scorer.score_candidates(flat, profile), top_k=5)
            hits[weights] += sum(is_relevant(by_id[c.menu_item_id], profile) for c in ranked.items)
    if not slots:
        raise ValueError("Tập phát triển không có hồ sơ đủ 5 món.")
    return {weights: count / slots for weights, count in hits.items()}


def run_synthetic() -> None:
    pool = build_candidate_pool()
    simulate_history(pool)
    profiles = build_test_profiles(30)
    scorer = RecommendationScorer()

    content_p5_list: list[float] = []
    baseline_p5_list: list[float] = []
    latencies_ms: list[float] = []
    allergen_leaks = 0
    short_scores = {ALGORITHM_VERSION_CONTENT: [], "baseline": []}
    empty_pool = 0

    for prof in profiles:
        t0 = time.perf_counter()

        filtered = CandidateFilter.filter_candidates(
            menu_items_with_context=pool,
            user_lat=prof["lat"],
            user_lng=prof["lng"],
            max_radius_km=5.0,
            avoided_ingredients=prof["avoided_ingredients"],
            liked_regions=prof["regions"],
        )
        flat = flatten_for_ranking(filtered)
        by_id = {c["menu_item_id"]: c for c in flat}

        scored = scorer.score_candidates(flat, prof)
        diversified = Diversifier.diversify(scored, top_k=5)
        top_content = [by_id[c.menu_item_id] for c in diversified.items]

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        # Baseline
        top_base = BaselineRecommender.recommend(flat, top_k=5).items

        if not flat:
            empty_pool += 1
        avoid_set = exclusion_terms(set(prof["avoided_ingredients"]))
        for name, results in ((ALGORITHM_VERSION_CONTENT, top_content), ("baseline", top_base)):
            for item in results:
                tags = item["ingredients"] + item.get("allergens", [])
                if any(contains_excluded(tag, avoid_set) for tag in tags):
                    allergen_leaks += 1
            if 0 < len(results) < 5:
                short_scores[name].append(
                    sum(is_relevant(it, prof) for it in results) / len(results)
                )

        if len(top_content) == len(top_base) == 5:
            rel_content = sum(1 for it in top_content if is_relevant(it, prof))
            content_p5_list.append(rel_content / 5.0)
            rel_base = sum(1 for it in top_base if is_relevant(it, prof))
            baseline_p5_list.append(rel_base / 5.0)

    if not content_p5_list:
        raise ValueError(
            "Không có hồ sơ đủ 5 món ở cả hai cách xếp hạng. "
            f"{empty_pool} hồ sơ không có món sau lọc."
        )
    avg_content_p5 = statistics.mean(content_p5_list)
    avg_base_p5 = statistics.mean(baseline_p5_list)
    diff_p5 = avg_content_p5 - avg_base_p5
    p50_ms = statistics.median(latencies_ms)
    p95_ms = percentile_95(latencies_ms)

    print("=" * 60)
    print("MÔ PHỎNG OFFLINE · ĐỘ KHỚP VỚI QUY TẮC TRÊN HỒ SƠ MẪU")
    print(f"Hồ sơ đủ 5 món       : {len(content_p5_list)}/{len(profiles)}")
    print(f"Tỷ lệ hồ sơ thiếu món: {1 - len(content_p5_list) / len(profiles):.1%}")
    print(f"Không có món sau lọc : {empty_pool}")
    for name, scores in short_scores.items():
        if scores:
            print(
                f"{name} Precision@k (1–4 món): {statistics.mean(scores):.4f} ({len(scores)} hồ sơ)"
            )
    print("=" * 60)
    print(f"Candidate pool        : {len(pool)} món ăn từ 20 quán")
    print(
        f"Lịch sử mô phỏng      : {sum(r['view_count'] for r in pool)} lượt xem, "
        f"{sum(r['order_count'] for r in pool)} lượt đặt"
    )
    print(f"{ALGORITHM_VERSION_CONTENT} Precision@5: {avg_content_p5:.4f} (Mục tiêu >= 0.60)")
    print(f"Baseline   Precision@5: {avg_base_p5:.4f}")
    print(f"Chênh lệch Precision@5: {diff_p5:+.4f} (Mục tiêu >= +0.05)")
    print(f"Vi phạm bộ lọc tránh  : {allergen_leaks} lượt gợi ý")
    print(f"Độ trễ offline p50    : {p50_ms:.2f} ms")
    print(f"Độ trễ offline p95    : {p95_ms:.2f} ms")
    print("=" * 60)

    assert avg_content_p5 >= 0.60, f"Precision@5 chưa đạt >= 0.60: {avg_content_p5}"
    assert diff_p5 >= 0.05, f"Chênh lệch so với baseline chưa đạt >= 0.05: {diff_p5}"
    assert allergen_leaks == 0, f"Số lượt gợi ý vi phạm bộ lọc tránh: {allergen_leaks}"
    assert p95_ms < 2000.0, f"Độ trễ p95 vượt 2000 ms: {p95_ms}"
    print("Đã qua kiểm tra mô phỏng offline.")


def _estimate(score: dict) -> str:
    mean = f"{score['mean']:.4f}"
    interval = score["ci95"]
    if interval is None:
        return mean + " (chưa đủ người)"
    return f"{mean} [{interval[0]:.4f}, {interval[1]:.4f}]"


def render_blind_report(report: dict) -> str:
    """Chỉ xuất số liệu tổng hợp, không kèm mã khách, điểm từng món hay vị trí."""
    lines = ["# Đánh giá mù gợi ý món ăn", ""]
    if "study_inputs" in report:
        inputs = report["study_inputs"]
        lines.extend(
            [
                f"Có {inputs['customers_with_preferences']} tài khoản khách đã khai báo khẩu vị "
                f"và {inputs['menu_items']} món đang bán tại quán đã duyệt và nhận đơn.",
                "Thống kê này loại dữ liệu mô phỏng.",
                "Số món trên chưa lọc theo giờ mở cửa, vị trí và khẩu vị.",
                "",
            ]
        )
        if inputs["menu_items"] < 5:
            lines.extend(["**Danh mục hiện chưa đủ 5 món để tạo phiếu Top 5.**", ""])
    if "status" in report:
        return "\n".join([*lines, report["status"]])
    if report["mode"] == "preview":
        lines.append("**Chạy thử. Các phiếu này được tách khỏi kết quả chính thức.**")
    else:
        c = report["collection"]
        lines.extend(
            [
                f"Mốc khóa lịch sử `{report['cutoff']}`.",
                f"Kế hoạch gồm {c['target_users']} người × {c['cases_per_user']} tình huống "
                f"= {c['target_cases']} phiếu.",
                f"Trong {c['participants']} tài khoản đã nộp, {c['on_target']} nộp đủ, "
                f"{c['under_target']} nộp thiếu và {c['over_target']} nộp vượt kế hoạch.",
            ]
        )
    shortage = report["shortage_rate"]
    lines.extend(
        [
            f"Phiên bản `{report['version']}`.",
            "",
            f"Đã tạo {report['started']} phiếu, trong đó {report['empty']} phiếu trống. "
            f"Đã nộp {report['submitted']} phiếu. Đối chứng dùng thứ tự cố định trên "
            f"{report['fixed_order_submissions']} phiếu đã nộp.",
        ]
    )
    if shortage is not None:
        lines.append(f"Tỷ lệ thiếu 5 ứng viên trên các lượt tạo phiếu là {shortage:.2%}.")
    if report["identical_top5"]:
        lines.append(
            f"Có {report['identical_top5']} phiếu cùng 5 món ở cả hai bên. "
            "Đổi thứ tự các món này không làm thay đổi Precision@5."
        )
    lines.extend(
        [
            "",
            "| Nhóm | Chỉ số | Phiếu | Tài khoản | AI | Đối chứng | Chênh lệch |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for group, label in (("all", "Tất cả"), ("new", "Khách mới"), ("returning", "Có lịch sử")):
        for name, score in report[group].items():
            values = " | ".join(
                _estimate(score[key]) if score["cases"] else "—"
                for key in ("ai", "baseline", "difference")
            )
            lines.append(f"| {label} | {name} | {score['cases']} | {score['users']} | {values} |")
    lines.extend(
        [
            "",
            "Chênh lệch bằng AI trừ đối chứng. Khoảng tin cậy 95% trong ngoặc vuông "
            "dùng 2.000 lần lấy mẫu lại theo tài khoản. Phiếu thiếu món được báo cáo riêng.",
        ]
    )
    if "targets" in report:
        targets = report["targets"]
        lines.extend(
            [
                "",
                f"Mục tiêu Precision@5 của AI ≥ {targets['min_precision']:.2f} "
                f"và chênh lệch ≥ {targets['min_difference']:.2f}.",
            ]
        )
        if not report["collection"]["matches_plan"]:
            lines.append(
                "Chưa kết luận vì số tài khoản hoặc số phiếu mỗi tài khoản chưa khớp kế hoạch."
            )
        elif targets["met"] is None:
            lines.append("Chưa kết luận vì chưa có phiếu đủ 5 món mỗi bên.")
        else:
            lines.append(
                "Đạt cả hai mục tiêu." if targets["met"] else "Có ít nhất một mục tiêu chưa đạt."
            )
    return "\n".join(lines)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Đánh giá gợi ý và đo hiệu năng API.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--development", action="store_true", help="So sánh trọng số trên tập phát triển riêng"
    )
    modes.add_argument(
        "--api", action="store_true", help="Đo tải HTTP trên PostgreSQL 16 tạm, 10 khách × 10 lượt"
    )
    modes.add_argument("--blind", action="store_true", help="Phiếu thật của đợt đã cấu hình")
    modes.add_argument("--preview", action="store_true", help="Chỉ phiếu chạy thử")
    parser.add_argument(
        "--markdown", action="store_true", help="In báo cáo đánh giá mù dạng Markdown"
    )
    args = parser.parse_args()
    if args.markdown and not (args.blind or args.preview):
        parser.error("--markdown cần đi cùng --blind hoặc --preview.")
    if args.development:
        print("Tập phát triển (seed 2024) · vùng miền, độ cay, nguyên liệu")
        for weights, precision in compare_content_weights().items():
            print(f"{weights} · Precision@5 = {precision:.4f}")
        return
    if args.api:
        from scripts.benchmark_api import USERS, run_benchmark
        from tests.postgres_test_support import PostgresTestSafetyError

        try:
            report = run_benchmark(build_candidate_pool(), build_test_profiles(USERS))
        except PostgresTestSafetyError as exc:
            parser.error(str(exc))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not report["passed"]:
            raise SystemExit(1)
        return
    if not (args.blind or args.preview):
        run_synthetic()
        return
    from app.ai.evaluation_report import blind_report
    from app.database import SessionLocal

    with SessionLocal() as db:
        report = blind_report(db, preview=args.preview)
    print(
        render_blind_report(report)
        if args.markdown
        else json.dumps(report, ensure_ascii=False, indent=2)
    )


if __name__ == "__main__":
    main()
