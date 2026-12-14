"""Upload dùng bytes thật, xác thực thật và Cloudinary SDK được kiểm soát."""

from io import BytesIO

import cloudinary.exceptions
import pytest
from PIL import Image

from app.auth.utils import create_token
from app.config import settings
from app.vendor import image_upload

PATH = "/api/v1/vendor/menu-images"


def headers(uid=2, content_type="image/png"):
    return {"Authorization": "Bearer " + create_token(uid, "access"), "Content-Type": content_type}


def png():
    stream = BytesIO()
    Image.new("RGB", (2, 2), "green").save(stream, format="PNG")
    return stream.getvalue()


@pytest.fixture
def provider(monkeypatch):
    for key, value in [
        ("CLOUDINARY_CLOUD_NAME", "viviet-test"),
        ("CLOUDINARY_API_KEY", "test-key"),
        ("CLOUDINARY_API_SECRET", "secret-never-public"),
    ]:
        monkeypatch.setattr(settings, key, value)
    calls = []

    def upload(stream, **options):
        content = stream.read()
        calls.append((content, options))
        with Image.open(BytesIO(content)) as image:
            extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[image.format]
        assert stream.name == "menu-image." + extension
        return {
            "public_id": options["public_id"],
            "resource_type": "image",
            "secure_url": "https://res.cloudinary.com/viviet-test/image/upload/"
            + options["public_id"]
            + ".png",
        }

    monkeypatch.setattr(image_upload.cloudinary.uploader, "upload", upload)
    return calls


def test_upload_uses_membership_and_private_credentials(menu_api, provider):
    client, _ = menu_api
    config = client.get(PATH + "/config", headers=headers())
    assert config.json()["configured"] is True
    assert "secret" not in config.text
    response = client.post(PATH, content=png(), headers=headers())
    assert response.status_code == 201
    body = response.json()
    assert body["public_id"].startswith("viviet/restaurants/1/menu/")
    assert body["image_url"].startswith("https://res.cloudinary.com/viviet-test/image/upload/")
    assert response.headers["cache-control"] == "no-store"
    assert "secret" not in response.text and "api_key" not in response.text
    content, options = provider[0]
    assert content == png() and options["api_secret"] == "secret-never-public"
    assert options["overwrite"] is False and options["resource_type"] == "image"


@pytest.mark.parametrize("format,content_type", [("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_other_supported_formats(menu_api, provider, format, content_type):
    client, _ = menu_api
    stream = BytesIO()
    Image.new("RGB", (2, 2), "green").save(stream, format=format)
    content = stream.getvalue()
    response = client.post(PATH, content=content, headers=headers(content_type=content_type))
    assert response.status_code == 201
    assert provider[0][0] == content


def test_animated_image_is_rejected(menu_api, provider):
    client, _ = menu_api
    stream = BytesIO()
    Image.new("RGB", (2, 2), "green").save(
        stream, format="PNG", save_all=True, append_images=[Image.new("RGB", (2, 2), "red")]
    )
    assert client.post(PATH, content=stream.getvalue(), headers=headers()).status_code == 422
    assert provider == []


@pytest.mark.parametrize("uid,status", [(None, 401), (1, 403), (3, 403), (5, 404)])
def test_upload_requires_vendor_with_restaurant(menu_api, provider, uid, status):
    client, _ = menu_api
    response = client.post(PATH, content=png(), headers=headers(uid) if uid else {})
    assert response.status_code == status
    assert provider == []


def test_missing_configuration_is_explicit(menu_api, monkeypatch, provider):
    client, _ = menu_api
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "")
    assert client.get(PATH + "/config", headers=headers()).json()["configured"] is False
    response = client.post(PATH, content=png(), headers=headers())
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "IMAGE_UPLOAD_NOT_CONFIGURED"
    assert provider == []


@pytest.mark.parametrize(
    "content,content_type,status",
    [
        (b"", "image/png", 413),
        (b"not an image", "image/png", 422),
        (b"<svg/>", "image/svg+xml", 415),
        (b"x" * (5 * 1024 * 1024 + 1), "image/png", 413),
    ],
    ids=["empty", "corrupt", "svg", "too-large"],
)
def test_invalid_files_never_reach_provider(menu_api, provider, content, content_type, status):
    client, _ = menu_api
    assert (
        client.post(PATH, content=content, headers=headers(content_type=content_type)).status_code
        == status
    )
    assert provider == []


def test_header_must_match_decoded_file_and_limit_dimensions(menu_api, provider, monkeypatch):
    client, _ = menu_api
    assert (
        client.post(PATH, content=png(), headers=headers(content_type="image/jpeg")).status_code
        == 422
    )
    monkeypatch.setattr(image_upload, "MAX_PIXELS", 3)
    assert client.post(PATH, content=png(), headers=headers()).status_code == 422
    assert provider == []


def test_provider_error_does_not_leak_secret(menu_api, provider, monkeypatch):
    client, _ = menu_api

    def fail(*args, **kwargs):
        raise cloudinary.exceptions.Error("secret-never-public")

    monkeypatch.setattr(image_upload.cloudinary.uploader, "upload", fail)
    response = client.post(PATH, content=png(), headers=headers())
    assert response.status_code == 502
    assert "secret-never-public" not in response.text


def test_untrusted_provider_url_is_rejected(menu_api, provider, monkeypatch):
    client, _ = menu_api
    monkeypatch.setattr(
        image_upload.cloudinary.uploader,
        "upload",
        lambda *args, **kwargs: {
            "secure_url": "https://evil.example/a.png",
            "public_id": kwargs["public_id"],
            "resource_type": "image",
        },
    )
    assert client.post(PATH, content=png(), headers=headers()).status_code == 502


def _image_bytes(fmt: str) -> bytes:
    stream = BytesIO()
    Image.new("RGB", (2, 2), "green").save(stream, format=fmt)
    return stream.getvalue()


@pytest.mark.parametrize(
    ("fmt", "content_type"),
    [
        ("JPEG", "image/jpeg"),
        ("JPEG", "IMAGE/JPEG"),
        ("JPEG", "image/jpeg ; charset=binary"),
        ("JPEG", "IMAGE/JPEG ; charset=binary"),
        ("PNG", "image/png;charset=binary"),
        ("PNG", "image/png ; foo=bar"),
        ("PNG", "  Image/PNG  ; charset=binary "),
        ("WEBP", "Image/WebP"),
        ("WEBP", "image/webp ; charset=binary"),
        ("WEBP", "Image/WebP ; foo=bar"),
    ],
)
def test_upload_normalizes_supported_content_type_headers(menu_api, provider, fmt, content_type):
    client, _ = menu_api
    content = _image_bytes(fmt)
    response = client.post(PATH, content=content, headers=headers(content_type=content_type))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["public_id"].startswith("viviet/restaurants/1/menu/")
    assert response.headers["cache-control"] == "no-store"
    assert "secret" not in response.text and "api_key" not in response.text
    assert len(provider) == 1
    assert provider[0][0] == content


@pytest.mark.parametrize(
    "content_type",
    [
        None,
        "",
        "   ",
        "application/pdf",
        "image/svg+xml",
        "image/jpg",
        "image /png",
        "image/ png",
        "image/gif ; charset=binary",
        "application/octet-stream ; foo=bar",
    ],
    ids=[
        "missing",
        "empty",
        "whitespace-only",
        "pdf",
        "svg",
        "image-jpg-alias",
        "internal-space-before-slash",
        "internal-space-after-slash",
        "gif-with-param",
        "octet-stream-with-param",
    ],
)
def test_upload_rejects_missing_or_unsupported_content_type(menu_api, provider, content_type):
    client, _ = menu_api
    req_headers = {"Authorization": "Bearer " + create_token(2, "access")}
    if content_type is not None:
        req_headers["Content-Type"] = content_type
    response = client.post(PATH, content=png(), headers=req_headers)
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "IMAGE_TYPE_INVALID"
    assert provider == []


@pytest.mark.parametrize(
    ("content", "content_type", "expected_status", "expected_code"),
    [
        (png(), "IMAGE/JPEG ; charset=binary", 422, "IMAGE_CONTENT_INVALID"),
        (b"not-a-valid-png", "image/png ; charset=binary", 422, "IMAGE_CONTENT_INVALID"),
        (b"", "Image/WebP ; foo=bar", 413, "IMAGE_SIZE_INVALID"),
        (
            b"x" * (5 * 1024 * 1024 + 1),
            "image/png ; charset=binary",
            413,
            "IMAGE_SIZE_INVALID",
        ),
    ],
    ids=["format-mismatch", "corrupt-body", "empty-body", "oversized-body"],
)
def test_normalized_headers_still_enforce_content_and_size_validation(
    menu_api, provider, content, content_type, expected_status, expected_code
):
    client, _ = menu_api
    response = client.post(PATH, content=content, headers=headers(content_type=content_type))
    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == expected_code
    assert provider == []


@pytest.mark.parametrize(
    ("uid", "secret_value", "expected_status", "expected_code"),
    [
        (None, "secret-never-public", 401, "UNAUTHENTICATED"),
        (1, "secret-never-public", 403, "FORBIDDEN"),
        (3, "secret-never-public", 403, "FORBIDDEN"),
        (5, "secret-never-public", 404, "NOT_FOUND"),
        (2, "", 503, "IMAGE_UPLOAD_NOT_CONFIGURED"),
    ],
    ids=["unauthenticated", "customer", "admin", "vendor-no-restaurant", "unconfigured"],
)
def test_auth_and_config_precedence_with_noncanonical_header(
    menu_api, provider, monkeypatch, uid, secret_value, expected_status, expected_code
):
    client, _ = menu_api
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", secret_value)
    req_headers = {"Content-Type": "IMAGE/PNG ; charset=binary"}
    if uid is not None:
        req_headers["Authorization"] = "Bearer " + create_token(uid, "access")
    response = client.post(PATH, content=png(), headers=req_headers)
    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == expected_code
    assert provider == []
