"""Unit tests độc lập cho scripts/benchmark_api_concurrency.py.

Không yêu cầu FastAPI, PostgreSQL, Docker hay kết nối mạng thực tế.
Mọi tương tác HTTP đều dùng httpx.MockTransport trong bộ nhớ.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from scripts import benchmark_api_concurrency as bm

# ---------------------------------------------------------------------------
# 1. Nearest-rank percentile & 2. Empty input
# ---------------------------------------------------------------------------


def test_nearest_rank_percentile_exact_formula() -> None:
    values = [float(i) for i in range(1, 101)]
    assert bm.compute_nearest_rank_percentile(values, 0.50) == 50.0
    assert bm.compute_nearest_rank_percentile(values, 0.90) == 90.0
    assert bm.compute_nearest_rank_percentile(values, 0.95) == 95.0
    assert bm.compute_nearest_rank_percentile(values, 0.99) == 99.0


def test_nearest_rank_percentile_unsorted_and_single_value() -> None:
    assert bm.compute_nearest_rank_percentile([40.0, 10.0, 30.0, 20.0], 0.50) == 20.0
    assert bm.compute_nearest_rank_percentile([40.0, 10.0, 30.0, 20.0], 0.95) == 40.0
    assert bm.compute_nearest_rank_percentile([12.5], 0.95) == 12.5


def test_nearest_rank_percentile_empty_and_invalid() -> None:
    assert bm.compute_nearest_rank_percentile([], 0.95) is None
    with pytest.raises(ValueError):
        bm.compute_nearest_rank_percentile([1.0, 2.0], 0.0)
    with pytest.raises(ValueError):
        bm.compute_nearest_rank_percentile([1.0, 2.0], 1.5)


def test_compute_latency_metrics_empty_returns_none_fields() -> None:
    metrics = bm.compute_latency_metrics([])
    assert metrics.count == 0
    assert metrics.min_ms is None
    assert metrics.max_ms is None
    assert metrics.mean_ms is None
    assert metrics.p50_ms is None
    assert metrics.p90_ms is None
    assert metrics.p95_ms is None
    assert metrics.p99_ms is None


def test_summarize_benchmark_empty_samples() -> None:
    summary = bm.summarize_benchmark([], total_wall_seconds=1.0, max_observed_concurrency=0)
    assert summary["benchmark"]["total_requests"] == 0
    assert summary["benchmark"]["error_rate_percent"] is None
    assert summary["benchmark"]["throughput_rps"] is None
    assert summary["latency_metrics"]["all_completed_requests"]["p95_ms"] is None
    assert summary["latency_metrics"]["http_200_only"]["p95_ms"] is None
    assert summary["acceptance_evaluation"]["passed"] is False


# ---------------------------------------------------------------------------
# 3. HTTP status classification & 4. Error rate / throughput
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (200, "200"),
        (401, "401"),
        (422, "422"),
        (500, "500"),
        (None, "network_or_timeout_error"),
    ],
)
def test_classify_http_status(status_code: int | None, expected: str) -> None:
    assert bm.classify_http_status(status_code) == expected


def test_summarize_benchmark_error_rate_and_dual_percentiles() -> None:
    samples = [
        bm.RequestSample(0, "perf5314-a@example.vn", "s0", 200, 100.0, True),
        bm.RequestSample(1, "perf5314-b@example.vn", "s1", 200, 200.0, True),
        bm.RequestSample(2, "perf5314-c@example.vn", "s2", 200, 300.0, True),
        bm.RequestSample(
            3, "perf5314-d@example.vn", "s3", 500, 900.0, False, "http_status_error", "HTTP 500"
        ),
        bm.RequestSample(
            4, "perf5314-e@example.vn", "s4", None, 1500.0, False, "timeout", "ReadTimeout"
        ),
    ]
    summary = bm.summarize_benchmark(samples, total_wall_seconds=2.0, max_observed_concurrency=5)

    assert summary["benchmark"]["total_requests"] == 5
    assert summary["benchmark"]["succeeded_requests"] == 3
    assert summary["benchmark"]["failed_requests"] == 2
    assert summary["benchmark"]["error_rate_percent"] == 40.0
    assert summary["benchmark"]["throughput_rps"] == 2.5
    assert summary["benchmark"]["max_observed_concurrency"] == 5
    assert summary["http_status_distribution"] == {
        "200": 3,
        "500": 1,
        "network_or_timeout_error": 1,
    }
    assert summary["benchmark"]["error_breakdown"] == {
        "http_status_error": 1,
        "timeout": 1,
    }
    assert summary["latency_metrics"]["http_200_only"]["count"] == 3
    assert summary["latency_metrics"]["http_200_only"]["p95_ms"] == 300.0
    assert summary["latency_metrics"]["all_completed_requests"]["count"] == 5
    assert summary["latency_metrics"]["all_completed_requests"]["p95_ms"] == 1500.0
    assert summary["acceptance_evaluation"]["all_http_200"] is False
    assert summary["acceptance_evaluation"]["zero_error_rate"] is False
    assert summary["acceptance_evaluation"]["p95_under_2000ms"] is True
    assert summary["acceptance_evaluation"]["passed"] is False


# ---------------------------------------------------------------------------
# 5. Concurrency control, 6. HTTP error handling, 7. Timeout & connection error
# ---------------------------------------------------------------------------


def test_concurrency_limit_and_100_requests_distribution() -> None:
    in_flight = 0
    peak_in_flight = 0
    seen_sessions: list[str] = []
    seen_tokens: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak_in_flight
        assert request.url.path == bm.RECOMMEND_ENDPOINT
        body = json.loads(request.content.decode("utf-8"))
        assert body["latitude"] == bm.DEFAULT_LATITUDE
        assert body["longitude"] == bm.DEFAULT_LONGITUDE
        assert body["radius_km"] == bm.DEFAULT_RADIUS_KM
        assert body["top_k"] == bm.DEFAULT_TOP_K
        parsed_uuid = UUID(body["session_id"])
        assert parsed_uuid.version == 4
        seen_sessions.append(body["session_id"])
        seen_tokens.append(request.headers["Authorization"])

        in_flight += 1
        peak_in_flight = max(peak_in_flight, in_flight)
        await asyncio.sleep(0.005)
        in_flight -= 1
        return httpx.Response(200, json={"request_id": body["session_id"], "items": []})

    accounts = [
        bm.CustomerAccount(
            email=f"perf5314-test-{i + 1:02d}@example.vn",
            user_id=i + 1,
            access_token=f"tok-{i + 1:02d}",
        )
        for i in range(10)
    ]

    async def _run() -> tuple[list[bm.RequestSample], float, int]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:18000", transport=transport
        ) as client:
            return await bm.run_load_benchmark(client, accounts, total_requests=100, concurrency=10)

    samples, wall_seconds, max_observed = asyncio.run(_run())
    assert len(samples) == 100
    assert all(s.ok and s.status_code == 200 for s in samples)
    assert wall_seconds > 0
    assert 1 <= peak_in_flight <= 10
    assert max_observed <= 10
    assert len(set(seen_sessions)) == 100
    assert len(set(seen_tokens)) == 10


def test_http_errors_no_retry_and_benchmark_does_not_crash() -> None:
    call_count = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            return httpx.Response(500, json={"error": {"code": "INTERNAL_ERROR"}})
        if call_count == 4:
            return httpx.Response(401, json={"error": {"code": "UNAUTHORIZED"}})
        return httpx.Response(200, json={"items": []})

    accounts = [bm.CustomerAccount(email="perf5314-01@example.vn", user_id=1, access_token="tok-1")]

    async def _run() -> list[bm.RequestSample]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:18000", transport=transport
        ) as client:
            samples, _, _ = await bm.run_load_benchmark(
                client, accounts, total_requests=5, concurrency=2
            )
            return samples

    samples = asyncio.run(_run())
    assert call_count == 5  # Không retry request thất bại
    assert sum(1 for s in samples if s.ok) == 3
    assert sum(1 for s in samples if s.error_type == "http_status_error") == 2


def test_timeout_and_connection_errors_handled_gracefully() -> None:
    call_count = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.ReadTimeout("request timed out", request=request)
        if call_count == 2:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json={"items": []})

    accounts = [bm.CustomerAccount(email="perf5314-01@example.vn", user_id=1, access_token="tok-1")]

    async def _run() -> list[bm.RequestSample]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:18000", transport=transport
        ) as client:
            samples, _, _ = await bm.run_load_benchmark(
                client, accounts, total_requests=3, concurrency=1
            )
            return samples

    samples = asyncio.run(_run())
    assert [s.error_type for s in samples] == ["timeout", "connection_error", None]
    assert [s.status_code for s in samples] == [None, None, 200]
    assert all(s.latency_ms >= 0.0 for s in samples)


# ---------------------------------------------------------------------------
# 8. CLI configuration & 9. Invalid base URL guard
# ---------------------------------------------------------------------------


def test_cli_defaults_and_custom_args(tmp_path: Path) -> None:
    default_cfg = bm.parse_args([])
    assert default_cfg.base_url == "http://127.0.0.1:18000"
    assert default_cfg.requests == 100
    assert default_cfg.concurrency == 10
    assert default_cfg.warmup == 10
    assert default_cfg.output is None

    out_file = tmp_path / "bench.json"
    custom_cfg = bm.parse_args(
        [
            "--base-url",
            "http://localhost:8000/",
            "--requests",
            "50",
            "--concurrency",
            "5",
            "--warmup",
            "0",
            "--output",
            str(out_file),
        ]
    )
    assert custom_cfg.base_url == "http://localhost:8000"
    assert custom_cfg.requests == 50
    assert custom_cfg.concurrency == 5
    assert custom_cfg.warmup == 0
    assert custom_cfg.output == out_file


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "https://api.viviet.vn",
        "http://example.com:8000",
        "http://192.168.1.10:8000",
        "ftp://127.0.0.1:8000",
        "http://user:pass@127.0.0.1:8000",
        "http://127.0.0.1:8000?foo=bar",
    ],
)
def test_invalid_base_url_rejected(bad_url: str) -> None:
    with pytest.raises(ValueError):
        bm.validate_base_url(bad_url)


@pytest.mark.parametrize(
    "argv",
    [
        ["--requests", "0"],
        ["--concurrency", "0"],
        ["--warmup", "-1"],
        ["--timeout", "0"],
        ["--base-url", "https://prod.example.com"],
    ],
)
def test_cli_invalid_parameters_rejected(argv: list[str]) -> None:
    with pytest.raises(ValueError):
        bm.parse_args(argv)


# ---------------------------------------------------------------------------
# 10. Account preparation, Warm-up isolation & Secret safety
# ---------------------------------------------------------------------------


def test_prepare_accounts_stops_on_single_failure() -> None:
    reg_calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal reg_calls
        if request.url.path == bm.REGISTER_ENDPOINT:
            reg_calls += 1
            if reg_calls == 2:
                return httpx.Response(500, json={"error": "db_error"})
            return httpx.Response(201, json={"id": reg_calls})
        if request.url.path == bm.LOGIN_ENDPOINT:
            return httpx.Response(
                200,
                json={"access_token": "secret-jwt-value", "user": {"id": reg_calls}},
            )
        if request.url.path == bm.PREFERENCES_ENDPOINT:
            return httpx.Response(200, json={})
        return httpx.Response(404)

    cfg = bm.validate_config(
        base_url="http://127.0.0.1:18000",
        requests=10,
        concurrency=2,
        warmup=2,
        account_count=3,
    )

    async def _run() -> None:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(base_url=cfg.base_url, transport=transport) as client:
            await bm.prepare_customer_accounts(client, cfg)

    with pytest.raises(bm.BenchmarkPreparationError):
        asyncio.run(_run())


def test_warmup_failure_raises_clear_error() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    accounts = [bm.CustomerAccount(email="perf5314-01@example.vn", user_id=1, access_token="tok-1")]

    async def _run() -> None:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:18000", transport=transport
        ) as client:
            await bm.run_warmup(client, accounts, warmup_requests=3)

    with pytest.raises(bm.BenchmarkWarmupError, match="Warm-up thất bại"):
        asyncio.run(_run())


def test_json_report_contains_no_secrets_and_redacts_tokens(tmp_path: Path) -> None:
    fake_jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.signature123"
    acc = bm.CustomerAccount(email="perf5314-01@example.vn", user_id=1, access_token=fake_jwt)
    assert fake_jwt not in repr(acc)

    redacted = bm.sanitize_error_message(f"Authorization: Bearer {fake_jwt}")
    assert fake_jwt not in redacted
    assert "[REDACTED]" in redacted

    cfg = bm.validate_config(
        base_url="http://127.0.0.1:18000",
        requests=2,
        concurrency=2,
        warmup=1,
        output=tmp_path / "report.json",
    )
    prep = bm.AccountPreparationSummary(
        requested_accounts=1,
        prepared_accounts=1,
        email_prefix=bm.EMAIL_PREFIX,
        emails=[acc.email],
        duration_seconds=0.1,
    )
    warmup = bm.WarmupSummary(
        total_requests=1,
        succeeded_requests=1,
        failed_requests=0,
        status_distribution={"200": 1},
        duration_seconds=0.05,
    )
    samples = [
        bm.RequestSample(0, acc.email, "s0", 200, 45.0, True),
        bm.RequestSample(
            1, acc.email, "s1", 500, 60.0, False, "http_status_error", f"Bearer {fake_jwt}"
        ),
    ]
    summary = bm.summarize_benchmark(samples, total_wall_seconds=0.2, max_observed_concurrency=2)
    report = bm.build_report(cfg, prep, warmup, summary)
    assert cfg.output is not None
    bm.write_json_report(report, cfg.output)

    raw_json = cfg.output.read_text(encoding="utf-8")
    assert fake_jwt not in raw_json
    parsed = json.loads(raw_json)
    assert parsed["warmup"]["excluded_from_benchmark"] is True
    assert parsed["account_preparation"]["excluded_from_benchmark"] is True
    assert parsed["benchmark"]["total_requests"] == 2
