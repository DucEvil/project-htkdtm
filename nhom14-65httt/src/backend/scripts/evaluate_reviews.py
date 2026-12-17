"""Đo độ chính xác khi đọc nhận xét, so từ điển với Gemini trên bộ nhãn JSON.

    python -m scripts.evaluate_reviews
    python -m scripts.evaluate_reviews --gemini

Mỗi cặp (nhận xét, khía cạnh, cảm xúc) là một đơn vị chấm: sai khía cạnh hoặc sai cảm xúc
đều tính là sai.
"""

import argparse
import json
import sys
from pathlib import Path

from app.reviews import gemini
from app.reviews.sentiment import Reading, analyze

LABELS = Path(__file__).with_name("review_labels.json")


def score(rows: list[dict], readings: list[Reading]) -> dict[str, float]:
    hit = predicted = expected = correct = 0
    for row, reading in zip(rows, readings, strict=True):
        truth, guess = set(row["aspects"].items()), set(reading.aspects.items())
        hit += len(truth & guess)
        predicted += len(guess)
        expected += len(truth)
        correct += row["sentiment"] == reading.sentiment
    precision = hit / predicted if predicted else 0.0
    recall = hit / expected if expected else 0.0
    total = precision + recall
    return {
        "accuracy": correct / len(rows),
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / total if total else 0.0,
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini", action="store_true", help="Gọi thêm Gemini để so sánh")
    parser.add_argument("--errors", action="store_true", help="In các câu đọc sai")
    args = parser.parse_args()
    rows = json.loads(LABELS.read_text(encoding="utf-8"))
    results = {"Từ điển": [analyze(row["comment"], row["rating"]) for row in rows]}
    if args.gemini:
        readings = []
        for start in range(0, len(rows), gemini.BATCH):
            batch = rows[start : start + gemini.BATCH]
            found = gemini.read_comments([(row["comment"], row["rating"]) for row in batch])
            if len(found) != len(batch):
                raise SystemExit("Gemini chưa trả đủ kết quả. Kiểm tra GEMINI_API_KEY và hạn mức.")
            readings += [found[i] for i in range(len(batch))]
        results["Gemini"] = readings
    print(f"{len(rows)} nhận xét đã gán nhãn")
    print(f"{'Cách đọc':<10}{'Cảm xúc chung':>15}{'Precision':>11}{'Recall':>9}{'F1':>7}")
    for name, readings in results.items():
        s = score(rows, readings)
        print(
            f"{name:<10}{s['accuracy']:>15.1%}{s['precision']:>11.1%}"
            f"{s['recall']:>9.1%}{s['f1']:>7.1%}"
        )
        if args.errors:
            for row, reading in zip(rows, readings, strict=True):
                if (row["sentiment"], row["aspects"]) != (reading.sentiment, reading.aspects):
                    print(f"  {row['comment']}\n    nhãn {row['sentiment']} {row['aspects']}")
                    print(f"    đọc  {reading.sentiment} {reading.aspects}")


if __name__ == "__main__":
    main()
