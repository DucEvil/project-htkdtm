"""Kiểm tra ảnh đầu vào cho thực đơn và nhận diện nguyên liệu."""

import warnings
from io import BytesIO

from fastapi import Request
from PIL import Image

from app.exceptions import AppError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


async def read_image(request: Request) -> tuple[bytes, str]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in FORMATS:
        raise AppError("IMAGE_TYPE_INVALID", "Chỉ nhận ảnh JPEG, PNG hoặc WebP.", 415)
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_BYTES:
            raise AppError("IMAGE_SIZE_INVALID", "Dung lượng ảnh tối đa là 5 MB.", 413)
        content.extend(chunk)
    return bytes(content), content_type


def decode_image(content: bytes, content_type: str, max_pixels: int = MAX_PIXELS) -> Image.Image:
    if not content or len(content) > MAX_BYTES:
        raise AppError("IMAGE_SIZE_INVALID", "Ảnh cần có dung lượng từ 1 byte đến 5 MB.", 413)
    if content_type not in FORMATS:
        raise AppError("IMAGE_TYPE_INVALID", "Chỉ nhận ảnh JPEG, PNG hoặc WebP.", 415)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content), formats=[FORMATS[content_type]]) as image:
                if image.format != FORMATS[content_type] or image.width * image.height > max_pixels:
                    raise ValueError("Invalid image format or dimensions")
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Animated images are not supported")
                image.verify()
            image = Image.open(BytesIO(content), formats=[FORMATS[content_type]])
            image.load()
            return image
    except (
        SyntaxError,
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
