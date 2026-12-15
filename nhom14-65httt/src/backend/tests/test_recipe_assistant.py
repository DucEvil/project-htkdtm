"""Kiểm tra tích hợp Gemini với HTTP giả lập, không gọi mạng hoặc dùng khóa thật."""

import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO

import httpx
import pytest
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.config import settings
from app.recipes import assistant, gemini
from app.recipes.models import RecipeAIUsage, RecipeSearchDaily

ROOT = "/api/v1/recipes"
STATUS = ROOT + "/assistant"
TEXT = ROOT + "/analyze-text"
PHOTO = ROOT + "/analyze-image"


def headers(uid=1, mime=None):
    result = {"Authorization": "Bearer " + create_token(uid, "access")}
    if mime:
        result["Content-Type"] = mime
    return result


def photo():
    stream = BytesIO()
    exif = Image.Exif()
    exif[270] = "private"
    exif[274] = 6
    Image.new("RGB", (2400, 1200), "green").save(stream, format="JPEG", exif=exif)
    return stream.getvalue()


def provider_result(data):
    return httpx.Response(
        200,
        json={
            "candidates": [
                {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(data)}]}}
            ]
        },
    )


@pytest.fixture(autouse=True)
def provider(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only-key")
    monkeypatch.setattr(settings, "GEMINI_DAILY_IMAGES", 5)
    monkeypatch.setattr(settings, "GEMINI_DAILY_TEXTS", 20)

    def post(url, **kwargs):
        assert url.startswith("https://generativelanguage.googleapis.com/v1beta/models/gemini-")
        assert "test-only-key" not in url and kwargs["headers"]["x-goog-api-key"] == "test-only-key"
        calls.append(kwargs["json"])
        return provider_result({"ingredients": ["Trứng", " cà chua ", "trứng"], "max_minutes": 25})

    monkeypatch.setattr(gemini.httpx, "post", post)
    return calls


def test_text_returns_draft_without_triggering_search(restaurant_api, provider):
    client, engine = restaurant_api
    msg = "Còn trứng, cà chua. Nấu trong 25 phút."
    response = client.post(TEXT, json={"text": "  " + msg + "  "}, headers=headers())
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "ingredients": ["trứng", "cà chua"],
        "max_minutes": 25,
        "remaining": 19,
    }
    assert provider[0]["contents"] == [{"role": "user", "parts": [{"text": msg}]}]
    assert "example.vn" not in str(provider) and "test-only-key" not in str(provider)
    assert client.get(STATUS, headers=headers()).json() == {
        "configured": True,
        "images_remaining": 5,
        "texts_remaining": 19,
    }
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(RecipeSearchDaily)) == 0
        assert db.get(RecipeAIUsage, (1, "text")).used == 1


def test_image_reencoded_and_daily_limits_are_separate(restaurant_api, provider, monkeypatch):
    client, _ = restaurant_api
    raw = photo()
    for i in range(5):
        r = client.post(PHOTO, headers=headers(1, "image/jpeg"), content=raw)
        assert r.status_code == 200
        assert r.json()["remaining"] == 4 - i and r.json()["max_minutes"] is None
    part = provider[0]["contents"][0]["parts"][0]["inlineData"]
    assert part["mimeType"] == "image/jpeg"
    with Image.open(BytesIO(base64.b64decode(part["data"]))) as image:
        assert image.size == (640, 1280) and not image.getexif()
    assert client.post(PHOTO, headers=headers(1, "image/jpeg"), content=raw).status_code == 429
    assert len(provider) == 5
    assert client.get(STATUS, headers=headers(2)).json()["images_remaining"] == 5
    assert client.post(TEXT, headers=headers(), json={"text": "trứng"}).status_code == 200
    tomorrow = assistant._today() + timedelta(days=1)
    monkeypatch.setattr(assistant, "_today", lambda: tomorrow)
    assert client.get(STATUS, headers=headers()).json()["images_remaining"] == 5
    assert (
        client.post(PHOTO, headers=headers(1, "image/jpeg"), content=raw).json()["remaining"] == 4
    )


def test_inputs_rejected_before_provider(restaurant_api, provider, monkeypatch):
    client, _ = restaurant_api
    for route in [STATUS, TEXT, PHOTO]:
        assert client.request("GET" if route == STATUS else "POST", route).status_code == 401
    for payload in [{"text": "  "}, {"text": "a" * 501}, {"text": "cơm", "user_id": 2}]:
        assert client.post(TEXT, headers=headers(), json=payload).status_code == 422
    for mime, data, status in [
        ("image/svg+xml", b"<svg/>", 415),
        ("image/png", photo(), 422),
        ("image/png", b"broken", 422),
        ("image/png", b"x" * (5 * 1024 * 1024 + 1), 413),
        ("image/jpeg", b"", 413),
    ]:
        assert client.post(PHOTO, headers=headers(1, mime), content=data).status_code == status
    monkeypatch.setattr(settings, "GEMINI_API_KEY", " ")
    assert not client.get(STATUS, headers=headers()).json()["configured"]
    assert client.post(TEXT, headers=headers(), json={"text": "cơm"}).status_code == 503
    assert not provider


def test_provider_errors_do_not_leak_or_spend_local_quota(restaurant_api, monkeypatch):
    client, _ = restaurant_api
    for result, status in [
        (httpx.Response(429, text="test-only-key"), 429),
        (httpx.Response(403, text="test-only-key"), 503),
        (httpx.Response(200, json={"candidates": []}), 502),
        (httpx.Response(200, text="bad response"), 502),
        (provider_result({"ingredients": ["a"] * 31, "max_minutes": 30}), 502),
        (provider_result({"ingredients": ["<script>"], "max_minutes": None}), 502),
        (provider_result({"ingredients": ["cơm"], "max_minutes": 241}), 502),
        (httpx.ReadTimeout("test-only-key"), 504),
        (httpx.ConnectError("test-only-key"), 503),
    ]:

        def post(*args, **kwargs):
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(gemini.httpx, "post", post)
        response = client.post(TEXT, headers=headers(), json={"text": "tôm"})
        assert response.status_code == status and "test-only-key" not in response.text
        assert client.get(STATUS, headers=headers()).json()["texts_remaining"] == 20


def test_last_slot_is_atomic(restaurant_api, monkeypatch, provider):
    client, _ = restaurant_api
    monkeypatch.setattr(settings, "GEMINI_DAILY_TEXTS", 1)

    def send(_):
        return client.post(TEXT, headers=headers(), json={"text": "trứng"}).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, range(2))) == [200, 429]
    assert len(provider) == 1
