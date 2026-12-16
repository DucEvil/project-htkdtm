"""Phân tích các nhận xét chưa đọc của mọi quán, để Superset có đủ số liệu.

python -m scripts.analyze_reviews
"""

import sys

from app.database import SessionLocal
from app.reviews.insights import analyze_pending


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    total = by_ai = 0
    with SessionLocal() as db:
        while True:
            result = analyze_pending(db)
            total += result.analyzed
            by_ai += result.by_ai
            # Dừng khi hết, hoặc khi Gemini lỗi để không lặp mãi trên cùng một lô.
            if not result.analyzed or (result.ai_configured and not result.by_ai):
                break
    print(f"Đã phân tích {total} nhận xét, {by_ai} bằng Gemini.")


if __name__ == "__main__":
    main()
