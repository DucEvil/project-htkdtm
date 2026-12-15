"""Đo tải API gợi ý qua HTTP trên một cơ sở dữ liệu PostgreSQL 16 tạm."""

from __future__ import annotations

import asyncio
import math
import multiprocessing
import os
import platform
import secrets
import socket
import statistics
import threading
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import time as clock_time
from importlib.metadata import version
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import uvicorn
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from alembic import command
from app.ai.config import ALGORITHM_VERSION_CONTENT
from app.ai.schemas import RecommendationResponseSchema
from app.auth.utils import hash_password
from app.config import Settings
from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.preferences.models import Preference
from app.restaurants.models import Restaurant, RestaurantStatus
from app.tracking.models import RecommendationImpression, RecommendationRequest
from app.users.models import User
from tests.postgres_test_support import managed_postgres_test_db

USERS = 10
ROUNDS = 10
TOP_K = 5
LIMIT_MS = 2_000
ENDPOINT = "/api/v1/recommendations/"


@dataclass
class Customer:
    user_id: int
    credentials: dict = field(repr=False)
    payload: dict


def _seed(db: Session, pool: list[dict], profiles: list[dict]) -> list[Customer]:
    """Nạp đúng tập ứng viên của phép đo offline, giữ 10 món ngừng bán."""
    restaurants, dishes, ingredients = {}, {}, {}
    for row in pool:
        rest, dish, item = row["restaurant"], row["canonical_dish"], row["menu_item"]
        if rest["id"] not in restaurants:
            restaurants[rest["id"]] = Restaurant(
                name=rest["name"],
                address="Hà Nội (mô phỏng)",
                latitude=rest["latitude"],
                longitude=rest["longitude"],
                delivery_radius_km=rest["delivery_radius_km"],
                status=RestaurantStatus(rest["status"]),
                accepting_orders=rest["is_accepting_orders"],
                opens_at=clock_time(0),
                closes_at=clock_time(0),
                is_simulated=True,
            )
        if dish["id"] not in dishes:
            dishes[dish["id"]] = CanonicalDish(
                name=item["name"],
                region=dish["region"],
                method="Mô phỏng",
                spice_level=dish["spiciness_level"],
                ingredients=row["ingredients"],
                is_simulated=True,
            )
        menu = MenuItem(
            restaurant=restaurants[rest["id"]],
            canonical_dish=dishes[dish["id"]],
            name=item["name"],
            price=item["price"],
            is_available=item["is_available"],
            ingredients_verified=item["ingredients_verified"],
            is_simulated=True,
        )
        for name in row["actual_ingredients"]:
            if name not in ingredients:
                ingredients[name] = Ingredient(name=name, is_simulated=True)
            menu.ingredient_links.append(MenuItemIngredient(ingredient=ingredients[name]))
        db.add(menu)

    customers = []
    for index, profile in enumerate(profiles, 1):
        password = secrets.token_urlsafe(18)
        user = User(
            email=f"load{index}@example.vn",
            full_name=f"Khách thử {index}",
            hashed_password=hash_password(password),
            is_simulated=True,
        )
        db.add(user)
        db.flush()
        db.add(
            Preference(
                user_id=user.id,
                regions=profile["regions"],
                spice_level=profile["spice_level"],
                liked_ingredients=profile["liked_ingredients"],
                avoided_ingredients=profile["avoided_ingredients"],
            )
        )
        customers.append(
            Customer(
                user.id,
                {"email": user.email, "password": password},
                {
                    "latitude": profile["lat"],
                    "longitude": profile["lng"],
                    "session_id": str(uuid4()),
                    "radius_km": 5.0,
                    "top_k": TOP_K,
                },
            )
        )
    return customers


def _serve(sock, stop):
    server = uvicorn.Server(uvicorn.Config("app.main:app", access_log=False, log_level="warning"))

    def shutdown():
        stop.wait()
        server.should_exit = True

    threading.Thread(target=shutdown, daemon=True).start()
    server.run(sockets=[sock])


@contextmanager
def _local_api(database_url: str):
    """Tiến trình mới nạp cấu hình DB tạm trước khi FastAPI tạo engine."""
    ctx = multiprocessing.get_context("spawn")
    stop = ctx.Event()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = ctx.Process(target=_serve, args=(sock, stop), daemon=True)
        with patch.dict(
            os.environ, DATABASE_URL=database_url, SECRET_KEY=secrets.token_urlsafe(40)
        ):
            server.start()
        try:
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            deadline = time.monotonic() + 30
            with httpx.Client(base_url=url, trust_env=False, timeout=1) as client:
                while server.is_alive() and time.monotonic() < deadline:
                    try:
                        if client.get("/ready").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError("API thử nghiệm chưa sẵn sàng.")
            yield url
        finally:
            stop.set()
            server.join(10)
            if server.is_alive():
                server.terminate()
                server.join()


@dataclass
class Sample:
    duration_ms: float
    error: str | None = None
    request_id: UUID | None = None
    candidates: int = 0
    items: tuple[int, ...] = ()


async def _request(client: httpx.AsyncClient, customer: Customer, token: str) -> Sample:
    headers = {"Authorization": f"Bearer {token}"}
    start = time.perf_counter()
    try:
        response = await client.post(ENDPOINT, json=customer.payload, headers=headers)
    except httpx.TransportError as exc:
        return Sample((time.perf_counter() - start) * 1000, type(exc).__name__)
    elapsed = (time.perf_counter() - start) * 1000
    if response.status_code != 200:
        return Sample(elapsed, f"HTTP {response.status_code}")
    try:
        data = RecommendationResponseSchema.model_validate_json(response.content)
        request_id = UUID(data.request_id)
    except ValueError:
        return Sample(elapsed, "invalid_response")
    items = tuple(item.menu_item_id for item in data.items)
    if (
        request_id.version != 4
        or not data.is_personalized
        or data.algorithm_version != ALGORITHM_VERSION_CONTENT
        or data.total_candidates_after_filter < TOP_K
        or len(set(items)) != TOP_K
        or [item.rank for item in data.items] != list(range(1, TOP_K + 1))
    ):
        return Sample(elapsed, "invalid_recommendations")
    return Sample(elapsed, None, request_id, data.total_candidates_after_filter, items)


async def _measure(client: httpx.AsyncClient, customers: list[Customer]) -> list[list[Sample]]:
    tokens = []
    for customer in customers:
        response = await client.post("/api/v1/auth/login", json=customer.credentials)
        response.raise_for_status()
        login = response.json()
        if login["user"]["id"] != customer.user_id:
            raise RuntimeError("Tài khoản trả về không khớp với dữ liệu thử.")
        tokens.append(login["access_token"])

    async def batch():
        return await asyncio.gather(
            *(
                _request(client, customer, token)
                for customer, token in zip(customers, tokens, strict=True)
            )
        )

    warmup = await batch()
    if any(sample.error for sample in warmup):
        raise RuntimeError(f"Lượt làm nóng không hợp lệ: {[s.error for s in warmup]}")
    return [await batch() for _ in range(ROUNDS)]


async def _run(url: str, customers: list[Customer]) -> list[list[Sample]]:
    async with httpx.AsyncClient(base_url=url, timeout=15, trust_env=False) as client:
        return await _measure(client, customers)


def _verify_tracking(db: Session, customers: list[Customer], batches: list[list[Sample]]) -> int:
    """Đối chiếu từng vị trí đã ghi với đúng khách, phiên và món trong phản hồi."""
    expected = {
        (s.request_id, customer.user_id, UUID(customer.payload["session_id"]), rank, item)
        for batch in batches
        for customer, s in zip(customers, batch, strict=True)
        for rank, item in enumerate(s.items, 1)
    }
    request_ids = {row[0] for row in expected}
    rows = db.execute(
        select(
            RecommendationRequest.id,
            RecommendationRequest.user_id,
            RecommendationRequest.session_id,
            RecommendationImpression.rank,
            RecommendationImpression.menu_item_id,
        )
        .join(RecommendationRequest.impressions)
        .where(
            RecommendationRequest.id.in_(request_ids),
            RecommendationRequest.is_simulated.is_(True),
            RecommendationImpression.is_simulated.is_(True),
        )
    )
    return len(expected.intersection(rows))


def summarize(batches: list[list[Sample]], matched: int) -> dict:
    samples = [s for batch in batches for s in batch]
    if not samples:
        raise ValueError("Chưa có phản hồi để tính độ trễ.")
    times = sorted(s.duration_ms for s in samples)
    errors = Counter(s.error for s in samples if s.error)
    candidates = [s.candidates for s in samples if not s.error]
    unique = len({s.request_id for s in samples if s.request_id})
    # Phân vị theo thứ hạng gần nhất. Tính cả thời gian chờ của yêu cầu lỗi.
    p95 = times[math.ceil(0.95 * len(times)) - 1]
    valid = (
        len(batches) == ROUNDS
        and all(len(b) == USERS for b in batches)
        and not errors
        and unique == USERS * ROUNDS
        and matched == USERS * ROUNDS * TOP_K
    )
    return {
        "endpoint": ENDPOINT,
        "algorithm": ALGORITHM_VERSION_CONTENT,
        "users": USERS,
        "warmup_requests": USERS,
        "rounds": ROUNDS,
        "requests": len(times),
        "valid_responses": len(candidates),
        "errors": dict(errors),
        "distinct_request_ids": unique,
        "matched_impressions": matched,
        "candidates_min": min(candidates, default=0),
        "candidates_max": max(candidates, default=0),
        "latency_ms": {
            "min": times[0],
            "mean": statistics.fmean(times),
            "median": statistics.median(times),
            "p95": p95,
            "max": times[-1],
        },
        "limit_ms_exclusive": LIMIT_MS,
        "passed": valid and p95 < LIMIT_MS,
        "samples_ms": [[round(s.duration_ms, 4) for s in batch] for batch in batches],
    }


def run_benchmark(pool: list[dict], profiles: list[dict]) -> dict:
    if len(profiles) != USERS or not pool:
        raise ValueError("Cần đủ 10 hồ sơ và thực đơn mẫu.")
    # Đọc POSTGRES_* ngay cả khi ứng dụng phát triển đang dùng SQLite.
    with managed_postgres_test_db(database_url=Settings(DATABASE_URL="").database_url) as temp:
        from tests.conftest import run_alembic_on_postgres_test_db

        run_alembic_on_postgres_test_db(temp, lambda cfg: command.upgrade(cfg, "head"))
        with Session(temp.engine) as db, db.begin():
            customers = _seed(db, pool, profiles)
            postgres = db.scalar(text("SHOW server_version"))
        with _local_api(temp.url.render_as_string(hide_password=False)) as url:
            batches = asyncio.run(_run(url, customers))
        with Session(temp.engine) as db:
            matched = _verify_tracking(db, customers, batches)
        report = summarize(batches, matched)
        report["environment"] = {
            "os": platform.platform(),
            "logical_cpus": os.cpu_count(),
            "python": platform.python_version(),
            "postgres": postgres,
            "fastapi": version("fastapi"),
            "uvicorn": version("uvicorn"),
            "httpx": version("httpx"),
            "workers": 1,
        }
        report["restaurants"] = len({entry["restaurant"]["id"] for entry in pool})
        report["menu_items"] = len(pool)
        return report
