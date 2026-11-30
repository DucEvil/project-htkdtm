"""Upload ảnh đã kiểm tra lên Cloudinary bằng SDK ký request ở backend."""

import re
import warnings
from io import BytesIO
from uuid import uuid4

import cloudinary.exceptions
import cloudinary.uploader
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from app.config import settings
from app.exceptions import AppError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


class ImageUploadResult(BaseModel):
    image_url: str
    public_id: str


def configured() -> bool:
    return bool(
        re.fullmatch(r"[a-zA-Z0-9_-]+", settings.CLOUDINARY_CLOUD_NAME)
        and settings.CLOUDINARY_API_KEY.strip()
        and settings.CLOUDINARY_API_SECRET.strip()
    )


def check_configuration():
    if not configured():
        raise AppError(
            "IMAGE_UPLOAD_NOT_CONFIGURED",
            "Chưa cấu hình Cloudinary. Bạn vẫn có thể giữ ảnh hiện tại và lưu món.",
            503,
        )


def upload_image(content: bytes, content_type: str, restaurant_id: int) -> ImageUploadResult:
    check_configuration()
    if not content or len(content) > MAX_BYTES:
        raise AppError("IMAGE_SIZE_INVALID", "Ảnh cần có dung lượng từ 1 byte đến 5 MB.", 413)
    if content_type not in FORMATS:
        raise AppError("IMAGE_TYPE_INVALID", "Chỉ nhận ảnh JPEG, PNG hoặc WebP.", 415)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                if image.format != FORMATS[content_type] or image.width * image.height > MAX_PIXELS:
                    raise ValueError("Invalid image format or dimensions")
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Animated images are not supported")
                image.verify()
            with Image.open(BytesIO(content)) as image:
                image.load()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ) as error:
        raise AppError(
            "IMAGE_CONTENT_INVALID",
            "File ảnh không hợp lệ, bị hỏng, có nhiều khung hoặc vượt 20 triệu điểm ảnh.",
            422,
        ) from error
    public_id = f"viviet/restaurants/{restaurant_id}/menu/{uuid4().hex}"
    stream = BytesIO(content)
    stream.name = (
        "menu-image." + {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[FORMATS[content_type]]
    )
    try:
        result = cloudinary.uploader.upload(
            stream,
            cloud_name=settings.CLOUDINARY_CLOUD_NAME,
            api_key=settings.CLOUDINARY_API_KEY,
            api_secret=settings.CLOUDINARY_API_SECRET,
            resource_type="image",
            public_id=public_id,
            overwrite=False,
            allowed_formats=["jpg", "png", "webp"],
            timeout=30,
        )
    except (cloudinary.exceptions.Error, OSError) as error:
        raise AppError(
            "IMAGE_UPLOAD_FAILED", "Chưa tải được ảnh lên Cloudinary. Hãy thử lại.", 502
        ) from error
    finally:
        stream.close()
    prefix = f"https://res.cloudinary.com/{settings.CLOUDINARY_CLOUD_NAME}/image/upload/"
    if (
        not isinstance(result, dict)
        or result.get("public_id") != public_id
        or result.get("resource_type") != "image"
        or not isinstance(result.get("secure_url"), str)
        or not result["secure_url"].startswith(prefix)
    ):
        raise AppError("IMAGE_UPLOAD_FAILED", "Chưa xác nhận được ảnh từ Cloudinary.", 502)
    return ImageUploadResult(image_url=result["secure_url"], public_id=public_id)
