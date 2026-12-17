# Phân tích đánh giá cho chủ quán

Trang `/vendor/reviews` đọc nhận xét của khách, tách khía cạnh được khen hoặc chê và gợi ý việc nên làm trước. Dashboard Superset dùng cùng kết quả để so sánh giữa các quán.

## Cách hoạt động

```mermaid
flowchart LR
    A[Khách gửi đánh giá] --> B[Bộ từ điển tiếng Việt]
    B --> C[(review_analyses<br/>review_aspects)]
    D[Chủ quán bấm Phân tích] --> E{Có Gemini?}
    E -->|Có| F[Gemini đọc theo lô 30] --> C
    E -->|Không hoặc lỗi| B
    C --> G[Trang /vendor/reviews]
    C --> H[View fact_review_aspect] --> I[Superset]
```

- **Năm khía cạnh:** hương vị, khẩu phần, đóng gói, giao hàng, giá cả. Mỗi khía cạnh nhận một cảm xúc: khen, trung tính hoặc chê.
- **[Bộ từ điển](../src/backend/app/reviews/sentiment.py)** tách nhận xét thành mệnh đề, xử lý phủ định ("không bị khô" là khen) và chữ không dấu ("giao cham"). Số sao chỉ dùng khi phần chữ không cho biết cảm xúc.
- **[Gemini](../src/backend/app/reviews/gemini.py)** dùng chung `GEMINI_API_KEY` với trang công thức. Dữ liệu gửi đi chỉ gồm nội dung nhận xét và số sao. Khi Gemini lỗi, hệ thống dùng kết quả từ điển.
- **[Việc nên làm](../src/backend/app/reviews/insights.py):** một khía cạnh được gắn "Ưu tiên xử lý" khi có từ 3 lượt chê và lượt chê chiếm từ 40% số lần được nhắc. Ít hơn thì ghi "Theo dõi". Lời khuyên được soạn sẵn theo khía cạnh, không do AI tự viết.

Trang này tính cả dữ liệu mô phỏng. Chủ quán chỉ thấy nhận xét của quán mình và không thấy tên khách hay mã đơn.

## Chuẩn bị demo

Chạy trong `src/backend/`. Thay email bằng tài khoản chủ quán có món đang bán.

```bash
alembic upgrade head
python -m scripts.seed_review_demo --vendor <email-chu-quan>
```

Script tạo 8 khách, 24 đơn hoàn tất và 24 đánh giá có cờ mô phỏng. Chạy lại sẽ thay bộ cũ. Gỡ bằng `python -m scripts.seed_review_demo --reset`.

Với dữ liệu đã có từ trước, chạy `python -m scripts.analyze_reviews` để Superset có số liệu của mọi quán.

### Kịch bản 3 phút

1. Đăng nhập chủ quán, mở **Phân tích đánh giá**. Điểm trung bình 3,29/5 chưa cho biết quán cần sửa gì.
2. Xem **Việc nên làm**: giao hàng bị chê 6/7 lượt nhắc, đóng gói 3/4 lượt. Hương vị được khen 11/13 lượt, nên quán không cần đổi công thức.
3. Bấm cột **Giao hàng** để xem các nhận xét làm bằng chứng.
4. Đăng nhập khách có đơn hoàn tất, gửi nhận xét "Giao nhanh, đồ ăn còn nóng". Tải lại trang chủ quán để thấy số liệu đổi.
5. Mở Superset, xem hai biểu đồ **Khía cạnh khách khen và chê** và **Vấn đề cần cải thiện theo quán**.

## Độ chính xác

```bash
python -m scripts.evaluate_reviews --errors
python -m scripts.evaluate_reviews --gemini
```

Kết quả ngày 16/12/2026 trên [40 nhận xét](../src/backend/scripts/review_labels.json):

| Cách đọc | Đúng cảm xúc chung | Precision | Recall | F1 khía cạnh |
| --- | ---: | ---: | ---: | ---: |
| Từ điển | 100% | 93,3% | 90,3% | 91,8% |
| Gemini | Chưa đo | Chưa đo | Chưa đo | Chưa đo |

Nhãn do công cụ AI đề xuất và chưa được thành viên nhóm kiểm tra. Một số câu cũng được dùng khi chỉnh từ điển, nên kết quả có thể cao hơn thực tế. Cần hai người gán nhãn độc lập trên câu mới trước khi đưa số này vào báo cáo.

Từ điển còn sai với câu mỉa mai ("chờ 2 tiếng thì cái gì chẳng ngon"), câu nói gián tiếp ("đặt 11h mà 1h mới tới") và từ nhiều nghĩa ("rau sống sạch").

## API

Ba API yêu cầu tài khoản chủ quán đã có quán. Xem [hợp đồng API](API_CONTRACT.md#phân-tích-đánh-giá-cho-chủ-quán).
