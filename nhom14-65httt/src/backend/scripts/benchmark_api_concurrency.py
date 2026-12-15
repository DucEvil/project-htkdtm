"""Live HTTP concurrency benchmark for POST /api/v1/recommendations/.

Mục tiêu:
  - Đo full HTTP round-trip latency qua FastAPI + PostgreSQL 16 với httpx + asyncio.
  - Chuẩn bị 10 tài khoản Customer riêng biệt (tiền tố email perf5314-) qua API thật.
  - Chạy warm-up tách biệt hoàn toàn khỏi 100 request đo chính thức.
  - Giới hạn concurrency bằng asyncio.Semaphore và tính percentile theo Nearest Rank.

Lưu ý an toàn:
  - Mặc định chỉ cho phép địa chỉ localhost / 127.0.0.1.
  - Không hardcode, không in và không lưu mật khẩu hay JWT token vào output/JSON.
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import math
import os
import platform
import re
import secrets
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

ALLOWED_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})
DEFAULT_BASE_URL = "http://127.0.0.1:18000"
DEFAULT_REQUESTS = 100
DEFAULT_CONCURRENCY = 10
DEFAULT_WARMUP = 10
DEFAULT_ACCOUNT_COUNT = 10
DEFAULT_TIMEOUT_SECONDS = 15.0
P95_THRESHOLD_MS = 2000.0

DEFAULT_LATITUDE = 21.0084
DEFAULT_LONGITUDE = 105.8242
DEFAULT_RADIUS_KM = 5.0
DEFAULT_TOP_K = 5

EMAIL_PREFIX = "perf5314-"
REGISTER_ENDPOINT = "/api/v1/auth/register"
LOGIN_ENDPOINT = "/api/v1/auth/login"
PREFERENCES_ENDPOINT = "/api/v1/preferences/"
RECOMMEND_ENDPOINT = "/api/v1/recommendations/"

PREFERENCE_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "regions": ["Bắc"],
        "spice_level": 1,
        "liked_ingredients": ["thịt bò", "bánh phở"],
        "avoided_ingredients": [],
        "exploration_level": 1,
    },
    {
        "regions": ["Trung"],
        "spice_level": 2,
        "liked_ingredients": ["bún tươi", "thịt bò"],
        "avoided_ingredients": [],
        "exploration_level": 1,
    },
    {
        "regions": ["Nam"],
        "spice_level": 1,
        "liked_ingredients": ["thịt lợn", "tôm"],
        "avoided_ingredients": [],
        "exploration_level": 2,
    },
    {
        "regions": ["Bắc", "Trung"],
        "spice_level": 2,
        "liked_ingredients": ["thịt lợn", "bún tươi"],
        "avoided_ingredients": [],
        "exploration_level": 1,
    },
    {
        "regions": ["Nam", "Bắc"],
        "spice_level": 0,
        "liked_ingredients": ["thịt bò", "đậu phụ"],
        "avoided_ingredients": [],
        "exploration_level": 0,
    },
)

_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+")


class BenchmarkError(RuntimeError):
    """Lỗi nền cho công cụ benchmark HTTP."""


class BenchmarkPreparationError(BenchmarkError):
    """Lỗi khi chuẩn bị 10 tài khoản Customer trước benchmark."""


class BenchmarkWarmupError(BenchmarkError):
    """Lỗi khi chạy các request warm-up trước benchmark."""


@dataclass(frozen=True)
class BenchmarkConfig:
    """Cấu hình đã kiểm tra tính hợp lệ cho một lần chạy benchmark."""

    base_url: str
    requests: int = DEFAULT_REQUESTS
    concurrency: int = DEFAULT_CONCURRENCY
    warmup: int = DEFAULT_WARMUP
    output: Path | None = None
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    account_count: int = DEFAULT_ACCOUNT_COUNT


@dataclass(frozen=True)
class CustomerAccount:
    """Tài khoản Customer dùng trong bộ nhớ; ẩn token khỏi repr để tránh rò rỉ."""

    email: str
    user_id: int | None
    access_token: str = field(repr=False)


@dataclass(frozen=True)
class AccountPreparationSummary:
    """Tóm tắt không chứa bí mật cho bước chuẩn bị tài khoản."""

    requested_accounts: int
    prepared_accounts: int
    email_prefix: str
    emails: list[str]
    duration_seconds: float
    excluded_from_benchmark: bool = True


@dataclass(frozen=True)
class RequestSample:
    """Kết quả đo cho một HTTP request đơn lẻ."""

    request_index: int
    account_email: str
    session_id: str
    status_code: int | None
    latency_ms: float
    ok: bool
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class WarmupSummary:
    """Thống kê riêng cho giai đoạn warm-up (không tính vào benchmark chính thức)."""

    total_requests: int
    succeeded_requests: int
    failed_requests: int
    status_distribution: dict[str, int]
    duration_seconds: float
    excluded_from_benchmark: bool = True


@dataclass(frozen=True)
class LatencyMetrics:
    """Các chỉ số độ trễ theo phương pháp Nearest Rank."""

    count: int
    min_ms: float | None
    max_ms: float | None
    mean_ms: float | None
    p50_ms: float | None
    p90_ms: float | None
    p95_ms: float | None
    p99_ms: float | None


def sanitize_error_message(message: str) -> str:
    """Loại bỏ JWT/Bearer token nếu có khỏi thông điệp lỗi trước khi lưu log/JSON."""
    cleaned = _BEARER_RE.sub("Bearer [REDACTED]", message)
    cleaned = _JWT_RE.sub("[REDACTED_JWT]", cleaned)
    return cleaned.strip()[:300]


def validate_base_url(base_url: str) -> str:
    """Xác thực base URL, chỉ cho phép localhost hoặc 127.0.0.1."""
    raw = base_url.strip()
    if not raw:
        raise ValueError("base_url không được để trống.")
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("base_url phải bắt đầu bằng http:// hoặc https://.")
    if parsed.username or parsed.password:
        raise ValueError("base_url không được chứa thông tin xác thực.")
    hostname = (parsed.hostname or "").lower()
    if hostname not in ALLOWED_LOCAL_HOSTS:
        raise ValueError(
            f"Chỉ cho phép benchmark trên localhost hoặc 127.0.0.1 (nhận được: {hostname!r})."
        )
    if parsed.query or parsed.fragment:
        raise ValueError("base_url không được chứa query string hoặc fragment.")
    return raw.rstrip("/")


def validate_config(
    *,
    base_url: str,
    requests: int,
    concurrency: int,
    warmup: int,
    output: Path | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    account_count: int = DEFAULT_ACCOUNT_COUNT,
) -> BenchmarkConfig:
    """Kiểm tra toàn bộ tham số CLI trước khi thực thi."""
    normalized_url = validate_base_url(base_url)
    if requests < 1:
        raise ValueError("--requests phải lớn hơn hoặc bằng 1.")
    if concurrency < 1:
        raise ValueError("--concurrency phải lớn hơn hoặc bằng 1.")
    if warmup < 0:
        raise ValueError("--warmup phải lớn hơn hoặc bằng 0.")
    if timeout_seconds <= 0:
        raise ValueError("--timeout phải lớn hơn 0.")
    if account_count < 1:
        raise ValueError("Số lượng tài khoản Customer phải lớn hơn hoặc bằng 1.")
    return BenchmarkConfig(
        base_url=normalized_url,
        requests=requests,
        concurrency=concurrency,
        warmup=warmup,
        output=output,
        timeout_seconds=timeout_seconds,
        account_count=account_count,
    )


def build_arg_parser() -> argparse.ArgumentParser:
    """Tạo CLI parser cho benchmark_api_concurrency."""
    parser = argparse.ArgumentParser(
        description="Live HTTP concurrency benchmark cho POST /api/v1/recommendations/."
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"Địa chỉ FastAPI cục bộ (mặc định: {DEFAULT_BASE_URL}, chỉ localhost/127.0.0.1).",
    )
    parser.add_argument(
        "--requests",
        type=int,
        default=DEFAULT_REQUESTS,
        help=f"Tổng số request đo chính thức (mặc định: {DEFAULT_REQUESTS}).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=DEFAULT_CONCURRENCY,
        help=f"Số request đồng thời tối đa (mặc định: {DEFAULT_CONCURRENCY}).",
    )
    parser.add_argument(
        "--warmup",
        type=int,
        default=DEFAULT_WARMUP,
        help=f"Số request warm-up trước khi đo (mặc định: {DEFAULT_WARMUP}).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Đường dẫn file JSON lưu báo cáo kết quả (không chứa mật khẩu/token).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Timeout mỗi HTTP request tính bằng giây (mặc định: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    return parser


def parse_args(argv: list[str] | None = None) -> BenchmarkConfig:
    """Đọc và xác thực tham số dòng lệnh."""
    parser = build_arg_parser()
    ns = parser.parse_args(argv)
    return validate_config(
        base_url=ns.base_url,
        requests=ns.requests,
        concurrency=ns.concurrency,
        warmup=ns.warmup,
        output=ns.output,
        timeout_seconds=ns.timeout,
    )


def compute_nearest_rank_percentile(values: list[float], percentile: float) -> float | None:
    """Tính percentile theo phương pháp Nearest Rank: index = max(0, ceil(p * n) - 1)."""
    if not values:
        return None
    if not (0.0 < percentile <= 1.0):
        raise ValueError("percentile phải nằm trong khoảng (0, 1].")
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return ordered[index]


def compute_latency_metrics(latencies_ms: list[float]) -> LatencyMetrics:
    """Tính min/max/mean/p50/p90/p95/p99 (ms); trả về None nếu danh sách rỗng."""
    if not latencies_ms:
        return LatencyMetrics(
            count=0,
            min_ms=None,
            max_ms=None,
            mean_ms=None,
            p50_ms=None,
            p90_ms=None,
            p95_ms=None,
            p99_ms=None,
        )
    ordered = sorted(latencies_ms)
    return LatencyMetrics(
        count=len(ordered),
        min_ms=round(ordered[0], 3),
        max_ms=round(ordered[-1], 3),
        mean_ms=round(sum(ordered) / len(ordered), 3),
        p50_ms=round(compute_nearest_rank_percentile(ordered, 0.50) or 0.0, 3),
        p90_ms=round(compute_nearest_rank_percentile(ordered, 0.90) or 0.0, 3),
        p95_ms=round(compute_nearest_rank_percentile(ordered, 0.95) or 0.0, 3),
        p99_ms=round(compute_nearest_rank_percentile(ordered, 0.99) or 0.0, 3),
    )


def classify_http_status(status_code: int | None) -> str:
    """Phân loại mã trạng thái HTTP hoặc lỗi mạng để thống kê phân bố."""
    if status_code is None:
        return "network_or_timeout_error"
    return str(status_code)


def _detect_total_ram_gb() -> float | str:
    """Xác định tổng RAM (GB) chỉ dùng standard library; nếu không được trả về thông báo."""
    try:
        if sys.platform == "win32":

            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemoryStatusEx()
            stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024**3), 2)
        elif hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if isinstance(pages, int) and isinstance(page_size, int) and pages > 0:
                return round((pages * page_size) / (1024**3), 2)
    except Exception:
        pass
    return "không thu thập được"


def collect_environment_info(config: BenchmarkConfig) -> dict[str, Any]:
    """Thu thập thông tin môi trường chạy benchmark không cần cài thêm package."""
    return {
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "ram_gb": _detect_total_ram_gb(),
        "base_url": config.base_url,
        "requests": config.requests,
        "concurrency": config.concurrency,
        "warmup": config.warmup,
    }


def build_recommendation_payload(session_id: str | None = None) -> dict[str, Any]:
    """Tạo payload đúng theo RecommendationRequestSchema của POST /api/v1/recommendations/."""
    return {
        "latitude": DEFAULT_LATITUDE,
        "longitude": DEFAULT_LONGITUDE,
        "session_id": session_id or str(uuid4()),
        "radius_km": DEFAULT_RADIUS_KM,
        "top_k": DEFAULT_TOP_K,
    }


async def prepare_customer_accounts(
    client: httpx.AsyncClient,
    config: BenchmarkConfig,
) -> tuple[list[CustomerAccount], AccountPreparationSummary]:
    """Đăng ký, đăng nhập và lưu khẩu vị cho 10 tài khoản Customer qua API thật.

    Nếu bất kỳ tài khoản nào thất bại, dừng ngay bằng BenchmarkPreparationError.
    """
    t0 = time.perf_counter()
    run_tag = uuid4().hex[:8]
    accounts: list[CustomerAccount] = []

    for idx in range(config.account_count):
        email = f"{EMAIL_PREFIX}{run_tag}-{idx + 1:02d}@example.vn"
        password = secrets.token_urlsafe(24)
        full_name = f"Perf Customer {idx + 1:02d}"
        pref_payload = PREFERENCE_TEMPLATES[idx % len(PREFERENCE_TEMPLATES)]

        try:
            reg_res = await client.post(
                REGISTER_ENDPOINT,
                json={
                    "email": email,
                    "password": password,
                    "full_name": full_name,
                    "role": "customer",
                },
            )
            if reg_res.status_code != 201:
                raise BenchmarkPreparationError(
                    f"Đăng ký tài khoản {email} thất bại với HTTP {reg_res.status_code}."
                )

            login_res = await client.post(
                LOGIN_ENDPOINT,
                json={"email": email, "password": password},
            )
            if login_res.status_code != 200:
                raise BenchmarkPreparationError(
                    f"Đăng nhập tài khoản {email} thất bại với HTTP {login_res.status_code}."
                )
            token_body = login_res.json()
            access_token = token_body.get("access_token")
            if not isinstance(access_token, str) or not access_token.strip():
                raise BenchmarkPreparationError(
                    f"Phản hồi đăng nhập của {email} không chứa access_token hợp lệ."
                )
            user_info = token_body.get("user") or {}
            user_id = user_info.get("id") if isinstance(user_info, dict) else None

            pref_res = await client.put(
                PREFERENCES_ENDPOINT,
                headers={"Authorization": f"Bearer {access_token}"},
                json=pref_payload,
            )
            if pref_res.status_code != 200:
                raise BenchmarkPreparationError(
                    f"Lưu khẩu vị cho {email} thất bại với HTTP {pref_res.status_code}."
                )

            accounts.append(
                CustomerAccount(email=email, user_id=user_id, access_token=access_token)
            )
        except BenchmarkPreparationError:
            raise
        except httpx.HTTPError as exc:
            raise BenchmarkPreparationError(
                f"Lỗi kết nối khi chuẩn bị tài khoản {email}: {sanitize_error_message(str(exc))}"
            ) from exc

    elapsed = round(time.perf_counter() - t0, 4)
    summary = AccountPreparationSummary(
        requested_accounts=config.account_count,
        prepared_accounts=len(accounts),
        email_prefix=EMAIL_PREFIX,
        emails=[acc.email for acc in accounts],
        duration_seconds=elapsed,
        excluded_from_benchmark=True,
    )
    return accounts, summary


async def send_recommendation_request(
    client: httpx.AsyncClient,
    account: CustomerAccount,
    request_index: int,
) -> RequestSample:
    """Gửi 1 request tới POST /api/v1/recommendations/, không retry, đo full HTTP latency."""
    session_id = str(uuid4())
    payload = build_recommendation_payload(session_id=session_id)
    headers = {"Authorization": f"Bearer {account.access_token}"}

    t0 = time.perf_counter()
    try:
        response = await client.post(RECOMMEND_ENDPOINT, headers=headers, json=payload)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        if response.status_code == 200:
            return RequestSample(
                request_index=request_index,
                account_email=account.email,
                session_id=session_id,
                status_code=200,
                latency_ms=latency_ms,
                ok=True,
            )
        return RequestSample(
            request_index=request_index,
            account_email=account.email,
            session_id=session_id,
            status_code=response.status_code,
            latency_ms=latency_ms,
            ok=False,
            error_type="http_status_error",
            error_message=f"HTTP {response.status_code}",
        )
    except httpx.TimeoutException as exc:
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return RequestSample(
            request_index=request_index,
            account_email=account.email,
            session_id=session_id,
            status_code=None,
            latency_ms=latency_ms,
            ok=False,
            error_type="timeout",
            error_message=sanitize_error_message(str(exc) or exc.__class__.__name__),
        )
    except httpx.ConnectError as exc:
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return RequestSample(
            request_index=request_index,
            account_email=account.email,
            session_id=session_id,
            status_code=None,
            latency_ms=latency_ms,
            ok=False,
            error_type="connection_error",
            error_message=sanitize_error_message(str(exc) or exc.__class__.__name__),
        )
    except Exception as exc:  # noqa: BLE001
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return RequestSample(
            request_index=request_index,
            account_email=account.email,
            session_id=session_id,
            status_code=None,
            latency_ms=latency_ms,
            ok=False,
            error_type="unexpected_error",
            error_message=sanitize_error_message(f"{exc.__class__.__name__}: {exc}"),
        )


async def run_warmup(
    client: httpx.AsyncClient,
    accounts: list[CustomerAccount],
    warmup_requests: int,
) -> WarmupSummary:
    """Chạy warm-up tách biệt; báo lỗi rõ ràng và dừng nếu có request warm-up thất bại."""
    if not accounts:
        raise BenchmarkWarmupError("Không có tài khoản Customer nào để chạy warm-up.")
    t0 = time.perf_counter()
    samples: list[RequestSample] = []
    for idx in range(warmup_requests):
        account = accounts[idx % len(accounts)]
        sample = await send_recommendation_request(client, account, request_index=idx)
        samples.append(sample)
    elapsed = round(time.perf_counter() - t0, 4)

    status_dist = dict(Counter(classify_http_status(s.status_code) for s in samples))
    succeeded = sum(1 for s in samples if s.ok)
    failed = len(samples) - succeeded
    summary = WarmupSummary(
        total_requests=len(samples),
        succeeded_requests=succeeded,
        failed_requests=failed,
        status_distribution=status_dist,
        duration_seconds=elapsed,
        excluded_from_benchmark=True,
    )
    if failed > 0:
        first_err = next((s for s in samples if not s.ok), None)
        detail = (
            f"error_type={first_err.error_type}, detail={first_err.error_message}"
            if first_err
            else "unknown"
        )
        raise BenchmarkWarmupError(
            f"Warm-up thất bại {failed}/{len(samples)} request ({detail}). Dừng benchmark."
        )
    return summary


async def run_load_benchmark(
    client: httpx.AsyncClient,
    accounts: list[CustomerAccount],
    total_requests: int,
    concurrency: int,
) -> tuple[list[RequestSample], float, int]:
    """Chạy đồng thời total_requests với giới hạn asyncio.Semaphore(concurrency)."""
    if not accounts:
        raise BenchmarkError("Danh sách tài khoản Customer không được rỗng.")
    semaphore = asyncio.Semaphore(concurrency)
    in_flight = 0
    max_observed_concurrency = 0

    async def _worker(req_idx: int) -> RequestSample:
        nonlocal in_flight, max_observed_concurrency
        account = accounts[req_idx % len(accounts)]
        async with semaphore:
            in_flight += 1
            if in_flight > max_observed_concurrency:
                max_observed_concurrency = in_flight
            try:
                return await send_recommendation_request(client, account, request_index=req_idx)
            finally:
                in_flight -= 1

    wall_start = time.perf_counter()
    tasks = [asyncio.create_task(_worker(i)) for i in range(total_requests)]
    samples = await asyncio.gather(*tasks)
    total_wall_seconds = time.perf_counter() - wall_start
    return list(samples), total_wall_seconds, max_observed_concurrency


def summarize_benchmark(
    samples: list[RequestSample],
    total_wall_seconds: float,
    max_observed_concurrency: int,
) -> dict[str, Any]:
    """Tổng hợp toàn bộ chỉ số hiệu năng, phân bố trạng thái và đánh giá nghiệm thu."""
    total = len(samples)
    succeeded = sum(1 for s in samples if s.ok)
    failed = total - succeeded
    error_rate_percent = round((failed / total) * 100.0, 4) if total > 0 else None
    throughput_rps = (
        round(total / total_wall_seconds, 4) if total > 0 and total_wall_seconds > 0 else None
    )

    status_distribution = dict(
        sorted(Counter(classify_http_status(s.status_code) for s in samples).items())
    )
    error_breakdown = dict(
        sorted(Counter(s.error_type for s in samples if s.error_type is not None).items())
    )

    all_latencies = [s.latency_ms for s in samples]
    ok_latencies = [s.latency_ms for s in samples if s.ok and s.status_code == 200]

    all_metrics = compute_latency_metrics(all_latencies)
    ok_metrics = compute_latency_metrics(ok_latencies)

    errors_sanitized = [
        {
            "request_index": s.request_index,
            "account_email": s.account_email,
            "status_code": s.status_code,
            "error_type": s.error_type,
            "error_message": sanitize_error_message(s.error_message or ""),
            "latency_ms": round(s.latency_ms, 3),
        }
        for s in samples
        if not s.ok
    ]

    all_http_200 = total > 0 and succeeded == total
    zero_error_rate = error_rate_percent == 0.0
    p95_under_2000ms = ok_metrics.p95_ms is not None and ok_metrics.p95_ms < P95_THRESHOLD_MS

    return {
        "benchmark": {
            "total_requests": total,
            "succeeded_requests": succeeded,
            "failed_requests": failed,
            "error_rate_percent": error_rate_percent,
            "total_duration_seconds": round(total_wall_seconds, 4),
            "throughput_rps": throughput_rps,
            "max_observed_concurrency": max_observed_concurrency,
            "error_breakdown": error_breakdown,
        },
        "latency_metrics": {
            "method": "nearest_rank",
            "formula": "index = max(0, ceil(p * n) - 1)",
            "all_completed_requests": asdict(all_metrics),
            "http_200_only": asdict(ok_metrics),
        },
        "http_status_distribution": status_distribution,
        "errors": errors_sanitized,
        "acceptance_evaluation": {
            "all_http_200": all_http_200,
            "zero_error_rate": zero_error_rate,
            "p95_under_2000ms": p95_under_2000ms,
            "p95_threshold_ms": P95_THRESHOLD_MS,
            "passed": all_http_200 and zero_error_rate and p95_under_2000ms,
        },
    }


def build_report(
    config: BenchmarkConfig,
    prep_summary: AccountPreparationSummary,
    warmup_summary: WarmupSummary,
    benchmark_summary: dict[str, Any],
) -> dict[str, Any]:
    """Đóng gói báo cáo JSON hoàn chỉnh không chứa mật khẩu hay JWT token."""
    return {
        "metadata": {
            "script": "benchmark_api_concurrency.py",
            "endpoint": f"POST {RECOMMEND_ENDPOINT}",
            "generated_at_utc": datetime.now(UTC).isoformat(),
        },
        "environment": collect_environment_info(config),
        "configuration": {
            "base_url": config.base_url,
            "requests": config.requests,
            "concurrency": config.concurrency,
            "warmup": config.warmup,
            "timeout_seconds": config.timeout_seconds,
            "account_count": config.account_count,
            "payload_template": {
                "latitude": DEFAULT_LATITUDE,
                "longitude": DEFAULT_LONGITUDE,
                "radius_km": DEFAULT_RADIUS_KM,
                "top_k": DEFAULT_TOP_K,
                "session_id": "<uuid4 per request>",
            },
        },
        "account_preparation": asdict(prep_summary),
        "warmup": asdict(warmup_summary),
        "benchmark": benchmark_summary["benchmark"],
        "latency_metrics": benchmark_summary["latency_metrics"],
        "http_status_distribution": benchmark_summary["http_status_distribution"],
        "errors": benchmark_summary["errors"],
        "acceptance_evaluation": benchmark_summary["acceptance_evaluation"],
    }


def write_json_report(report: dict[str, Any], output_path: Path) -> None:
    """Ghi báo cáo JSON ra đĩa với UTF-8."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


async def execute_benchmark(config: BenchmarkConfig) -> dict[str, Any]:
    """Điều phối tuần tự: chuẩn bị 10 tài khoản -> warm-up -> 100 request benchmark."""
    timeout = httpx.Timeout(config.timeout_seconds)
    limits = httpx.Limits(
        max_connections=max(20, config.concurrency * 2),
        max_keepalive_connections=max(10, config.concurrency),
    )
    async with httpx.AsyncClient(
        base_url=config.base_url,
        timeout=timeout,
        limits=limits,
    ) as client:
        accounts, prep_summary = await prepare_customer_accounts(client, config)
        warmup_summary = await run_warmup(client, accounts, config.warmup)
        samples, wall_seconds, max_conc = await run_load_benchmark(
            client,
            accounts,
            total_requests=config.requests,
            concurrency=config.concurrency,
        )
    benchmark_summary = summarize_benchmark(samples, wall_seconds, max_conc)
    report = build_report(config, prep_summary, warmup_summary, benchmark_summary)
    if config.output is not None:
        write_json_report(report, config.output)
    return report


def print_console_summary(report: dict[str, Any]) -> None:
    """In tóm tắt kết quả ra stdout (không in mật khẩu hay JWT token)."""
    bm = report["benchmark"]
    ok_lat = report["latency_metrics"]["http_200_only"]
    all_lat = report["latency_metrics"]["all_completed_requests"]
    acc = report["acceptance_evaluation"]
    print("=" * 68)
    print(f"LIVE HTTP BENCHMARK: {report['metadata']['endpoint']}")
    print(f"Base URL          : {report['configuration']['base_url']}")
    print(
        f"Measured requests : {bm['total_requests']} "
        f"(concurrency={report['configuration']['concurrency']}, "
        f"max_observed={bm['max_observed_concurrency']}, "
        f"warmup_excluded={report['warmup']['total_requests']})"
    )
    print(
        f"Success / Failed  : {bm['succeeded_requests']} / {bm['failed_requests']} "
        f"(error_rate={bm['error_rate_percent']}%)"
    )
    print(f"Status codes      : {report['http_status_distribution']}")
    print(f"Duration / RPS    : {bm['total_duration_seconds']} s / {bm['throughput_rps']} req/s")
    print(
        f"HTTP 200 latency  : min={ok_lat['min_ms']} ms | p50={ok_lat['p50_ms']} ms | "
        f"p90={ok_lat['p90_ms']} ms | p95={ok_lat['p95_ms']} ms | "
        f"p99={ok_lat['p99_ms']} ms | max={ok_lat['max_ms']} ms"
    )
    print(
        f"All req latency   : min={all_lat['min_ms']} ms | p50={all_lat['p50_ms']} ms | "
        f"p95={all_lat['p95_ms']} ms | p99={all_lat['p99_ms']} ms | max={all_lat['max_ms']} ms"
    )
    print(f"Acceptance PASSED : {acc['passed']}")
    print("=" * 68)


def main(argv: list[str] | None = None) -> int:
    """Điểm vào CLI của công cụ benchmark."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        config = parse_args(argv)
    except ValueError as exc:
        print(f"Lỗi cấu hình: {exc}", file=sys.stderr)
        return 2
    try:
        report = asyncio.run(execute_benchmark(config))
    except BenchmarkError as exc:
        print(f"Lỗi benchmark: {exc}", file=sys.stderr)
        return 1
    print_console_summary(report)
    return 0 if report["acceptance_evaluation"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
