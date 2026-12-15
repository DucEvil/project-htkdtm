"""Kiểm tra cách phát tải, xác nhận phản hồi và tính p95 mà không cần Docker."""

import asyncio
import json
from collections import Counter
from uuid import uuid4

import httpx
import pytest

from scripts.benchmark_api import (
    ENDPOINT,
    Customer,
    Sample,
    _measure,
    _request,
    run_benchmark,
    summarize,
)
from tests.postgres_test_support import PostgresTestSafetyError


def test_requires_postgres_opt_in_before_connecting(monkeypatch):
    monkeypatch.delenv("RUN_POSTGRES_TESTS", raising=False)
    with pytest.raises(PostgresTestSafetyError, match="RUN_POSTGRES_TESTS"):
        run_benchmark([{}], [{} for _ in range(10)])


def test_no_samples_cannot_be_reported_as_zero_latency():
    with pytest.raises(ValueError, match="độ trễ"):
        summarize([], 0)


def _response():
    return {
        "request_id": str(uuid4()),
        "algorithm_version": "content_v1",
        "is_personalized": True,
        "total_candidates_after_filter": 12,
        "items": [
            dict(
                rank=i,
                menu_item_id=i,
                canonical_dish_id=i,
                dish_name="Phở",
                restaurant_id=i,
                restaurant_name="Quán",
                price=45000,
                distance_km=1,
                score=0.7,
                similarity_score=0.8,
                distance_score=0.9,
                feedback_score=0,
            )
            for i in range(1, 6)
        ],
    }


def test_ten_concurrent_users_exclude_login_and_warmup():
    active = peak = 0
    visits = Counter()
    warmup_ids = set()
    customers = [Customer(i, {"email": str(i)}, {"session_id": str(uuid4())}) for i in range(10)]

    async def handle(request):
        nonlocal active, peak
        payload = json.loads(request.content)
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(
                200, json={"user": {"id": int(payload["email"])}, "access_token": payload["email"]}
            )
        assert request.url.path == ENDPOINT
        uid = int(request.headers["Authorization"].split()[1])
        assert payload == customers[uid].payload
        active += 1
        peak = max(active, peak)
        await asyncio.sleep(0)
        active -= 1
        response = _response()
        if not visits[uid]:
            warmup_ids.add(response["request_id"])
        visits[uid] += 1
        return httpx.Response(200, json=response)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handle), base_url="http://test"
        ) as client:
            return await _measure(client, customers)

    batches = asyncio.run(run())
    assert peak == 10 and visits == {i: 11 for i in range(10)}
    assert not warmup_ids.intersection(str(s.request_id) for b in batches for s in b)
    assert summarize(batches, 500)["passed"]


def test_nearest_rank_p95_and_strict_threshold():
    samples = [Sample(i, request_id=uuid4()) for i in range(1, 101)]
    batches = [samples[i : i + 10] for i in range(0, 100, 10)]
    report = summarize(batches, 500)
    assert report["latency_ms"]["mean"] == 50.5
    assert report["latency_ms"]["p95"] == 95
    assert report["passed"]
    assert not summarize(batches, 499)["passed"]
    for sample in samples[-6:]:
        sample.duration_ms = 2000
    assert not summarize(batches, 500)["passed"]


def test_fast_failed_requests_and_duplicate_ids_cannot_pass():
    batches = [[Sample(1, request_id=uuid4()) for _ in range(10)] for _ in range(10)]
    batches[0][0] = Sample(1, "HTTP 503")
    report = summarize(batches, 495)
    assert report["requests"] == 100 and report["valid_responses"] == 99
    assert report["errors"] == {"HTTP 503": 1}
    assert not report["passed"]
    batches[0][0] = batches[0][1]
    assert not summarize(batches, 500)["passed"]


@pytest.mark.parametrize(
    "failure", ["timeout", "503", "invalid_json", "empty", "duplicate", "cold"]
)
def test_reject_failed_or_misleading_responses(failure):
    def handle(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("timeout")
        if failure == "503":
            return httpx.Response(503)
        if failure == "invalid_json":
            return httpx.Response(200, text="error")
        data = _response()
        if failure == "empty":
            data["items"] = []
        if failure == "duplicate":
            data["items"][1]["menu_item_id"] = 1
        if failure == "cold":
            data["is_personalized"] = False
        return httpx.Response(200, json=data)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handle), base_url="http://test"
        ) as client:
            return await _request(client, Customer(1, {}, {}), "test")

    assert asyncio.run(run()).error is not None
