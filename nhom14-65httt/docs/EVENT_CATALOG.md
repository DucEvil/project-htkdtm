# Từ điển sự kiện Vị Việt

Tài liệu mô tả các sự kiện được lưu trong `interaction_events` và API tiếp nhận
`POST /api/v1/tracking/events`. Đây là hợp đồng hiện có của backend; OpenAPI
được FastAPI tạo tại `/openapi.json` và giao diện tương tác tại `/docs`. Xem
thêm [hợp đồng API](API_CONTRACT.md#ghi-nhận-sự-kiện-tương-tác--f108) và
[từ điển dữ liệu](TU_DIEN_DU_LIEU.md#15-interaction_events--sự-kiện-tương-tác).

## Định danh và quyền gửi

- Chỉ tài khoản `customer` đã đăng nhập bằng access token được gửi sự kiện.
- `event_id` là UUID v4 do client sinh cho từng sự kiện và là khóa chống ghi
  trùng. Gửi lại phải giữ nguyên ID và toàn bộ nội dung sự kiện.
- `session_id` là UUID v4 do client sinh để nhóm sự kiện cùng phiên. Client
  nên giữ ID trong phạm vi phiên của mình và gửi cùng ID cho mọi sự kiện của
  phiên đó.
- `request_id` là UUID của một yêu cầu gợi ý do backend tạo. Với sự kiện có
  request, backend xác minh request thuộc đúng customer và `session_id`.
- `user_id`, `received_at` và `is_simulated` do server xác định; client không
  được gửi các trường này.

Hiện chưa có bảng Session hay endpoint mở/đóng phiên riêng. `session_start` và
`session_end` là sự kiện tương quan trong `interaction_events`; backend không
ép mỗi phiên chỉ có một cặp bắt đầu/kết thúc, không từ chối sự kiện chỉ vì đã
có `session_end`, và không tự đóng phiên. Vì vậy dữ liệu phiên là dữ liệu sự
kiện để phân tích, không phải trạng thái phiên đăng nhập hoặc phiên nghiệp vụ
được lưu phía server.

## Danh mục sự kiện

Mọi sự kiện có `event_id`, `session_id`, `event_type` và `occurred_at`.
`occurred_at` phải là timestamp ISO 8601 có múi giờ; backend chuẩn hóa thời
điểm lưu sang UTC. Trường `value` chỉ dùng cho `feedback`.

| `event_type` | Ý nghĩa | `request_id` | `menu_item_id` | `value` |
| :--- | :--- | :--- | :--- | :--- |
| `session_start` | Client ghi nhận bắt đầu một phiên | Không | Không | Không |
| `session_end` | Client ghi nhận kết thúc một phiên | Không | Không | Không |
| `impression` | Món trong danh sách gợi ý thực sự được hiển thị | Bắt buộc | Bắt buộc | Không |
| `click` | Khách nhấp vào món trong danh sách gợi ý | Bắt buộc | Bắt buộc | Không |
| `feedback` | Khách phản hồi mức phù hợp của món gợi ý | Bắt buộc | Bắt buộc | `0` hoặc `1` |
| `add_to_cart` | Khách thêm món vào giỏ; có thể không xuất phát từ gợi ý | Tùy chọn | Bắt buộc | Không |

`feedback=0` nghĩa là không phù hợp; `feedback=1` nghĩa là phù hợp. Feedback
gợi ý khác với đánh giá món sau mua (`Review`): feedback không cần đơn hoàn
tất và không phải điểm sao.

Ví dụ batch hợp lệ:

```json
{
  "events": [
    {
      "event_id": "9e54e6a0-66c6-45ba-b532-d257bf87e004",
      "session_id": "45d20d74-fb7c-45d9-840d-3a29e3b24451",
      "event_type": "impression",
      "request_id": "b5ee0e38-b818-4fa8-9871-5e56fa42d685",
      "menu_item_id": 1,
      "occurred_at": "2026-11-27T10:00:00+07:00"
    }
  ]
}
```

Batch nhận từ 1 đến 100 sự kiện. Mỗi object từ chối trường ngoài schema; ID món
là số nguyên dương, không nhận Boolean hoặc chuỗi số.

## Quy tắc tiếp nhận và chống ghi trùng

1. `impression`, `click` và `feedback` phải trỏ tới món thuộc đúng
   `RecommendationImpression` của `request_id`. Request phải thuộc customer
   đang gửi và đúng `session_id`.
2. Sự kiện mới chỉ được nhận khi `occurred_at` nằm trong khoảng 24 giờ trước
   đến 5 phút sau thời điểm server nhận request.
3. `impression` đầu tiên cập nhật `RecommendationImpression.displayed_at` theo
   `occurred_at`. Chỉ tạo một dòng gợi ý chưa được tính là đã hiển thị.
4. `click` và `feedback` chỉ được nhận nếu món đã có `displayed_at`, và thời
   điểm sự kiện không sớm hơn mốc hiển thị. Nếu cùng batch, sự kiện hiển thị
   phải đứng trước click/feedback tương ứng.
5. `add_to_cart` không cần `request_id` nhưng `menu_item_id` phải tồn tại.
6. Sự kiện phiên không cần request hoặc món. Hiện không xác thực thứ tự/cặp
   `session_start`–`session_end`.
7. Cùng `event_id` và cùng nội dung được tính là duplicate, kể cả khi gửi lại
   sau cửa sổ thời gian. Cùng ID nhưng khác customer hoặc khác
   `session_id`/loại/request/món/value/`occurred_at` trả `409 EVENT_ID_CONFLICT`.
8. Cả batch và cập nhật `displayed_at` nằm trong một transaction. Lỗi ở bất kỳ
   sự kiện mới nào sẽ rollback toàn bộ batch.

Response thành công `200`:

```json
{"accepted": 1, "duplicates": 0}
```

`accepted` là số sự kiện mới đã ghi; `duplicates` là số lần lặp cùng nội dung.
Nếu batch có một event ID lặp nguyên nội dung nhiều lần, chỉ lần đầu được ghi
và các lần còn lại được đếm là duplicate.

| HTTP | Mã lỗi | Ý nghĩa |
| :--- | :--- | :--- |
| 401 | `UNAUTHENTICATED` | Thiếu hoặc access token không hợp lệ |
| 403 | `FORBIDDEN` | Người dùng không có vai trò customer |
| 404 | `NOT_FOUND` | Request sai chủ sở hữu/phiên, món không tồn tại hoặc không thuộc request |
| 400 | `EVENT_TIME_INVALID` | Thời điểm của sự kiện mới ngoài cửa sổ tiếp nhận |
| 409 | `IMPRESSION_NOT_DISPLAYED` | Click/feedback trước khi món được ghi nhận hiển thị |
| 409 | `EVENT_ID_CONFLICT` | Event ID đã gắn với nội dung khác hoặc có xung đột ghi |
| 422 | `VALIDATION_ERROR` | Batch rỗng/quá lớn, UUID/kiểu/ngữ cảnh/trường không hợp lệ |

## Trường dữ liệu phục vụ phân tích

Mỗi dòng `InteractionEvent` lưu `event_id`, `user_id`, `session_id`,
`event_type`, `request_id`, `menu_item_id`, `value`, `occurred_at`,
`received_at` và `is_simulated`. `event_id` là khóa chính; các khóa ngoại và
CHECK trong migration bảo vệ request, chủ sở hữu, phiên và ngữ cảnh món ở mức
cơ sở dữ liệu. Service API bổ sung kiểm tra quyền, thời gian, hiển thị và
idempotency.

Các nguồn có thể dùng cho phân tích sau này:

- `RecommendationRequest`: user, session, phiên bản thuật toán và thời điểm
  tạo request.
- `RecommendationImpression`: món/thứ hạng trong request và thời điểm hiển
  thị thực tế (`displayed_at` khác NULL).
- `InteractionEvent`: tương tác gắn với phiên, món và request theo quy tắc
  phía trên.
- `Order`/`OrderItem`: giao dịch và snapshot món. Không có FK trực tiếp từ
  Order tới request hoặc event; quy thuộc click–đơn phải được tính ở ETL theo
  cùng món/phiên và cửa sổ thời gian đã thống nhất, không suy ra từ một liên
  kết DB trực tiếp.

Để tính CTR, đếm impression thực sự hiển thị có ít nhất một click; không lấy
tổng dòng click làm số impression. Khi tạo fact/session cho BI, khử trùng theo
`event_id`, loại hoặc báo riêng dữ liệu `is_simulated=true`, và chỉ đưa các
trường tối thiểu cần thiết. `user_id` là định danh nội bộ, cần được ẩn danh
trong chiều người dùng; không đưa địa chỉ giao hàng hay vị trí chính xác của
khách vào dashboard công khai.

Backend hiện cung cấp API ghi nhận và các bảng OLTP nêu trên; API sinh gợi ý,
client tracking, ETL, bảng fact và dashboard BI chưa được triển khai. Không
diễn giải các quy tắc phân tích dự kiến thành số liệu hoặc tính năng đang chạy.
