# Hợp đồng API Vị Việt

Tài liệu hiện mô tả auth F.8 và các API quán, thực đơn, tìm kiếm, đơn COD, đánh giá, khẩu vị, tracking trong F.10. OpenAPI tại `http://localhost:8000/docs` phản ánh request/response đang chạy.

Frontend đã có types và tám hàm gọi GET công khai cho quán, thực đơn, danh mục, tìm kiếm ở F.11.1; xem [bảng hàm API frontend](../src/frontend/README.md#api-công-khai-đã-chuẩn-bị--f111). Chúng dùng chung API client auth nhưng đặt `authenticated: false`; màn hình nghiệp vụ sẽ được nối ở F.12.

F.11.2 bổ sung bảy hàm API frontend khẩu vị, đơn COD và đánh giá theo các endpoint backend bên dưới; xem [API khách hàng frontend](../src/frontend/README.md#api-nghiệp-vụ-khách-hàng-đã-chuẩn-bị--f112). Chúng yêu cầu phiên đăng nhập; payload/key của đơn giữ nguyên khi thử lại. Khẩu vị, checkout, đơn và đánh giá đã nối giao diện ở F.12.1/F.12.5–F.12.7.

F.11.3 bổ sung 15 hàm API frontend cho hồ sơ quán, thực đơn và xử lý đơn vendor; xem [API chủ quán frontend](../src/frontend/README.md#api-chủ-quán-đã-chuẩn-bị--f113). Quán được backend xác định từ membership; DELETE món chỉ ngừng bán và trả 204. F.12.8–F.12.9 có giao diện hồ sơ/thực đơn vendor; xử lý đơn vendor chưa có UI.

Giao diện quản trị có duyệt và tạm ngừng quán, quản lý danh mục, tài khoản và kiểm tra chất lượng dữ liệu. Backend kiểm tra quyền quản trị cho các API này.

## Quy ước chung

Nghiệp vụ đơn hàng dùng state machine E.2 và API COD ở F.10.5 bên dưới. Xem [README backend](../src/backend/README.md#chuyển-trạng-thái-và-lịch-sử-đơn) về quyền sở hữu và transaction.

- Base URL local: `http://localhost:8000/api/v1`. Gửi body JSON với `Content-Type: application/json`.
- Endpoint yêu cầu đăng nhập nhận `Authorization: Bearer <access_token>`. Refresh token chỉ gửi trong body `/auth/refresh`, không dùng thay access token.
- ID người dùng là số nguyên; timestamp response dùng ISO 8601. Thời điểm phía ứng dụng dùng UTC; SQLite demo có thể trả timestamp không kèm offset khi đọc lại từ DB.
- Lỗi theo dạng `{"error":{"code":"...","message":"...","details":{}}}`. Với 422, `details` là danh sách trường lỗi; không chứa giá trị input hoặc body mật khẩu. Mọi response có `X-Request-ID`.
- Response đăng nhập/refresh có `Cache-Control: no-store`. Lỗi xác thực 401 có `WWW-Authenticate: Bearer`.

## Liveness và Readiness (không dùng prefix `/api/v1`)

Hai endpoint hạ tầng được mount trực tiếp ở root (`http://localhost:8000`) và gắn tag `health` trong OpenAPI (`/docs`):

| Method | Đường dẫn | Quyền | Phản hồi |
| :--- | :--- | :--- | :--- |
| GET | `/health` | Công khai | HTTP `200`: `{"status": "ok"}` — chỉ kiểm tra FastAPI liveness, không truy vấn database |
| GET | `/ready` | Công khai (không yêu cầu JWT) | HTTP `200`: `{"status": "ready", "database": "ok"}` khi `SELECT 1` thành công; HTTP `503`: `{"status": "not_ready", "database": "unavailable"}` khi kết nối DB thất bại |

Chi tiết hợp đồng `/ready` (đối chiếu `app/main.py` và `app/database.py`):

- Thực thi truy vấn chỉ đọc `SELECT 1` qua `app.database.engine` (không ghi dữ liệu nghiệp vụ).
- Response `503` được trả trực tiếp qua `JSONResponse` (không bọc error envelope nghiệp vụ `{"error": ...}`), đồng thời khai báo ví dụ `503` trong OpenAPI; không bao giờ trả credentials hoặc raw database exception.
- Chỉ xác nhận khả năng kết nối database tại thời điểm gọi; **không** chứng minh schema đã migrate hay toàn bộ business APIs hoạt động.
- Không đồng nhất với Docker healthcheck của service `backend` (Docker healthcheck hiện gọi `GET /health`).
- Vite dev server hiện proxy `/api` và `/health`, chưa cấu hình proxy cho `/ready`. Xem thêm tại [README backend](../src/backend/README.md#liveness-readiness-và-kiểm-thử-infrastructure).

## `POST /auth/register`

Không cần token. Tạo tài khoản và trả UserOut, không tự đăng nhập.

```json
{
  "email": "khach@example.vn",
  "password": "Mat khau demo 123!",
  "full_name": "Nguyễn Văn A",
  "role": "customer"
}
```

| Trường | Bắt buộc | Quy tắc |
| :--- | :--- | :--- |
| `email` | Có | Bỏ khoảng trắng đầu/cuối, chuyển chữ thường, tối đa 254 ký tự; kiểm tra cơ bản dạng `ten@mien.duoi`, không xác minh hộp thư |
| `password` | Có | 8–128 ký tự, không chỉ gồm khoảng trắng; giữ nguyên khoảng trắng đầu/cuối |
| `full_name` | Có | Bỏ khoảng trắng đầu/cuối, dài 1–120 ký tự |
| `role` | Không | Mặc định `customer`; chỉ nhận `customer` hoặc `vendor` |

Các trường ngoài schema bị từ chối 422, bao gồm `is_simulated`, `hashed_password` và thông tin tự cấp quyền. Vai trò `admin` không được tạo qua đăng ký công khai. Đăng ký vendor chưa tạo quán hoặc membership; các bước đó thuộc module quán sau này.

Thành công **201**, body UserOut:

```json
{
  "id": 1,
  "email": "khach@example.vn",
  "full_name": "Nguyễn Văn A",
  "role": "customer",
  "is_simulated": false,
  "created_at": "2026-11-26T10:00:00Z"
}
```

`created_at` trong ví dụ chỉ minh họa định dạng. Response không có mật khẩu hoặc chuỗi băm. Email đã tồn tại sau chuẩn hóa trả **409** `EMAIL_EXISTS`; ràng buộc UNIQUE `uq_users_email` vẫn bảo vệ khi hai yêu cầu đăng ký trùng chạy đồng thời.

Chi tiết vòng đời giao dịch đăng ký (sau Commit 35–36):

- Backend chuẩn hóa email, kiểm tra trước trùng email trong DB rồi mới băm mật khẩu và `INSERT`; khi xảy ra tranh chấp đồng thời trên PostgreSQL, mã lỗi `SQLSTATE 23505` gắn với ràng buộc `uq_users_email` được rollback và ánh xạ trực tiếp thành **409** `EMAIL_EXISTS`.
- Các `IntegrityError` không phải `uq_users_email` (ví dụ vi phạm CHECK `ck_users_role`) không bị ánh xạ nhầm thành `EMAIL_EXISTS`; lỗi `SQLAlchemyError` tổng quát được rollback để khôi phục trạng thái session rồi propagate lên tầng trên (việc chuẩn hóa generic HTTP 500 JSON envelope toàn backend vẫn thuộc hạng mục deferred `AUTH-03`).
- Chỉ sau khi `COMMIT` thành công mới gọi `db.refresh(user)` để đọc lại đối tượng trả về.
- **Giới hạn giao dịch:** rollback dọn trạng thái transaction/session khi gặp lỗi phù hợp; nếu `COMMIT` đã thành công nhưng bước `refresh()` sau đó gặp lỗi thì rollback không hoàn tác tài khoản đã lưu. Nếu mất kết nối ngay trong `COMMIT`, phía server/client có thể chưa xác định được kết quả; không tự động retry đăng ký khi kết quả commit chưa rõ.

## `POST /auth/login`

Không cần token. Body:

```json
{
  "email": "khach@example.vn",
  "password": "Mat khau demo 123!"
}
```

Email chuẩn hóa giống đăng ký; password dài 1–128 ký tự và được kiểm tra nguyên dạng. Không nhận trường thừa. Thành công **200**, TokenResponse:

```json
{
  "access_token": "<JWT access>",
  "refresh_token": "<JWT refresh>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": 1,
    "email": "khach@example.vn",
    "full_name": "Nguyễn Văn A",
    "role": "customer",
    "is_simulated": false,
    "created_at": "2026-11-26T10:00:00Z"
  }
}
```

`expires_in` là số giây sống của access token, lấy từ cấu hình. Email không tồn tại và sai mật khẩu đều trả **401** `INVALID_CREDENTIALS` với cùng thông báo. Email không tồn tại vẫn chạy bước kiểm tra mật khẩu qua hash giả; đây không phải cam kết thời gian phản hồi giống hệt nhau.

Mật khẩu được băm bằng Passlib PBKDF2-SHA256, 600.000 vòng và salt ngẫu nhiên. Không dùng hoặc lưu mật khẩu rõ. Chưa có xác minh email, khôi phục mật khẩu, giới hạn tần suất đăng nhập hoặc chức năng đổi mật khẩu.

## `POST /auth/refresh`

Không cần header Bearer. Body:

```json
{
  "refresh_token": "<JWT refresh>"
}
```

`refresh_token` bắt buộc, dài 1–4096 ký tự; không nhận trường thừa. Thành công **200**, trả TokenResponse với hai token mới và thông tin tài khoản hiện tại. Token access gửi nhầm, token không hợp lệ/hết hạn hoặc tài khoản không còn tồn tại trả **401** `UNAUTHENTICATED`. `service.refresh()` truy vấn lại `User` từ DB với `populate_existing=True` thay vì chỉ dùng trạng thái ORM đang cache trong session, nên tài khoản bị xóa hoặc đổi vai trò (nếu nhìn thấy được trong transaction hiện tại) được phản ánh trực tiếp.

Refresh hiện **không lưu trạng thái ở DB**: cấp token mới chưa thu hồi token cũ; token cũ còn dùng được đến hạn. Chưa có denylist, phát hiện dùng lại, thu hồi từng thiết bị hoặc endpoint logout phía máy chủ. `jti` giúp phân biệt token, chưa được lưu để chống phát lại. Logout phía giao diện sau này chỉ xóa token cục bộ; không được mô tả thành thu hồi phiên trên máy chủ. Khi cần thu hồi từng phiên phải bổ sung lưu trữ phiên/token bằng migration mới và cập nhật contract.

## `GET /auth/me`

Yêu cầu access token hợp lệ. Thành công **200** trả UserOut giống response đăng ký. Token không có, sai loại, sai chữ ký, sai thuật toán, sai issuer/audience, thiếu claim bắt buộc, `jti` rỗng/chỉ gồm khoảng trắng, hết hạn hoặc tài khoản đã bị xóa trả **401** `UNAUTHENTICATED`.

Không tin vai trò nằm trong token: `get_current_user()` đọc lại `User` từ DB với `populate_existing=True` để làm mới trạng thái ORM trong session hiện tại. Thay đổi `User.role` hoặc xóa tài khoản đã commit (và nhìn thấy được trong mức cô lập transaction hiện tại) có hiệu lực ở lần gọi tiếp theo mà không phải chờ token hết hạn. Lưu ý: `populate_existing=True` xử lý làm mới ORM identity map trong session, không vượt qua snapshot của transaction isolation, không loại bỏ hoàn toàn race condition check-then-use, và hiện chưa áp dụng cho `require_vendor_owner()` hay `login()`. Model User hiện chưa có trạng thái khóa tài khoản.

## Hồ sơ cá nhân · `GET /users/me` và `PATCH /users/me`

Cả ba vai trò đều dùng access token của chính mình. GET trả cùng `UserOut` với `GET /auth/me`. PATCH chỉ nhận các trường cần thay đổi. Hai API trả **200** kèm `Cache-Control: no-store` và hồ sơ hiện tại khi thành công.

| Trường | Quy tắc |
|---|---|
| `full_name` | Họ tên từ 1 đến 120 ký tự sau khi bỏ khoảng trắng hai đầu |
| `email` | Email đăng nhập được chuẩn hóa như khi đăng ký, tối đa 254 ký tự và duy nhất |
| `current_password` | Bắt buộc khi đổi email, tối đa 128 ký tự. Chỉ dùng để kiểm tra mật khẩu hiện tại |

Phải gửi ít nhất một trong hai trường `full_name` và `email`. Chỉ đổi tên có thể gửi `{"full_name":"Lê Thu Hà"}`. Đổi email thành công thì lần đăng nhập sau dùng email mới. Hệ thống chưa xác minh quyền sở hữu hộp thư mới.

Nếu mật khẩu sai hoặc thiếu khi đổi email, API trả **403** `INVALID_PASSWORD`. Email trùng trả **409** `EMAIL_EXISTS`. Dữ liệu sai, trường hồ sơ có giá trị null hoặc tự gửi `id`, `role`, `is_simulated` trả **422**. Khi đổi đồng thời họ tên và email, cả hai thay đổi được lưu cùng giao dịch.

## JWT và cấu hình

| Biến | Mặc định | Quy tắc |
| :--- | :--- | :--- |
| `SECRET_KEY` | Placeholder trong `.env.example` | Thay bằng chuỗi ngẫu nhiên; backend từ chối cấp/kiểm tra JWT nếu khóa dưới 32 byte hoặc bắt đầu bằng `changeme` |
| `ALGORITHM` | `HS256` | Chỉ hỗ trợ HS256; cấu hình thuật toán khác không hợp lệ |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 60 | Số nguyên 1–1440 phút |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 7 | Số nguyên 1–30 ngày |

Token có `sub` là ID User dạng chuỗi, `iss=viviet`, `aud=viviet-api`, `iat`, `exp`, `jti` và `token_type=access|refresh`. Không đặt mật khẩu, hash hoặc vai trò trong token. `iat` không được nằm trong tương lai; `exp` phải lớn hơn thời điểm hiện tại và `iat`. Chữ ký được kiểm tra với thuật toán cấu hình cố định, không lấy thuật toán tùy ý từ client.

Quy tắc xác thực claim `jti` (sau Commit 37):

- `jti` là claim bắt buộc và phải có kiểu `str`; chuỗi rỗng (`""`) hoặc chỉ gồm khoảng trắng (`"   "`, `"\t\n"`) đều bị từ chối với **401** `UNAUTHENTICATED` (kèm `WWW-Authenticate: Bearer`) qua cơ chế xử lý lỗi hiện có.
- Token do backend tạo tiếp tục sinh `jti` bằng `str(uuid4())`; tuy nhiên decoder không ép buộc định dạng UUID v4 nhằm giữ tương thích với mọi chuỗi định danh hợp lệ không rỗng.
- Kiểm tra `jti` chỉ xác thực tính hợp lệ của claim, **không** phải cơ chế lưu trữ hay chống phát lại (replay prevention).

Khi SECRET_KEY chưa cấu hình hợp lệ, thao tác cần ký/kiểm tra token trả **503** `AUTH_NOT_CONFIGURED`; `/health` và tài liệu API vẫn chạy. Thay khóa sẽ làm token đã ký bằng khóa cũ không hợp lệ. Hướng dẫn tạo khóa ở [cài đặt](HUONG_DAN_CAI_DAT.md); không đưa khóa vào trình duyệt, Git hoặc log.

## Dependency phân quyền cho các router tiếp theo

| Dependency | Điều kiện | Kết quả |
| :--- | :--- | :--- |
| `get_current_user` | Access token hợp lệ, User còn tồn tại | Đọc lại User từ DB (`populate_existing=True`), lỗi 401 khi không xác thực được |
| `require_role(*roles)` | User có một trong các vai trò cho phép | Trả User, lỗi 403 khi không đủ quyền |
| `require_vendor_owner` | Vai trò vendor và membership trùng `restaurant_id` trên route | Trả ID quán, lỗi 403 nếu sai vai trò/chưa có membership/khác quán |

Admin không tự vượt qua guard sở hữu của vendor. Router admin kiểm tra quyền riêng cho danh sách tài khoản và thao tác đổi vai trò.

## Phạm vi kiểm chứng

- **Auth HTTP API & stale identity map (SQLite tạm):** Toàn bộ bộ kiểm thử HTTP API auth (108 ca sau Commit 38) tiếp tục chạy với FastAPI `TestClient` và SQLite tạm có schema tạo bằng migration `001` (gồm đăng ký, đăng nhập, phân loại lỗi rollback, kiểm tra `jti`, refresh, phân quyền và 5 ca kiểm chứng làm mới `User`/vai trò trên 2 SQLite Sessions độc lập).
- **Registration service trên PostgreSQL 16 thật (Commit 36):** `tests/test_postgresql_auth_registration.py` đã kiểm chứng trực tiếp `app.auth.service.register` trên database tạm PostgreSQL 16 cô lập với 4 kịch bản: đăng ký đồng thời cùng email chuẩn hóa (`SQLSTATE 23505` / `uq_users_email` ánh xạ `EMAIL_EXISTS`), đăng ký đồng thời hai email khác nhau, vi phạm CHECK thật (`SQLSTATE 23514` / `ck_users_role`), và lỗi `DataError` thật (`SQLSTATE 22001`), kèm xác minh rollback và phục hồi cùng `Session`.
- **Frontend (bằng chứng lịch sử F.8):** Đã tích hợp và kiểm tra bằng Playwright/Edge với backend thật trên DB SQLite tạm (đăng ký/đăng nhập, tải lại, route theo vai trò và logout).
- **Giới hạn phạm vi:** Chưa chạy toàn bộ Auth HTTP suite hay browser E2E trên PostgreSQL 16 thật.

Frontend lưu hai token dưới khóa `viviet.auth.v1`: `localStorage` khi bật “Ghi nhớ đăng nhập”, `sessionStorage` của tab khi tắt. Refresh giữ nguyên nơi lưu, logout xóa cả hai. Không lưu password hoặc dùng User/role trong storage để cấp quyền. Sau tải lại, frontend gọi `/auth/me`; nếu access hết hạn thì gọi `/auth/refresh` và thử lại request một lần. Refresh bị từ chối xóa phiên; lỗi mạng/5xx cho phép thử lại. Request đồng thời dùng chung một refresh; phản hồi từ phiên trước không khôi phục được phiên sau logout/đổi tài khoản. Các phiên localStorage được đồng bộ giữa tab; sessionStorage theo phiên riêng của tab. Backend vẫn nhận token qua JSON/Bearer, chưa có cookie HttpOnly hoặc thu hồi token phía máy chủ.

Giao diện đăng ký yêu cầu đọc/đồng ý nội dung điều khoản và bảo mật của bản thử nghiệm; đây là điều kiện phía client, API hiện chưa nhận/lưu trường chấp thuận. “Quên mật khẩu?” chỉ mở hướng dẫn hỗ trợ; chưa có endpoint reset mật khẩu hoặc đăng nhập Google. Các lỗi validation được hiển thị tiếng Việt tại trường tương ứng; password/confirm không bị xóa khi gửi lỗi.

## Hồ sơ quán và duyệt quán — F.10.1

Prefix chung vẫn là `/api/v1`. Đây là phần API backend; hồ sơ vendor đã nối ở F.12.8, màn hình duyệt admin chưa có. Endpoint thực đơn và tìm kiếm được mô tả ở F.10.2–F.10.3 bên dưới.

| Method | Đường dẫn | Quyền | Kết quả |
| :--- | :--- | :--- | :--- |
| GET | `/restaurants/` | Công khai | Trang danh sách quán đã duyệt |
| GET | `/restaurants/{restaurant_id}` | Công khai | Hồ sơ quán đã duyệt, hoặc 404 |
| POST | `/vendor/restaurant` | vendor | Tạo quán pending cùng membership, trả 201 |
| GET | `/vendor/restaurant` | vendor | Hồ sơ quán của tài khoản hiện tại |
| PUT | `/vendor/restaurant` | vendor | Thay toàn bộ hồ sơ quán của tài khoản hiện tại |
| GET | `/admin/restaurants` | admin | Trang danh sách quán ở mọi trạng thái |
| PATCH | `/admin/restaurants/{restaurant_id}/approve` | admin | Duyệt/quyết định hoạt động trở lại, trả 200 |
| PATCH | `/admin/restaurants/{restaurant_id}/suspend` | admin | Tạm ngừng và tắt cờ nhận đơn, trả 200 |

### Tạo quán của vendor

Body `POST /vendor/restaurant`:

```json
{
  "name": "Bếp Vị Việt",
  "address": "Hà Nội",
  "latitude": 21.0285,
  "longitude": 105.8542,
  "delivery_radius_km": 5,
  "opens_at": "08:00",
  "closes_at": "22:00"
}
```

`name`, `address`, `latitude`, `longitude` bắt buộc. Tên/địa chỉ trim trước khi kiểm tra, dài 1–160 và 1–500 ký tự. Tọa độ nhận số JSON hữu hạn trong [-90, 90] và [-180, 180], không nhận chuỗi hoặc Boolean. Bán kính trong (0, 50] km, mặc định 5. Giờ phải đúng chuỗi `HH:MM` địa phương Việt Nam, mặc định cả hai `00:00`; không nhận giây hoặc offset.

Server lấy vendor từ access token, tạo Restaurant và RestaurantMembership trong cùng transaction. Quán mới luôn `status=pending`, `accepting_orders=false`, `is_simulated=false`; không nhận các trường tự gán quyền như `user_id`, `restaurant_id`, `status`, `is_simulated` hoặc `accepting_orders` trong body tạo. Mỗi tài khoản tối đa một membership; tạo lần nữa trả 409, không thay liên kết cũ hoặc tạo quán mồ côi khi thất bại.

### Xem/cập nhật hồ sơ của mình

GET/PUT `/vendor/restaurant` suy ra quán từ membership của người đăng nhập, không nhận ID quán từ body/query để đổi mục tiêu. Chưa có membership trả 404. Nhiều tài khoản được liên kết cùng quán có thể cùng quản lý quán đó theo model hiện tại; chưa có API thêm/chuyển membership giữa tài khoản.

PUT là thay toàn bộ hồ sơ: gửi đủ bảy trường trong ví dụ tạo và thêm `accepting_orders` dạng Boolean. Không dùng PATCH hoặc bỏ trường để sửa từng phần.

```json
{
  "name": "Bếp Vị Việt",
  "address": "Hà Nội",
  "latitude": 21.0285,
  "longitude": 105.8542,
  "delivery_radius_km": 5,
  "opens_at": "08:00",
  "closes_at": "22:00",
  "accepting_orders": true
}
```

Chỉ quán approved mới bật nhận đơn được; pending/suspended gửi `true` trả 409 `RESTAURANT_NOT_APPROVED` và không ghi phần hồ sơ còn lại. Vendor vẫn sửa hồ sơ của quán pending/suspended khi gửi `false`. Sửa hồ sơ không tự thay trạng thái duyệt; vendor không được gửi `status` hoặc cờ mô phỏng. Chưa có thao tác xóa quán qua API; sử dụng trạng thái/cờ nhận đơn để quản lý hoạt động, giữ các tham chiếu lịch sử.

### Duyệt/tạm ngừng

Admin PATCH approve/suspend không cần body. Approve đổi trạng thái sang approved và giữ nguyên cờ nhận đơn; không tự bật nhận đơn cho quán mới hoặc quán vừa tạm ngừng. Suspend đổi sang suspended và đặt `accepting_orders=false`. Gọi lặp cùng thao tác trả 200; có thể approve lại quán suspended, sau đó vendor chủ động bật nhận đơn. Quán không tồn tại trả 404. Vai trò admin được đọc lại từ DB như auth; chưa có API tự cấp admin hoặc seed tài khoản quản trị.

Quán pending/suspended không xuất hiện trong danh sách công khai và chi tiết công khai đều trả cùng 404 với quán không tồn tại. Quán approved vẫn xuất hiện khi đóng cửa hoặc tạm tắt nhận đơn; trạng thái giờ/cờ trong response cho biết điều kiện hiện tại.

### Response và phân trang

`RestaurantPublic.reference` chứa `source`, `collected_on` và `hours` với quán chỉ hiển thị thực đơn tham khảo. Quán thông thường trả về `reference=null`. Ví dụ sau minh họa một quán đã duyệt và đang tắt nhận đơn.

```json
{
  "id": 1,
  "name": "Bếp Vị Việt",
  "reference": null,
  "data_notice": null,
  "address": "Hà Nội",
  "latitude": 21.0285,
  "longitude": 105.8542,
  "delivery_radius_km": 5,
  "opens_at": "08:00",
  "closes_at": "22:00",
  "accepting_orders": false,
  "is_open": true,
  "can_receive_orders": false
}
```

`is_open` được tính tại thời điểm request theo `Asia/Ho_Chi_Minh`: gồm giờ mở, không gồm giờ đóng; qua đêm hợp lệ, hai mốc bằng nhau nghĩa là 24 giờ. `can_receive_orders = approved AND accepting_orders AND is_open` chỉ phản ánh điều kiện của quán, chưa kiểm tra vị trí khách, món bán hoặc nguyên liệu cần tránh. Các kiểm tra đặt đơn/lọc khoảng cách được làm ở phần tiếp theo. Hai trường tính toán không phải cột DB.

Response quản lý (`RestaurantDetail`) thêm `status` và `is_simulated`. API công khai không trả membership/tài khoản chủ quán, trạng thái nội bộ hoặc cờ mô phỏng. Giờ response luôn là `HH:MM`.

Hai endpoint danh sách nhận `offset` mặc định 0, trong 0–2147483647; `limit` mặc định 20, trong 1–100. Sắp xếp tăng dần theo ID, response `{"items":[...],"total":3,"offset":0,"limit":20}`; offset vượt số dòng trả danh sách rỗng, total vẫn là tổng số quán phù hợp. Admin còn nhận filter `status=pending|approved|suspended`; công khai luôn lọc approved. ID trên path trong 1–2147483647; tham số sai trả 422.

| HTTP | Mã lỗi | Trường hợp |
| :--- | :--- | :--- |
| 401 | `UNAUTHENTICATED` | Thiếu/sai/hết hạn access token ở endpoint quản lý |
| 403 | `FORBIDDEN` | Vai trò không đúng; admin cũng không dùng endpoint vendor |
| 404 | `NOT_FOUND` | Chưa liên kết quán, quán không tồn tại hoặc không công khai |
| 409 | `RESTAURANT_ALREADY_LINKED` | Vendor đã có membership |
| 409 | `RESTAURANT_NOT_APPROVED` | Bật nhận đơn khi quán chưa approved |
| 422 | `VALIDATION_ERROR` | Trường thiếu/thừa, kiểu/giới hạn/giờ không hợp lệ |

Phần này không đổi schema/revision `001`. Ghi hồ sơ và trạng thái dùng khóa hàng `FOR UPDATE` khi hệ quản trị hỗ trợ; PK membership vẫn bảo vệ liên kết duy nhất. Kiểm thử hiện dùng SQLite tạm và có ca mô phỏng race/lỗi ghi để kiểm tra rollback; chưa xác nhận khóa hàng hoặc cạnh tranh thực tế trên PostgreSQL.

## Thực đơn, món chuẩn và nguyên liệu — F.10.2

Prefix `/api/v1`. Bổ sung 17 thao tác API; danh mục nguyên liệu và các thao tác sửa/xóa món chuẩn cụ thể hóa yêu cầu CRUD của thiết kế, không thêm bảng mới. Frontend F.12.9 có danh sách/tạo/sửa/ngừng bán vendor tại `/vendor/menu`, chọn món chuẩn và nguyên liệu thực tế từ danh mục phân trang; gửi đủ sáu trường khi tạo/sửa. POST chưa có idempotency: UI khóa gửi tiếp khi chưa rõ kết quả và dẫn về danh sách đối chiếu, không tự POST lại. Giao diện quản lý catalog admin chưa có; schema/contract backend không đổi.

Frontend F.12.3 đã nối phần đọc công khai: `/restaurants/:id` gọi chi tiết quán và thực đơn, `/menu-items/:id` gọi chi tiết món và quán tương ứng. Thực đơn client dùng offset tăng 12/limit 13 để dò còn trang sau (API trả mảng không có total). Đọc được khi chưa đăng nhập/vị trí; không suy ra khả năng giao hoặc đặt đơn từ response công khai. Giao diện quản lý vendor/admin vẫn chưa có.

| Method | Đường dẫn | Quyền | Kết quả |
| :--- | :--- | :--- | :--- |
| GET | `/restaurants/{restaurant_id}/menu` | Công khai | Mảng món đang bán của quán approved |
| GET | `/menu-items/{item_id}` | Công khai | Chi tiết món đang bán của quán approved |
| GET | `/canonical-dishes` | Công khai | Trang danh mục món chuẩn để tra cứu/chọn món |
| GET | `/ingredients` | Công khai | Trang danh mục nguyên liệu |
| GET | `/vendor/menu-items` | vendor | Trang thực đơn của mình, gồm cả món ngừng bán |
| GET | `/vendor/menu-items/{item_id}` | vendor | Chi tiết món của mình |
| POST | `/vendor/menu-items` | vendor | Tạo món của mình, trả 201 |
| PUT | `/vendor/menu-items/{item_id}` | vendor | Thay toàn bộ dữ liệu món của mình, trả 200 |
| DELETE | `/vendor/menu-items/{item_id}` | vendor | Ngừng bán, trả 204 không body |
| GET | `/admin/canonical-dishes` | admin | Trang món chuẩn có thông tin nội bộ |
| POST | `/admin/canonical-dishes` | admin | Tạo món chuẩn, trả 201 |
| PUT | `/admin/canonical-dishes/{entry_id}` | admin | Thay toàn bộ món chuẩn, trả 200 |
| DELETE | `/admin/canonical-dishes/{entry_id}` | admin | Xóa mục chưa được dùng, trả 204 |
| GET | `/admin/ingredients` | admin | Trang nguyên liệu có thông tin nội bộ |
| POST | `/admin/ingredients` | admin | Tạo nguyên liệu, trả 201 |
| PUT | `/admin/ingredients/{entry_id}` | admin | Đổi tên nguyên liệu, trả 200 |
| DELETE | `/admin/ingredients/{entry_id}` | admin | Xóa mục chưa được dùng, trả 204 |

### Quản lý món bán

POST/PUT vendor nhận cùng cấu trúc sau:

```json
{
  "canonical_dish_id": 1,
  "name": "Phở bò tái",
  "price": 45000,
  "is_available": true,
  "ingredients_verified": true,
  "ingredient_ids": [1, 2]
}
```

POST bắt buộc `canonical_dish_id`, `name`, `price`; mặc định hai cờ false và `ingredient_ids=[]`. PUT yêu cầu đủ sáu trường; danh sách nguyên liệu thay toàn bộ liên kết trong cùng transaction với tên/giá/cờ. Danh sách có thể rỗng nếu `ingredients_verified=false`; `true` bắt buộc khai báo ít nhất một nguyên liệu thực tế. Cờ này là xác nhận của vendor, không bảo đảm an toàn thực phẩm hoặc thay thế kiểm tra nguyên liệu cần tránh.

Tên trim dài 1–180. Giá là số nguyên JSON trong 1–10.000.000 VNĐ; không nhận chuỗi, số thập phân hoặc Boolean. Các ID body là số nguyên JSON trong 1–2147483647; `ingredient_ids` tối đa 100 ID khác nhau. Cờ nhận đúng Boolean JSON. Món chuẩn hoặc nguyên liệu không tồn tại trả 404 và không lưu dở dang. Mọi body ghi đều cấm trường thừa, gồm `restaurant_id`, `user_id`, `id`, `is_simulated`.

Server lấy quán từ membership của vendor; không cho chọn quán đích. Vendor chưa có membership trả 404. Món ngoài quán của mình và món không tồn tại cùng trả 404; admin không được dùng API vendor. Nhiều vendor cùng membership quán có thể quản lý chung. Chủ quán pending/suspended vẫn chuẩn bị thực đơn nhưng món chưa được công khai.

DELETE vendor chỉ đặt `is_available=false`, giữ ID, nguyên liệu, dữ liệu đơn hàng/đánh giá/tracking. Gọi lặp trả 204; GET vendor vẫn xem được, PUT có thể bật bán lại. Không có API xóa vĩnh viễn MenuItem. Thay tên/giá không sửa snapshot của đơn đã có.

### Quản lý danh mục

POST món chuẩn nhận ví dụ sau; PUT yêu cầu đủ cả bảy trường (kể cả `source_id` với giá trị null nếu không có):

```json
{
  "name": "Phở bò",
  "region": "Bắc",
  "method": "nước",
  "spice_level": 0,
  "ingredients": ["bò", "bánh phở"],
  "labels": ["Truyền thống"],
  "source_id": null
}
```

`name`, `region`, `method` bắt buộc khi POST; bốn trường còn lại mặc định lần lượt 0, [], [], null. Tên trim 1–180; vùng/cách chế biến trim 1–40; mức cay số nguyên 0–3. `source_id` tùy chọn, khi có trim 1–120. Tên và source_id có UNIQUE riêng; tên giữ hoa/thường theo model hiện có, không tự gộp các tên gần giống. Cho phép nhiều dòng có source_id null.

`ingredients`/`labels` là mảng tối đa 100 chuỗi; từng chuỗi trim 1–100 ký tự, loại trùng không phân biệt hoa/thường. Nguyên liệu chuyển chữ thường, nhãn giữ cách viết đầu tiên sau trim. Đây là đặc trưng dùng chung; nguyên liệu thực tế của món bán lấy từ `ingredient_ids`, không suy ra từ JSON món chuẩn.

POST/PUT nguyên liệu chỉ nhận `{"name":"hành"}`; trim/chuyển chữ thường, dài 1–100, tên duy nhất. Các mục tạo mới luôn `is_simulated=false`; API không cho sửa cờ mô phỏng. Sửa catalog có hiệu lực ở lần đọc món tiếp theo; không sửa snapshot giao dịch.

DELETE catalog xóa vật lý mục chưa được tham chiếu. Món chuẩn có bất kỳ MenuItem nào, hoặc nguyên liệu còn trong MenuItemIngredient, trả 409 `CATALOG_IN_USE`, kể cả món đã ngừng bán. Mục không tồn tại trả 404. Không tự xóa các liên kết để vượt qua ràng buộc tham chiếu.

### Response và phạm vi công khai

MenuItem công khai trả `id`, `restaurant_id`, `restaurant_name`, `canonical_dish_id`, `name`, `price`, `image_url`, `is_available`, `ingredients_verified`, đối tượng `canonical_dish` và mảng `ingredients` thực tế. `canonical_dish` gồm id/name/region/method/spice_level/ingredients/labels; mỗi nguyên liệu thực tế chỉ gồm id/name, sắp xếp theo ID. Response vendor thêm `is_simulated` của món bán. Response catalog admin thêm `is_simulated` và `source_id` của món chuẩn; catalog công khai và mọi catalog lồng trong MenuItem không trả các trường nội bộ đó.

Ảnh món: POST/PUT vendor nhận thêm `image_url` tùy chọn, tối đa 2.048 ký tự; chỉ URL HTTPS không chứa thông tin đăng nhập, không dùng cổng khác 443. Chuỗi trắng/rỗng hoặc null xóa ảnh; PUT bỏ qua trường này giữ ảnh cũ để tương thích client trước. Backend chỉ lưu URL, không tải ảnh hoặc kiểm chứng nội dung/quyền sử dụng. Trình duyệt tải trực tiếp từ nơi lưu trữ bên ngoài; ảnh lỗi không chặn thực đơn/đặt hàng. Chưa có upload file. Cần migration `002` trước khi chạy phiên bản có ảnh.

Response quán/món công khai và kết quả tìm kiếm có thêm `data_notice: string | null`: thông báo khi bản ghi mô phỏng, null khi không có thông báo. Không công khai tài khoản chủ quán hoặc mật khẩu. Giao diện hiển thị thông báo và không tạo liên kết chỉ đường từ tọa độ thử nghiệm. Đơn mới kế thừa cờ is_simulated khi tài khoản/quán/món thuộc bộ thử; cờ này vẫn chỉ lưu nội bộ.

Ngoại lệ ảnh đóng gói: `image_url` còn nhận chính xác `/images/dishes/{group}-illustration.jpg` với group thuộc rice, bun, snacks, fish, hotpot, korean, drinks, ricepaper. Frontend phục vụ 8 file này từ public/, gắn nhãn ảnh minh họa AI. Không nhận đường dẫn tương đối khác, protocol-relative URL, query/path traversal hoặc tệp local tùy ý. Không cần migration mới; đây là bổ sung validation trên trường ảnh hiện có.

Ảnh thử Wikimedia đã được gỡ và các món tương ứng đã khôi phục ảnh AI. Các đường dẫn local ngoài danh sách 8 ảnh AI vẫn bị từ chối.

### Tải ảnh món lên Cloudinary

Hai endpoint yêu cầu access token vai trò `vendor` và tài khoản đã có membership quán. Không nhận restaurant_id từ client; thư mục ảnh luôn theo quán của tài khoản hiện tại. Không có token trả 401, customer/admin trả 403, vendor chưa có quán trả 404.

- GET `/api/v1/vendor/menu-images/config`: trả `{"configured":true,"max_bytes":5242880,"content_types":["image/jpeg","image/png","image/webp"]}`. Chỉ cho biết cấu hình có đủ, không kiểm tra khóa thực với provider và không trả khóa.
- POST `/api/v1/vendor/menu-images`: body là bytes file trực tiếp, header `Content-Type` là một trong ba MIME trên (không phải JSON/multipart); backend chuẩn hóa media type bằng cách bỏ phần tham số sau dấu `;`, loại khoảng trắng ở biên và chuyển về chữ thường trước khi đối chiếu whitelist. Tối đa 5 MB; backend xác minh định dạng theo nội dung, giải mã ảnh, giới hạn 20 triệu điểm ảnh và không nhận ảnh nhiều khung. SDK ký upload bằng khóa riêng phía backend; `overwrite=false`, public_id ngẫu nhiên `viviet/restaurants/{id}/menu/{uuid}`.
- Thành công 201, `Cache-Control: no-store`, body `{"image_url":"https://res.cloudinary.com/<cloud>/image/upload/...","public_id":"viviet/restaurants/1/menu/..."}`. Chỉ nhận URL HTTPS từ cloud đã cấu hình. Chưa ghi vào món tại bước này: client gửi image_url trong POST/PUT thực đơn sau khi upload thành công.
- Chưa cấu hình trả 503 `IMAGE_UPLOAD_NOT_CONFIGURED`; file rỗng/quá dung lượng trả 413 `IMAGE_SIZE_INVALID`; MIME không hỗ trợ trả 415 `IMAGE_TYPE_INVALID`; nội dung ảnh sai/hỏng/quá kích thước trả 422 `IMAGE_CONTENT_INVALID`; lỗi provider/response không hợp lệ trả 502 `IMAGE_UPLOAD_FAILED`. Không đưa chi tiết lỗi chứa khóa ra response.

Ba biến cấu hình: `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` trong `.env` backend. Không cần unsigned upload preset và không đưa secret vào frontend. Khởi động lại backend khi đổi cấu hình. Khi chưa bật upload, giữ ảnh cũ hoặc dùng URL HTTPS theo validation hiện có. Không thêm cột DB/migration; public_id hiện chỉ có trong kết quả upload. Bỏ ảnh/thay ảnh trên món không xóa file Cloudinary; upload rồi hủy biểu mẫu có thể tạo file dư, quản lý qua Media Library. Chưa có API dọn ảnh dư.

Món công khai phải đang bán và quán approved. Món ngừng bán, quán pending/suspended và ID không tồn tại đều trả 404 ở chi tiết. Menu quán chưa công khai/không tồn tại trả 404; quán approved không còn món trả []. Quán approved đóng cửa hoặc tắt nhận đơn vẫn cho đọc món đang bán; API này chưa kiểm tra khoảng cách, vị trí, khẩu vị hoặc điều kiện đặt đơn.

Mọi danh sách nhận `offset=0` trong 0–2147483647, `limit=20` trong 1–100; sắp xếp tăng theo ID. Menu quán công khai trả **mảng** theo thiết kế; các danh sách catalog/vendor/admin trả `{"items":[...],"total":3,"offset":0,"limit":20}`. Offset vượt dữ liệu trả mảng rỗng nhưng total giữ tổng số mục phù hợp. ID path trong 1–2147483647.

| HTTP | Mã lỗi | Trường hợp |
| :--- | :--- | :--- |
| 401 | `UNAUTHENTICATED` | Thiếu/sai/hết hạn access token ở API quản lý |
| 403 | `FORBIDDEN` | Sai vai trò |
| 404 | `NOT_FOUND` | Không có membership, món/danh mục không tồn tại, món ngoài quyền hoặc chưa công khai |
| 409 | `DISH_NAME_EXISTS` | Trùng tên món chuẩn |
| 409 | `DISH_SOURCE_EXISTS` | Trùng mã nguồn món chuẩn |
| 409 | `INGREDIENT_EXISTS` | Trùng tên nguyên liệu đã chuẩn hóa |
| 409 | `CATALOG_IN_USE` | Danh mục còn được món bán tham chiếu |
| 422 | `VALIDATION_ERROR` | Thiếu/thừa trường, sai kiểu/giới hạn, lặp ID hoặc xác nhận khi chưa có nguyên liệu |

Không thay schema/revision `001`. Ghi món và liên kết nguyên liệu cùng transaction, rollback khi lỗi SQLAlchemy; khóa các hàng liên quan khi DB hỗ trợ. Kiểm thử chạy production app trên SQLite tạm được tạo bằng migration; chưa kiểm chứng PostgreSQL thực tế hoặc khóa hàng cạnh tranh. Tìm kiếm, đơn hàng, đánh giá và tracking được mô tả ở các mục F.10.3/F.10.5/F.10.6/F.10.8 riêng.

## Tìm kiếm món và quán — F.10.3

Hai endpoint công khai, không yêu cầu token:

| Method | Đường dẫn | Kết quả |
| :--- | :--- | :--- |
| GET | `/api/v1/search/dishes` | `DishSearchPage`: món đang bán của quán approved trong phạm vi |
| GET | `/api/v1/search/restaurants` | `RestaurantSearchPage`: quán approved trong phạm vi |

Hai endpoint nhận cùng query:

| Tham số | Bắt buộc | Quy tắc |
| :--- | :--- | :--- |
| `lat` | Có | Vĩ độ khách, số hữu hạn trong [-90, 90] |
| `lng` | Có | Kinh độ khách, số hữu hạn trong [-180, 180] |
| `radius` | Không | Bán kính km trong (0, 50], mặc định 5 |
| `q` | Không | Mặc định chuỗi rỗng; gộp khoảng trắng, tối đa 180 ký tự sau chuẩn hóa khoảng trắng |
| `offset` | Không | Số nguyên trong 0–2147483647, mặc định 0 |
| `limit` | Không | Số nguyên trong 1–100, mặc định 20 |

Thiếu tọa độ, NaN/Infinity, giá trị sai kiểu/giới hạn hoặc tham số ngoài schema trả 422 `VALIDATION_ERROR` theo envelope chung. Không tự dùng tọa độ mặc định ở Hà Nội khi client chưa chọn vị trí. Request không lưu vị trí vào hồ sơ người dùng và không có hành vi geocode địa chỉ.

Ví dụ:

```http
GET /api/v1/search/dishes?q=pho%20bo&lat=21.0285&lng=105.8542&radius=5&offset=0&limit=20
GET /api/v1/search/restaurants?q=ha%20noi&lat=21.0285&lng=105.8542
```

### Từ khóa và điều kiện lọc

- Tìm không phân biệt hoa/thường hoặc dấu tiếng Việt, gồm `đ`/`d` và chuỗi Unicode dựng sẵn/tổ hợp. Mỗi từ trong q phải xuất hiện dưới dạng chuỗi con trong các trường được tìm; thứ tự các từ không bắt buộc. q rỗng/toàn khoảng trắng trả kết quả gần vị trí khách.
- Tìm món đối chiếu **tên món bán, tên món chuẩn và tên quán**; tìm quán đối chiếu **tên quán và địa chỉ**. Không tìm trong thành phần nguyên liệu/nhãn, source_id hoặc tài khoản chủ quán. `%`, `_`, dấu nháy được tìm như ký tự bình thường, không là wildcard/cú pháp SQL.
- Quán phải approved. Món còn phải `is_available=true`; không gộp các MenuItem cùng món chuẩn, vì mỗi món bán có quán/giá riêng. Tìm quán có thể trả quán chưa có món đang bán.
- Khoảng cách đường chim bay dùng Haversine, bán kính Trái Đất quy ước 6371,0088 km. Kết quả phải có `distance_km <= radius` **và** `distance_km <= delivery_radius_km` của quán. Hai biên đều được tính; lọc/sắp xếp dùng số chưa làm tròn. Đây không phải khoảng cách đường bộ hoặc thời gian giao dự kiến.
- Quán approved đang đóng cửa/tắt nhận đơn vẫn xuất hiện kèm `is_open`, `accepting_orders`, `can_receive_orders` như API hồ sơ. Tìm kiếm là luồng khám phá; chưa cá nhân hóa theo khẩu vị, lọc nguyên liệu cần tránh hoặc bảo đảm đặt đơn thành công. `ingredients_verified` là khai báo của vendor, không phải chứng nhận an toàn.

### Response và phân trang

Cả hai trả `{"items":[...],"total":3,"offset":0,"limit":20}`. Lọc đủ điều kiện và sắp theo khoảng cách tăng dần trước khi phân trang; nếu cùng khoảng cách thì theo ID món bán/quán tăng dần. `total` là tổng sau lọc, không phải số mục trên trang. Không có kết quả hoặc offset vượt tổng trả 200 với items rỗng; total vẫn phản ánh toàn bộ kết quả phù hợp.

`RestaurantSearchResult` gồm toàn bộ `RestaurantPublic` ở F.10.1 và thêm `distance_km`. Giờ mở, trạng thái nhận đơn được tính tại cùng một thời điểm cho toàn trang theo giờ Việt Nam. `can_receive_orders` vẫn chỉ phản ánh trạng thái quán; chưa chứng minh có món/khả năng tạo đơn.

`DishSearchResult` gồm toàn bộ `MenuItemPublic` ở F.10.2 và thêm `distance_km`, `restaurant` là `RestaurantPublic` của quán bán. ID của kết quả là ID MenuItem dùng cho trang chi tiết/giỏ hàng sau này. `canonical_dish` là đặc trưng dùng chung, `ingredients` là nguyên liệu thực tế của MenuItem; không trộn hai nguồn. Không trả membership, source_id, cờ mô phỏng hoặc dữ liệu tài khoản trong kết quả hay các đối tượng lồng.

### Phạm vi triển khai

SQL lọc quán approved/món available và hộp tọa độ bao quanh bán kính; Python kiểm tra Haversine chính xác, chuẩn hóa chữ Unicode và sắp xếp/phân trang. Hộp tọa độ xử lý kinh tuyến 180° và vùng cực để không loại nhầm ứng viên hợp lệ. Nguyên liệu chỉ nạp theo lô cho trang món trả về, tránh truy vấn riêng từng món.

Cách triển khai phù hợp tập dữ liệu MVP quanh trường; vẫn phải đọc toàn bộ ứng viên trong hộp tọa độ để tính đúng total/thứ tự, chưa có chỉ mục tìm kiếm không dấu hoặc chỉ mục không gian. Không cắt ngầm số ứng viên và không công bố cam kết hiệu năng cho dữ liệu lớn. Khi mở rộng cần đo tải và đưa tìm chữ/khoảng cách vào cơ chế chỉ mục thích hợp. Không cần extension DB, đổi model/migration hoặc thêm thư viện ở phần này. Frontend `/search` nhận tọa độ từ định vị, nhập tay, chọn ghim hoặc tra Photon. Từ khóa tra địa chỉ chỉ gửi tới Photon khi người dùng bấm tìm. API search của Vị Việt nhận tọa độ của điểm đã chọn và từ khóa tìm món hoặc quán.

## Đơn COD và chống gửi lặp — F.10.5

Prefix `/api/v1`, tất cả endpoint yêu cầu access token đúng vai trò. Admin không thay thế customer/vendor. COD là thanh toán khi nhận hàng; chưa có thanh toán trực tuyến hoặc cột trạng thái thanh toán riêng.

| Method | Đường dẫn | Vai trò | Kết quả |
| :--- | :--- | :--- | :--- |
| POST | `/orders/` | customer | OrderDetail 201 khi tạo, 200 khi gửi lại hợp lệ |
| GET | `/orders/` | customer | Mảng đơn của mình |
| GET | `/orders/{order_id}` | customer | Chi tiết đơn của mình |
| PATCH | `/orders/{order_id}/cancel` | customer | Hủy đơn pending, trả OrderDetail |
| GET | `/vendor/orders` | vendor | Mảng đơn của quán từ membership |
| GET | `/vendor/orders/{order_id}` | vendor | Chi tiết đơn của quán |
| PATCH | `/vendor/orders/{order_id}/confirm` | vendor | pending → confirmed |
| PATCH | `/vendor/orders/{order_id}/reject` | vendor | pending → rejected; body reason bắt buộc |
| PATCH | `/vendor/orders/{order_id}/preparing` | vendor | confirmed → preparing |
| PATCH | `/vendor/orders/{order_id}/delivering` | vendor | preparing → delivering |
| PATCH | `/vendor/orders/{order_id}/complete` | vendor | delivering → completed |

### Tạo đơn

```json
{
  "restaurant_id": 1,
  "items": [{"menu_item_id": 1, "quantity": 2, "expected_price": 40000}],
  "delivery_address": "Số 1 Hà Nội",
  "latitude": 21,
  "longitude": 105,
  "session_id": "59738c0b-55c7-4423-b530-9fcabda63168",
  "idempotency_key": "f03f7b22-54eb-4c08-9438-ba829b874da8"
}
```

Tất cả trường trong ví dụ bắt buộc. Mỗi lần đặt mới client sinh UUID v4 mới; retry giữ nguyên session_id, key và payload. Items có 1–100 dòng không trùng menu_item_id; quantity nguyên JSON 1–99, expected_price nguyên JSON 1–10.000.000 VNĐ. ID body nguyên JSON 1–2147483647; không nhận Boolean/chuỗi thay số nguyên. Địa chỉ trim dài 5–500; tọa độ số JSON hữu hạn đúng phạm vi vĩ độ/kinh độ. Body tạo/từ chối và từng dòng món cấm trường thừa; không nhận user_id, total, status, snapshot hoặc is_simulated từ client.

Quán phải approved, đang mở theo giờ Việt Nam và bật accepting_orders. Khoảng cách Haversine từ tọa độ giao đến quán phải ≤ delivery_radius_km; không áp bán kính tìm kiếm của khách khi đặt. Mọi món phải thuộc cùng quán, đang bán và giá hiện tại bằng expected_price. Backend lấy tên/giá từ MenuItem, lưu snapshot, tính tổng quantity × giá và ghi lịch sử pending cùng transaction. Không tự sửa giá khách đang xem hoặc ghi đơn dở dang khi một dòng không hợp lệ. Khách có thể tra địa chỉ trên giao diện và phải xác nhận đúng điểm giao. API không tự đối chiếu nội dung địa chỉ với tọa độ. Không có phí giao/thuế riêng trong bản mẫu.

### Idempotency

UNIQUE idempotency_key toàn hệ thống. Cùng khách, cùng nội dung trong vòng **dưới 24 giờ** kể từ tạo trả 200 với đơn đã có và trạng thái hiện tại; không tạo dòng món/lịch sử mới, không kiểm tra lại giá/khả dụng hiện tại. Hash payload gồm restaurant_id, items, địa chỉ đã trim, tọa độ và session_id; thứ tự các dòng món không ảnh hưởng. Giá kỳ vọng/số lượng/địa chỉ/session thay đổi là nội dung khác. Tọa độ -0 và 0 được coi như nhau.

Key của khách khác hoặc payload khác trả 409 IDEMPOTENCY_CONFLICT, không tiết lộ đơn cũ. Từ đúng mốc 24 giờ trả 409 IDEMPOTENCY_EXPIRED; không xóa/reuse key hoặc tạo thêm đơn. Client phải kiểm tra lịch sử trước khi chủ động đặt mới bằng key mới. Lỗi trước commit không tiêu thụ key. Khóa hàng khách/quán/món khi DB hỗ trợ và UNIQUE bảo vệ khi ghi cạnh tranh; hành vi idempotency, khóa hàng và rollback tạo đơn đã được kiểm chứng ở tầng service trên PostgreSQL 16 thật (xem [README backend](../src/backend/README.md#postgresql-integration-tests) và [tổng kết Backend Core](TIEN_DO_TRIEN_KHAI.md#tổng-kết-đợt-hoàn-thiện-backend-core--database--commit-2634)).

### Đọc và xử lý đơn

OrderDetail có id, restaurant_id, status, total, delivery_address, latitude, longitude, created_at, items và history. Mỗi item có menu_item_id/quantity/snapshot_price/snapshot_name, sắp theo menu_item_id. History có status/reason/created_at, sắp thời điểm rồi ID; actor_id được lưu DB để truy vết nhưng không trả trong DTO. Không trả hash/key/session/cờ mô phỏng hoặc thông tin tài khoản. Timestamp là ISO 8601; SQLite có thể bỏ offset khi đọc lại như quy ước chung.

GET danh sách trả **mảng** theo thiết kế, mới nhất trước theo ID giảm dần; offset mặc định 0 trong 0–2147483647, limit mặc định 20 trong 1–100. Offset vượt dữ liệu trả []; không có total wrapper. ID path trong 1–2147483647. Khách chỉ thấy đơn của mình, vendor chỉ thấy đơn quán từ membership; đơn ngoài quyền và không tồn tại cùng 404, vendor chưa liên kết quán cũng 404. Chi tiết vendor bổ sung để xem địa chỉ giao/lịch sử khi xử lý đơn.

PATCH reject nhận `{"reason":"Hết nguyên liệu"}`, trim 1–500; các PATCH khác không cần body. Mỗi thao tác thành công trả 200 với OrderDetail, ghi đúng một dòng lịch sử. Sai thứ tự, gọi lặp hoặc đổi trạng thái cuối trả 409; không tự coi lặp PATCH là thành công. Khách chỉ hủy pending; confirmed/preparing/delivering không được hủy. Quán đóng cửa/tạm ngừng vẫn xử lý được đơn đã nhận trước đó. Snapshot/tổng/địa chỉ giữ nguyên khi chuyển trạng thái; không có API sửa/xóa đơn.

| HTTP | Mã lỗi | Trường hợp |
| :--- | :--- | :--- |
| 401 / 403 | UNAUTHENTICATED / FORBIDDEN | Thiếu/sai token hoặc sai vai trò |
| 404 | NOT_FOUND | Quán không approved/tồn tại, đơn ngoài quyền/không tồn tại, thiếu membership |
| 400 | OUTSIDE_DELIVERY_AREA | Tọa độ giao nằm ngoài phạm vi quán |
| 400 | ORDER_ITEM_INVALID | Món không tồn tại hoặc thuộc quán khác |
| 409 | RESTAURANT_UNAVAILABLE | Quán đóng cửa hoặc tắt nhận đơn |
| 409 | ORDER_ITEM_UNAVAILABLE | Món ngừng bán |
| 409 | ORDER_PRICE_CHANGED | Giá khác expected_price; details có menu_item_id/current_price |
| 409 | IDEMPOTENCY_CONFLICT / IDEMPOTENCY_EXPIRED | Key đã dùng khác nội dung/chủ sở hữu hoặc hết 24 giờ |
| 409 | INVALID_STATE_TRANSITION / ORDER_STATE_CHANGED | Sai thứ tự hoặc trạng thái thay đổi cạnh tranh |
| 422 | VALIDATION_ERROR | Body/query/path sai giới hạn/kiểu hoặc thiếu/thừa trường |

Schema vẫn revision 001. API review được mô tả ở F.10.6; frontend F.12.4 có giỏ một quán, F.12.5 có `/checkout` customer gọi POST với expected_price, session/key UUID v4 và xác nhận địa chỉ/tọa độ. Retry lỗi chưa rõ kết quả giữ nguyên payload/key; 201/200 dùng OrderDetail từ server. Khi giá đổi yêu cầu khách đồng ý giá mới rồi gửi lại, không tự đặt; key conflict/expired có bước xem đơn gần đây và xác nhận trước khi bỏ yêu cầu cũ. Payload chờ lưu trong sessionStorage theo customer, localStorage chỉ giữ key. Frontend F.12.6 có /orders, /orders/:id cho customer, polling 15 giây khi tab hiện và đơn còn xử lý, PATCH hủy pending có xác nhận; lỗi hủy sẽ GET lại trạng thái. Chưa có giao diện xử lý đơn vendor hoặc thu phí trực tuyến. Khóa hàng đặt đơn và chuyển trạng thái ở tầng service đã được kiểm chứng trên PostgreSQL 16 thật; kiểm thử HTTP API (`TestClient`) vẫn chạy trên SQLite tạm và chưa chạy full browser E2E trên PostgreSQL.

## Đánh giá món đã mua — F.10.6

`POST /api/v1/orders/{order_id}/review` yêu cầu Bearer access token vai trò customer; thành công trả 201 với ReviewOut. Body:

```json
{"menu_item_id": 1, "rating": 5, "comment": "Rất ngon"}
```

`menu_item_id` và `rating` bắt buộc. ID nguyên JSON 1–2147483647; rating nguyên JSON 1–5, không nhận Boolean/chuỗi/thập phân. Comment tùy chọn, mặc định chuỗi rỗng, trim và dài tối đa 2000 ký tự sau trim; không nhận giá trị null/số. Body cấm trường thừa, gồm user_id/order_id/is_simulated. ID path phải trong 1–2147483647.

Chỉ người mua đúng đơn ở trạng thái completed mới gửi được; món phải là OrderItem của **đơn đó**. Đơn ngoài quyền hoặc không tồn tại trả cùng 404, món không thuộc đơn trả 404; đơn chưa completed trả 409 `ORDER_NOT_COMPLETED`. Mỗi cặp order_id/menu_item_id được đánh giá tối đa một lần, gửi lại trả 409 `REVIEW_ALREADY_EXISTS` kể cả khi thay nội dung. Món có thể được đánh giá lại sau một đơn mua khác. Review mới kế thừa cờ mô phỏng từ đơn hàng hoặc tài khoản người đánh giá (`order.is_simulated OR user.is_simulated`); client không được tự khai báo cờ này (chỉ áp dụng khi tạo mới, không hồi tố dữ liệu cũ). Đây là dữ liệu đánh giá món đã mua, không liên quan feedback phù hợp của gợi ý.

Response gồm `id`, `order_id`, `menu_item_id`, `snapshot_name`, `snapshot_price`, `rating`, `comment`, `created_at`. Tên/giá lấy từ OrderItem lúc mua, không bị đổi khi quán sửa thực đơn/ngừng bán. Không trả actor/user_id hoặc cờ mô phỏng. Review được lưu cùng transaction, rollback khi lỗi; UNIQUE ghép và FK ghép ở revision 001 bảo vệ chống trùng/món chưa mua ở tầng DB. Kiểm thử HTTP API (`TestClient`) dùng SQLite tạm; hành vi cạnh tranh đánh giá trùng, đánh giá đồng thời nhiều món, tranh chấp review/completion và rollback CHECK trên PostgreSQL 16 thật đã được kiểm chứng ở tầng service (`test_postgresql_reviews_concurrency.py`). Frontend F.12.7 đã có ReviewForm trong chi tiết đơn completed: POST theo từng món, chỉ hiện thành công từ response hợp lệ, trùng trả thông báo trung lập và khóa gửi. Đọc lại review có ở mục bên dưới; chưa có API sửa/xóa review và ReviewForm chưa nối API đọc.

### Đọc lại đánh giá

`GET /api/v1/orders/{order_id}/reviews` yêu cầu access token customer; trả 200 với mảng ReviewOut (cùng trường như POST) của đơn, sắp theo `menu_item_id`. Response có `Cache-Control: no-store`. Đơn ở mọi trạng thái đều đọc được; chưa có review trả `[]`. Đơn của người khác hoặc không tồn tại trả cùng 404 `NOT_FOUND`; vendor/admin 403. Frontend dùng API này để biết món nào đã đánh giá sau khi tải lại trang.

`GET /api/v1/menu-items/{item_id}/reviews?offset=0&limit=20` công khai, không cần đăng nhập. Chỉ món đang bán của quán approved, giống `GET /menu-items/{item_id}`; món ngừng bán, quán pending/suspended hoặc không tồn tại trả 404. `offset` 0–2147483647, `limit` 1–100 (mặc định 20), sai trả 422. Response:

```json
{"items": [{"id": 3, "rating": 5, "comment": "Ngon", "created_at": "2026-11-22T05:00:00Z"}],
 "total": 2, "offset": 0, "limit": 20, "average_rating": 4.5}
```

Sắp xếp mới nhất trước (`created_at`, rồi `id` giảm dần). `total` và `average_rating` (làm tròn 2 chữ số, `null` khi chưa có) tính trên toàn bộ review của món, không phụ thuộc trang. Item ẩn danh: không trả người viết, đơn hàng hay cờ mô phỏng; số liệu gồm cả review mô phỏng của dữ liệu demo.

## Hồ sơ khẩu vị — F.10.7

GET và PUT `/api/v1/preferences/` yêu cầu access token vai trò `customer`. Khách bỏ qua năm câu hỏi sẽ không có bản ghi; GET trả 404 `NOT_FOUND`. PUT tạo hồ sơ nếu chưa có hoặc thay toàn bộ năm câu trả lời nếu đã có, trả 200. ID người dùng lấy từ token; không nhận `user_id` hay cờ mô phỏng trong body. Vendor/admin nhận 403.

```json
{
  "regions": ["Bắc", "Nam"],
  "spice_level": 2,
  "liked_ingredients": ["bò", "hành"],
  "avoided_ingredients": ["đậu phộng"],
  "exploration_level": 1
}
```

PUT yêu cầu đủ năm trường. Hai mức là số nguyên JSON: spice_level 0–3 (không/ít/vừa/rất cay), exploration_level 0–2 (món quen/cân bằng/khám phá); không nhận Boolean, thập phân hoặc chuỗi số. Ba danh sách cho phép rỗng, mỗi danh sách tối đa 100 chuỗi, mỗi chuỗi sau trim dài 1–100 ký tự. Loại trùng không phân biệt hoa/thường; vùng miền giữ cách viết đầu tiên, nguyên liệu chuyển chữ thường. Danh sách 101 phần tử bị từ chối dù trùng nhau. Trường thừa/thiếu, phần tử rỗng/sai kiểu và mức sai trả 422 `VALIDATION_ERROR`. GET/PUT chỉ trả đúng năm trường.

Ghi năm câu trả lời cùng transaction, rollback khi lỗi; khóa hàng User và Preference khi DB hỗ trợ. PK user_id bảo đảm tối đa một hồ sơ; tranh chấp tạo lần đầu được xử lý sau rollback. Hành vi tạo lần đầu đồng thời, full replacement, cô lập giữa các customer và rollback CHECK đã được kiểm chứng ở tầng service trên PostgreSQL 16 thật (`test_postgresql_preferences_concurrency.py`), trong khi kiểm thử HTTP API (`TestClient`) vẫn chạy trên SQLite tạm. Chưa kiểm tra danh sách thích/tránh giao nhau; lọc món cần tránh thuộc pipeline gợi ý riêng. API không lưu tọa độ hoặc lịch sử đồng ý điều khoản. Frontend F.12.1 đã có PreferencePage tại `/onboarding/taste`, lấy hồ sơ từ GET và gửi đủ năm câu qua PUT; checkbox đồng ý chỉ kiểm tra ở client, không gửi trường thêm vào API.

AI chuẩn hóa các nhãn vùng quen thuộc khi tính điểm và sinh lý do: `Bắc`, `Miền Bắc`, `bac`, `north` cùng mã `north`; tương tự `Trung/central` và `Nam/south`. Không phân biệt hoa/thường, dấu hoặc khoảng trắng thừa. Không sửa nhãn đã lưu trong hồ sơ/catalog; vùng chưa biết không bị đoán thành miền Bắc. Nhãn tùy chỉnh vẫn được API giữ lại theo validation hiện có.

## Ghi nhận sự kiện tương tác — F.10.8

Cờ mô phỏng do máy chủ tính từ dữ liệu nguồn trong DB; client không thể gửi trường thừa hoặc tự khai báo `is_simulated`. Khi tạo gợi ý mới, `RecommendationRequest.is_simulated` được bật nếu tài khoản hoặc ít nhất một món trả về có nguồn mô phỏng (`MenuItem`, `Restaurant` hoặc `CanonicalDish`); từng `RecommendationImpression` kế thừa cờ từ tài khoản hoặc nguồn danh mục của món tương ứng (kết quả rỗng lấy theo tài khoản). Với sự kiện tương tác mới: sự kiện phiên (`session_start`/`session_end`) kế thừa `User.is_simulated`; `add_to_cart` không có `request_id` kế thừa `User.is_simulated` hoặc nguồn món hiện tại; sự kiện có `request_id` hợp lệ kế thừa `User.is_simulated`, nguồn món hiện tại và cờ mô phỏng của request/impression tham chiếu. Gửi lại cùng `event_id` giữ nguyên cờ đã ghi lần đầu; quy tắc chỉ áp dụng cho bản ghi mới và không hồi tố dữ liệu lịch sử.

POST `/api/v1/tracking/events` yêu cầu Bearer access token vai trò `customer`. Body gồm `events`, mảng 1–100 sự kiện. Mỗi sự kiện cần `event_id` và `session_id` là UUID v4, `event_type` thuộc sáu mã bên dưới, `occurred_at` là thời điểm có múi giờ. `request_id`, `menu_item_id`, `value` chỉ dùng theo ngữ cảnh. ID người dùng, thời điểm tiếp nhận và cờ mô phỏng lấy từ máy chủ; body không nhận trường thừa (kể cả `is_simulated`).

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

| `event_type` | `request_id` | `menu_item_id` | `value` |
| :--- | :--- | :--- | :--- |
| `impression`, `click` | Bắt buộc | Bắt buộc | Không gửi |
| `feedback` | Bắt buộc | Bắt buộc | 0 hoặc 1 |
| `add_to_cart` | Tùy chọn | Bắt buộc | Không gửi |
| `session_start`, `session_end` | Không gửi | Không gửi | Không gửi |

Request gợi ý phải thuộc đúng tài khoản và phiên; món có `request_id` phải nằm trong danh sách gợi ý đó. `impression` đầu tiên ghi `displayed_at` theo `occurred_at`; tạo dòng gợi ý chưa được tính là hiển thị. `click` và `feedback` chỉ được nhận sau khi món đã hiển thị, kể cả khi hai sự kiện nằm cùng batch theo đúng thứ tự. `add_to_cart` không có request vẫn được nhận cho món tồn tại. Giá trị feedback 0 nghĩa là không phù hợp, 1 là phù hợp.

Sự kiện mới chỉ được nhận nếu `occurred_at` nằm trong 24 giờ trước đến 5 phút sau thời điểm máy chủ tiếp nhận. Gửi lại cùng `event_id` và nội dung sau thời hạn vẫn được tính là bản trùng, không tạo thêm dòng. Cả batch là một transaction: lỗi ở một sự kiện sẽ rollback mọi sự kiện và mốc hiển thị trong batch đó. Thành công trả 200 với `{"accepted":1,"duplicates":0}`; `accepted` là số dòng mới, `duplicates` là số lần gửi lại cùng nội dung. Gửi cùng `event_id` với nội dung khác trả 409 `EVENT_ID_CONFLICT`.

| HTTP | Mã lỗi | Khi nào |
| :--- | :--- | :--- |
| 401 / 403 | `UNAUTHENTICATED` / `FORBIDDEN` | Thiếu/sai token hoặc không phải customer |
| 404 | `NOT_FOUND` | Request ngoài quyền/phiên, món không tồn tại hoặc không thuộc danh sách gợi ý |
| 400 | `EVENT_TIME_INVALID` | Thời điểm sự kiện mới ngoài cửa sổ tiếp nhận |
| 409 | `IMPRESSION_NOT_DISPLAYED` / `EVENT_ID_CONFLICT` | Chưa hiển thị trước click/feedback; dùng lại ID khác nội dung hoặc xung đột ghi |
| 422 | `VALIDATION_ERROR` | Body, UUID, mã sự kiện, ngữ cảnh hoặc số lượng sai |

API tạo danh sách gợi ý `POST /api/v1/recommendations/` ghi `RecommendationRequest` và các món đề xuất vào `RecommendationImpression`; `displayed_at` để NULL cho đến khi nhận sự kiện `impression` thực tế. Khi nhận batch, server khóa các impression theo thứ tự ổn định `(request_id, menu_item_id)` nhưng vẫn xử lý sự kiện theo thứ tự gửi để giữ ngữ nghĩa impression trước click/feedback. Không đổi migration `001`. Kiểm thử HTTP API (`TestClient`) dùng SQLite tạm; trên PostgreSQL 16 thật, `test_postgresql_tracking_concurrency.py` hiện có **15 cases PASS** tại Commit 50 (`4c52e6b`, gồm 10 cases gốc từ Commit 33 và 5 cases mới kiểm chứng tranh chấp hai batch đảo ngược thứ tự hai chiều, 2 direct `FOR UPDATE NOWAIT` probes cho `same_request`/`cross_request` xác nhận `SQLSTATE 55P03` trên hàng khóa thấp hơn, bảo toàn thứ tự xử lý sự kiện, `displayed_at` ghi lần đầu, idempotent replay và rollback nguyên tử; không tuyên bố đã tái hiện deadlock lịch sử `40P01` hay miễn nhiễm deadlock tuyệt đối — xem [tổng kết Business API & Integration](TIEN_DO_TRIEN_KHAI.md#tổng-kết-giai-đoạn-business-api--integration--commit-4050)).

## Gợi ý món ăn — AI Recommendation

`POST /api/v1/recommendations/` yêu cầu Bearer access token vai trò `customer`; thiếu/sai token trả `401`, vendor/admin trả `403`, payload sai hoặc `session_id` không phải UUID v4 trả `422`.

```json
{
  "latitude": 21.0285,
  "longitude": 105.8542,
  "session_id": "22222222-2222-4222-8222-222222222222",
  "radius_km": 5.0,
  "top_k": 5
}
```

- **Request:** `latitude` (`-90..90`, bắt buộc), `longitude` (`-180..180`, bắt buộc), `session_id` (UUID v4, dài 1–100 ký tự, bắt buộc), `radius_km` (tùy chọn, mặc định `5.0`, trong `(0, 50.0]`), `top_k` (tùy chọn, mặc định `5`, trong `1..5` để đồng bộ ràng buộc `CHECK rank BETWEEN 1 AND 5` của `recommendation_impressions`).
- **Response (`200 OK`):**

```json
{
  "request_id": "33333333-3333-4333-8333-333333333333",
  "algorithm_version": "content_v2",
  "is_personalized": true,
  "items": [
    {
      "rank": 1,
      "menu_item_id": 10,
      "canonical_dish_id": 4,
      "dish_name": "Phở bò tái",
      "restaurant_id": 2,
      "restaurant_name": "Phở Gia Truyền",
      "price": 55000,
      "distance_km": 1.2,
      "score": 0.84,
      "similarity_score": 0.9,
      "distance_score": 0.76,
      "feedback_score": 0.58,
      "reasons": ["Hợp khẩu vị miền Bắc của bạn.", "Cách bạn khoảng 1.2 km – trong vùng giao hàng."]
    }
  ],
  "total_candidates_after_filter": 8,
  "note": null
}
```

- **Thuật toán và quy tắc chấm điểm**
  - **Xếp hạng** dùng `content_v2` khi có hồ sơ khẩu vị và `explore_v1` khi chưa có hồ sơ. Với từng món chuẩn đã nhận phản hồi của khách, `score = 0.70 * similarity_score + 0.20 * distance_score + 0.10 * feedback_score`. Nếu món đó chưa nhận phản hồi, chia tổng hai thành phần đầu cho 0,90. Phản hồi “Chưa phù hợp” có giá trị 0 và vẫn tham gia tính điểm.
  - **Độ tương đồng** là trung bình có trọng số của cosine theo vùng miền (0,35), độ cay (0,25), nguyên liệu (0,40) và cách chế biến (0,15). Chỉ chia cho tổng trọng số các nhóm có tín hiệu trong hồ sơ. Bốn mức cay lần lượt ứng với góc 0°, 30°, 60°, 90° trên đường tròn đơn vị. Món chưa xác minh khẩu vị không được cộng điểm hoặc giải thích dựa vào mức cay mặc định.
  - **Lịch sử riêng** gồm đơn của khách đã có mốc hoàn tất và các phản hồi đã phát sinh, đã tới máy chủ trước lúc gợi ý. Mỗi món chuẩn đã đặt hoặc có phản hồi trung bình trên 0,5 đóng góp một lần vào tần suất cách chế biến. Nếu có phản hồi trung bình từ 0,5 trở xuống thì bỏ tín hiệu từ lần đặt món đó. Không suy ra cách chế biến từ tên món.
  - **Mức khám phá** dùng để sắp thứ tự trước bước đa dạng hóa. Mức 0 ưu tiên món quen theo lịch sử trên, mức 1 giữ thứ tự theo điểm, mức 2 ưu tiên món chuẩn chưa có đơn hoàn tất và chưa nhận phản hồi của khách. Mức 0 và 2 cộng 0,10 vào khóa sắp xếp của nhóm ưu tiên, giữ nguyên `score` trả về. Khi điểm bằng nhau, ưu tiên quán gần rồi đến mã món nhỏ hơn. Các mức đều dùng cùng bộ lọc bắt buộc.
  - **Chuẩn hóa vùng miền (`region_normalizer`):** ánh xạ dùng chung cho cả `FeatureEncoder` và `Explainer` giữa tiếng Anh (`north`/`central`/`south`) và tiếng Việt (`Bắc`/`Trung`/`Nam`/`Miền Bắc`/`Miền Trung`/`Miền Nam`), chuẩn hóa Unicode, trim, không phân biệt hoa thường và loại trùng; giá trị rỗng/không hợp lệ không sinh khớp giả.
  - **Khoảng cách:** truy vấn SQL tiền lọc hộp tọa độ (`area_filters()`, xử lý vùng cực và kinh tuyến 180°, PR #35) trước khi `CandidateFilter` lọc cứng theo Haversine chính xác với bán kính giao hàng của quán và `radius_km` từ request; cả `content_v2` và `explore_v1` dùng chung hàm `compute_distance_score` theo `radius_km` thực tế của request.
  - **Lọc nguyên liệu cần tránh (fail-closed):** khi `avoided_ingredients` khác rỗng, chỉ chấp nhận món có `ingredients_verified=True` và danh sách nguyên liệu thực tế (`MenuItemIngredient`) đầy đủ không chứa nguyên liệu cần tránh; không dùng nguyên liệu của `CanonicalDish` làm bằng chứng vắng mặt, không tự nới điều kiện để đủ 5 món, và `Explainer` không nêu lý do nguyên liệu chưa xác minh. *(Lưu ý: `ingredients_verified` do quán khai báo, không phải chứng nhận an toàn dị ứng hay đảm bảo không nhiễm chéo.)*
  - **Độ phổ biến cold-start (`explore_v1`):** chỉ truy vấn khi không cá nhân hóa và tập ứng viên sau lọc khác rỗng; `order_count` = tổng `OrderItem.quantity` của đơn `COMPLETED` không mô phỏng (`Order.is_simulated = FALSE`), `view_count` = tổng số sự kiện `CLICK` và `ADD_TO_CART` không mô phỏng có `menu_item_id` (không phải số người dùng duy nhất); món chưa có lịch sử mặc định `0` và trả lý do/ghi chú trung tính.
  - **Tracking & giới hạn hiện tại:** mỗi lệnh gọi lưu 1 `RecommendationRequest` và tối đa 5 `RecommendationImpression` (`rank` liên tiếp `1..N`, không trùng `menu_item_id`, `displayed_at=NULL` cho đến khi nhận sự kiện `impression` thực tế; nếu không có ứng viên trả `items: []`, `total_candidates_after_filter: 0` và 0 impression). `RecommendationRequest` mới kế thừa cờ mô phỏng từ `User.is_simulated` hoặc bất kỳ món trả về nào có nguồn mô phỏng (`MenuItem`, `Restaurant`, `CanonicalDish`; kết quả rỗng lấy theo `User.is_simulated`), còn từng `RecommendationImpression` giữ cờ của tài khoản hoặc nguồn danh mục món tương ứng. Lưu ý rằng view BI `fact_rec_impression` đọc cờ `is_simulated` ở cấp `RecommendationRequest`, nên nếu một request trộn cả món thật và món mô phỏng thì toàn bộ impression của request đó bị loại khỏi KPI mặc định chỉ tính dữ liệu thật. Client không quyết định cờ mô phỏng, không hồi tố dữ liệu cũ và không làm thay đổi thứ tự xếp hạng hay điều kiện lọc món; sự kiện tương tác gửi về `POST /api/v1/tracking/events` kế thừa cờ theo mục F.10.8. Frontend đã tích hợp đủ 6 sự kiện tracking cho `customer` (`session_start`, `impression`, `click`, `add_to_cart`, `feedback`, `session_end`; xem [EVENT_CATALOG.md](EVENT_CATALOG.md)), hiện đã có kiểm thử unit/UI/Playwright với API kiểm soát nhưng chưa chạy kiểm thử E2E nối trình duyệt trực tiếp tới backend/PostgreSQL/BI thật.

## Gợi ý món tự nấu

### Trợ lý phân tích nguyên liệu

Ba API sau cần Bearer token đăng nhập và trả `401` nếu thiếu hoặc hết hiệu lực. [Hướng dẫn thao tác](GOI_Y_TU_NAU.md#trợ-lý-gemini) mô tả cách xem lại kết quả trước khi tìm món.

| API | Đầu vào | Phản hồi thành công |
| --- | --- | --- |
| `GET /api/v1/recipes/assistant` | Không có thân yêu cầu | `configured`, `images_remaining`, `texts_remaining` của tài khoản hôm nay theo giờ Việt Nam |
| `POST /api/v1/recipes/analyze-text` | JSON `{"text":"Tôi có trứng và cà chua, nấu trong 25 phút"}`, từ 1 đến 500 ký tự sau khi cắt khoảng trắng | `ingredients`, `max_minutes` và `remaining` của lượt phân tích mô tả |
| `POST /api/v1/recipes/analyze-image` | Thân nhị phân trực tiếp với Content-Type `image/jpeg`, `image/png` hoặc `image/webp`. Tối đa 5 MB, một khung, 20 triệu điểm ảnh | `ingredients`, `max_minutes: null` và `remaining` của lượt nhận diện ảnh |

`ingredients` có tối đa 30 tên, có thể rỗng. `max_minutes` là số nguyên 1–240 hoặc `null`. Dịch vụ phân tích không tự tìm công thức. Ứng dụng gửi danh sách đã duyệt đến API gợi ý riêng bên dưới.

Lỗi dung lượng, kiểu ảnh và nội dung không hợp lệ lần lượt trả `413`, `415`, `422`. Hết lượt của tài khoản trả `429 AI_DAILY_LIMIT`, vượt hạn mức phía Gemini trả `429 AI_BUSY`. Phản hồi sai cấu trúc trả `502`, chưa cấu hình hoặc mất kết nối trả `503`, quá thời gian trả `504`. Lỗi không chứa khóa hoặc phản hồi gốc của nhà cung cấp.

### Tìm công thức và thống kê

`POST /api/v1/recipes/suggestions` công khai. Gửi mảng `ingredients` gồm 1–30 tên nguyên liệu, mỗi tên có chữ cái và tối đa 80 ký tự sau khi bỏ khoảng trắng ở hai đầu. Có thể gửi `max_minutes` là số nguyên 1–240 hoặc `null`. Dữ liệu sai hoặc thừa trường trả `422`.

```json
{"ingredients":["trứng","cà chua","hành lá"],"max_minutes":30}
```

Phản hồi `200` có `catalog_size` là tổng số công thức trước khi lọc và `suggestions` gồm tối đa 9 món. Mỗi món có `food_id` (có thể bằng 0), `name`, `minutes`, `servings`, các mảng chuỗi `ingredients` (kèm định lượng nếu có), `steps`, `matched`, `missing` và `coverage` trong khoảng 0–1. Mảng rỗng cùng `catalog_size > 0` nghĩa là chưa tìm thấy công thức phù hợp. Xem [cách xếp hạng](GOI_Y_TU_NAU.md).

`GET /api/v1/admin/recipes/stats` yêu cầu Bearer token quản trị viên. Thiếu token hợp lệ trả `401`, sai vai trò trả `403`. Phản hồi `200` có `catalog_size` hiện tại và ba số đếm trong 30 ngày tính cả hôm nay theo giờ Việt Nam. `searches` đếm lượt tìm hợp lệ, `with_results` đếm lượt có kết quả, `full_matches` đếm lượt có ít nhất một món khớp đủ danh sách trong kết quả trả về. Mỗi lượt đóng góp tối đa một lần cho từng chỉ số.

## Đánh giá mù gợi ý

Ba API dùng Bearer token của khách hàng. Thiếu token hợp lệ trả `401`, tài khoản chủ quán hoặc quản trị trả `403`. Xem [quy trình thu thập](DANH_GIA_MU.md).

| API | Kết quả |
|---|---|
| `GET /api/v1/recommendations/evaluations/progress` | `200` với `mode`, `submitted`, `target` của tài khoản đăng nhập. Không trả thứ hạng hoặc thông tin người khác. |
| `POST /api/v1/recommendations/evaluations/` | `201` với `evaluation_id`, `is_preview`, `items`. Dùng chung tập món đủ điều kiện cho `content_v2` và đối chứng theo số đơn thật đã hoàn tất trước mốc. Gộp các món trùng và xáo trộn trước khi trả về. |
| `POST /api/v1/recommendations/evaluations/{id}/ratings` | `204` khi lưu thành công hoặc gửi lại cùng lựa chọn, `409` nếu thay đổi phiếu đã gửi, `422` nếu chấm thiếu hoặc trùng món, `404` nếu phiếu không thuộc người gửi. |

Ví dụ khi đã nộp hai phiếu chính thức trong đợt hiện tại, API tiến độ trả `{"mode":"study","submitted":2,"target":5}`. Trước giờ mở đợt, `mode` là `scheduled` và số phiếu bằng 0. Với `preview`, số phiếu đếm riêng các lượt chạy thử của phiên bản hiện tại và `target` là `null`. Các API này không ghi sự kiện tương tác.

## Thống kê quán của vendor — F.10.9

`GET /api/v1/vendor/stats` yêu cầu Bearer access token vai trò vendor; quán lấy từ membership, client không gửi ID quán. Vendor chưa liên kết quán trả 404 `NOT_FOUND`; customer/admin trả 403. Mọi thành viên cùng quán đọc cùng số liệu. Response có `Cache-Control: no-store`.

Query tùy chọn `from_date`, `to_date` dạng `YYYY-MM-DD`, tính theo **ngày giờ Việt Nam** (`Asia/Ho_Chi_Minh`) trên thời điểm tạo đơn, gồm cả hai biên. Không gửi gì: 30 ngày gần nhất tính đến hôm nay. Chỉ gửi `from_date`: 30 ngày bắt đầu từ ngày đó; chỉ gửi `to_date`: 30 ngày kết thúc tại ngày đó. Khoảng tối đa 92 ngày. Ngày bắt đầu sau ngày kết thúc hoặc quá 92 ngày trả 400 `INVALID_DATE_RANGE`; sai định dạng ngày trả 422.

```json
{
  "restaurant_id": 1, "from_date": "2026-10-28", "to_date": "2026-11-26",
  "timezone": "Asia/Ho_Chi_Minh", "total_orders": 5, "simulated_orders": 1,
  "orders_by_status": {"pending": 1, "confirmed": 0, "preparing": 0, "delivering": 0,
                       "completed": 2, "cancelled": 1, "rejected": 1},
  "completed_revenue": 120000, "average_completed_order_value": 60000,
  "completion_rate": 0.5,
  "top_items": [{"menu_item_id": 1, "name": "Phở bò", "quantity": 2, "revenue": 80000}],
  "reviews": {"count": 2, "average_rating": 4.5},
  "daily": [{"date": "2026-11-26", "orders": 3, "completed_orders": 1, "revenue": 40000}]
}
```

- `completed_revenue` chỉ cộng `total` của đơn completed (COD đã giao xong), đơn vị VND; `average_completed_order_value` là doanh thu chia số đơn completed, làm tròn, `null` khi chưa có đơn completed.
- `completion_rate` = completed / (completed + cancelled + rejected), 4 chữ số thập phân; `null` khi chưa có đơn kết thúc. Đơn đang xử lý không vào mẫu số.
- `top_items` gom theo `menu_item_id`, lấy tối đa 5 món theo tổng số lượng trong đơn completed (hòa thì tăng dần theo `menu_item_id`); `name` là `snapshot_name` của đơn completed gần nhất trong khoảng ngày đang thống kê theo `Order.created_at` giảm dần (hòa thì giảm dần theo `Order.id`, `OrderItem.id`), còn `quantity` và `revenue` tổng hợp toàn bộ dòng đơn completed hợp lệ theo `snapshot_price` lúc đặt (vẫn giữ chính sách tính cả đơn mô phỏng).
- `reviews` tính đánh giá thuộc các đơn của quán được tạo trong khoảng; `average_rating` làm tròn 2 chữ số, `null` khi chưa có.
- `daily` có đủ mọi ngày trong khoảng, ngày không có đơn trả 0.
- Số liệu gồm cả dữ liệu mô phỏng; `simulated_orders` cho biết số đơn mô phỏng trong `total_orders`. Đây là số liệu vận hành đọc trực tiếp từ OLTP, không thay thế KPI sau ETL/BI và không phải số liệu đối soát.

Frontend: trang `/vendor/stats` (tab 7/30/90 ngày, chọn khoảng ngày tùy ý, biểu đồ doanh thu theo ngày kèm bảng số liệu).

## Phân tích đánh giá cho chủ quán

Ba API yêu cầu vai trò `vendor` và tài khoản đã có quán (401, 403, 404 như `/vendor/stats`). Response có `Cache-Control: no-store`, không có tên khách hoặc mã đơn. Cách tính ở [PHAN_TICH_DANH_GIA.md](PHAN_TICH_DANH_GIA.md).

| API | Tham số | Kết quả |
| --- | --- | --- |
| `GET /api/v1/vendor/reviews` | `days` 1–365, `rating` 1–5, `sentiment`, `aspect`, `offset`, `limit` 1–100 | Trang đánh giá mới nhất trước, kèm cảm xúc chung và từng khía cạnh. Khi có `aspect`, `sentiment` áp cho khía cạnh đó |
| `GET /api/v1/vendor/reviews/insights` | `days` 1–365, bỏ trống là toàn bộ | Điểm trung bình, số lượt khen/chê theo khía cạnh, việc nên làm và món bị chê nhiều |
| `POST /api/v1/vendor/reviews/analyze` | Không có body | Phân tích tối đa 30 nhận xét chưa đọc. Trả `analyzed`, `by_ai`, `ai_configured`. Gemini lỗi vẫn trả 200 với kết quả từ điển |

`sentiment`: `positive`, `neutral`, `negative`. `aspect`: `taste`, `portion`, `packaging`, `delivery`, `price`.

## Người dùng và chất lượng dữ liệu cho admin — F.10.10

| Method | Path | Quyền | Mục đích |
|---|---|---|---|
| GET | `/admin/users` | admin | Trang danh sách tài khoản, có lọc theo vai trò và tìm kiếm |
| PATCH | `/admin/users/{user_id}/role` | admin | Đổi vai trò của một tài khoản khác |
| GET | `/admin/data-quality` | admin | Đối soát OLTP ↔ view BI, kiểm tra chất lượng dữ liệu, KPI |

Backend đọc lại vai trò từ cơ sở dữ liệu. Tài khoản customer/vendor nhận 403, thiếu token nhận 401. Các phản hồi thành công có `Cache-Control: no-store`.

### `GET /admin/users`

Query: `offset` (≥ 0, mặc định 0), `limit` (1–100, mặc định 20), `role` (`customer` | `vendor` | `admin`), `q` (tối đa 100 ký tự; tìm chuỗi ký tự thông thường trong email hoặc họ tên, không phân biệt hoa thường theo cơ chế `lower` của cơ sở dữ liệu; khoảng trắng đầu/cuối được bỏ, `q` rỗng hoặc chỉ gồm khoảng trắng không áp dụng bộ lọc tìm kiếm; các ký tự `%`, `_` và ký tự escape được tìm theo nghĩa đen, không phải wildcard). Sắp xếp theo `id` giảm dần (tài khoản mới nhất trước). Sai tham số trả 422.

```json
{
  "items": [{"id": 2, "email": "vendor2@example.vn", "full_name": "Chủ quán", "role": "vendor",
             "is_simulated": false, "created_at": "2026-11-20T00:00:00Z",
             "restaurant_count": 1, "order_count": 0}],
  "total": 25, "offset": 0, "limit": 20,
  "role_counts": {"customer": 20, "vendor": 4, "admin": 1}
}
```

`role_counts` đếm toàn hệ thống, không phụ thuộc bộ lọc. Response không bao giờ có mật khẩu băm. Chưa có API khóa tài khoản.

### `PATCH /admin/users/{user_id}/role`

```json
{"role": "vendor", "expected_role": "customer"}
```

`role` bắt buộc, nhận `customer`, `vendor` hoặc `admin`. Giao diện gửi thêm `expected_role` để tránh ghi đè thay đổi của quản trị viên khác. Thành công trả **200** và `UserOut`. Phân quyền máy chủ thay đổi từ yêu cầu tiếp theo. Người dùng đang mở trang có thể tải lại để cập nhật điều hướng. Chuyển sang chủ quán không tự tạo quán hoặc liên kết quán.

| HTTP | Mã | Nguyên nhân |
|---|---|---|
| 404 | `NOT_FOUND` | Tài khoản không còn tồn tại |
| 409 | `SELF_ROLE_CHANGE` | Quản trị viên tự đổi quyền |
| 409 | `ROLE_CHANGED` | Vai trò đã thay đổi trong lúc thao tác |
| 409 | `USER_HAS_RESTAURANT` | Tài khoản còn liên kết quản lý quán |
| 409 | `USER_HAS_ACTIVE_ORDER` | Đơn của tài khoản đang chờ xác nhận, đã xác nhận, đang chuẩn bị hoặc đang giao |
| 422 | `VALIDATION_ERROR` | ID, vai trò hoặc trường gửi lên không hợp lệ |

### `GET /admin/data-quality`

Chạy cùng các truy vấn với `python -m app.etl.run_etl`. Query tùy chọn `include_simulated` (bool, mặc định `false`) tương ứng với cờ `--include-simulated`. Truy vấn được đọc từ `src/database/bi/reconciliation.sql`, `data_quality_checks.sql`, `kpi_queries.sql`.

```json
{
  "generated_at": "2026-12-05T03:00:00Z",
  "passed": true,
  "include_simulated": false,
  "reconciliation": [{"name": "order_items", "description": "Số dòng món trong đơn",
                      "source": 2, "fact": 2, "passed": true}],
  "quality_checks": [{"name": "order_total_mismatch", "description": "…",
                      "severity": "error", "violations": 0, "passed": true}],
  "kpis": [{"name": "rec_ctr", "description": "…", "value": 0.25}]
}
```

- Khi các truy vấn chạy thành công, API luôn trả HTTP `200` với `Cache-Control: no-store` (kể cả khi `passed=false`).
- `passed` = mọi cặp đối soát bằng nhau **và** không quy tắc mức `error` nào có vi phạm. Quy tắc mức `warning` không làm `passed` thành `false`.
- `quality_checks` gồm 13 quy tắc SQL và `attribution_consistency`. Phép kiểm tra này đối chiếu từng dòng đơn, cờ `is_rec_attributed` và mã `attributed_impression_id` với kết quả tìm lần nhấp hợp lệ gần nhất từ OLTP. Riêng phép đối chiếu dùng tối đa 3 câu `SELECT`, hoặc 2 câu khi không có dòng đơn hợp lệ.
- KPI loại dữ liệu mô phỏng, trừ khi `include_simulated=true`. `value` là `null` khi mẫu số bằng 0. Đối soát và quy tắc chất lượng luôn chạy trên toàn bộ dữ liệu.
- Trong 9 KPI, `completion_rate` dùng mẫu số là các đơn đã kết thúc như `/vendor/stats`. `overall_completion_rate` tính trên tổng số đơn sau khi loại đơn hủy trước xác nhận. `rec_session_conversion` chỉ tính phiên đã qua 30 phút từ lần hiển thị hoặc nhấp cuối. Xem [quy tắc BI](../src/database/bi/README.md).
- Nếu thiếu một trong các BI fact views bắt buộc (`fact_order_item`, `fact_rec_impression`, `fact_session`, `fact_review`) hoặc kết nối CSDL không khả dụng theo tập mã lỗi nhận diện được (SQLSTATE nhóm `08`, `57P01`–`57P03`, `42P01` cho BI view, hoặc connection invalidated), service rollback giao dịch và trả HTTP `503` kèm `Cache-Control: no-store`, không trả báo cáo một phần hay chi tiết lỗi SQL thô:

```json
{
  "error": {
    "code": "BI_UNAVAILABLE",
    "message": "Dữ liệu BI chưa sẵn sàng hoặc tạm thời không khả dụng. Vui lòng thử lại sau.",
    "details": {}
  }
}
```

- Các lỗi lập trình/truy vấn nằm ngoài nhóm lỗi khả dụng BI nói trên (ví dụ lỗi cột/cú pháp, thiếu bảng không thuộc BI views, lỗi đọc file SQL) không bị ánh xạ thành `BI_UNAVAILABLE`. Lỗi phát sinh trước tầng service (như lỗi CSDL khi xác thực quyền admin) không thuộc phạm vi ánh xạ này.

Frontend: `/admin/users` và `/admin/data-quality`.
