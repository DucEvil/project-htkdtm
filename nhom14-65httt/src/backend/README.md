# Backend Vị Việt

Đã có nền tảng FastAPI: `/health`, `/ready`, tài liệu OpenAPI tại `/docs`, cấu hình môi trường, SQLAlchemy, Alembic (head hiện tại `009` gồm 19 bảng và 8 regular BI views), middleware request ID/CORS/logging và định dạng lỗi thống nhất. Đã có models F.5, auth F.8, API hồ sơ/duyệt quán F.10.1, thực đơn/món chuẩn/nguyên liệu F.10.2, tìm kiếm F.10.3, đơn COD F.10.5, đánh giá (ghi và đọc) F.10.6, hồ sơ khẩu vị F.10.7, tiếp nhận sự kiện tracking F.10.8, dịch vụ/API gợi ý `app/ai/`, thống kê vendor `/vendor/stats`, quản trị người dùng & chất lượng dữ liệu (`/admin/users`, `/admin/data-quality`), và ETL đối soát/kiểm tra chất lượng/KPI (`app/etl/`). Xem [tổng kết Business API & Integration (Commit 40–50)](../../docs/TIEN_DO_TRIEN_KHAI.md#tổng-kết-giai-đoạn-business-api--integration--commit-4050).

## Auth backend

`app/auth/` có router, schema, service, dependency và tiện ích theo F.8. Chi tiết request/response, mã lỗi, cấu hình JWT và giới hạn refresh nằm trong [API contract](../../docs/API_CONTRACT.md).

| Endpoint | Chức năng |
| :--- | :--- |
| `POST /api/v1/auth/register` | Tạo customer/vendor, chuẩn hóa email, băm mật khẩu, trả UserOut 201 |
| `POST /api/v1/auth/login` | Kiểm tra mật khẩu, trả access/refresh token và UserOut |
| `POST /api/v1/auth/refresh` | Kiểm tra refresh token và cấp cặp token mới |
| `GET /api/v1/auth/me` | Kiểm tra Bearer access token và đọc User hiện tại từ DB |
| `GET/PATCH /api/v1/users/me` | Xem và sửa hồ sơ cá nhân, xác nhận mật khẩu khi đổi email |
| `PATCH /api/v1/admin/users/{user_id}/role` | Quản trị viên đổi vai trò tài khoản khác, giữ lịch sử đơn hàng |

Mật khẩu dùng Passlib PBKDF2-SHA256 với 600.000 vòng và salt ngẫu nhiên; không phụ thuộc bcrypt. Đăng ký công khai không nhận admin hoặc trường ngoài schema. Email kiểm tra theo định dạng cơ bản, chưa xác minh hộp thư. Đăng ký rollback sạch khi gặp `IntegrityError`/`SQLAlchemyError`; trên PostgreSQL, `SQLSTATE 23505` gắn với `uq_users_email` được phân loại trực tiếp thành `EMAIL_EXISTS`, còn lỗi ràng buộc khác không bị ánh xạ nhầm. JWT chỉ dùng HS256, có hạn dùng, phân biệt access/refresh và yêu cầu `jti` kiểu chuỗi không rỗng/không chỉ gồm khoảng trắng (không ép buộc UUID v4 khi giải mã); thay SECRET_KEY mẫu trước khi dùng token. Chưa có giới hạn tần suất đăng nhập/khôi phục mật khẩu.

Dependency `get_current_user`, `require_role(*roles)`, `require_vendor_owner` có thể import từ `app.auth.dependencies` hoặc `app.dependencies`. Cả `get_current_user()` và `service.refresh()` đều dùng `populate_existing=True` để làm mới trạng thái `User` từ DB thay vì giữ trạng thái ORM cũ trong session; admin không tự bỏ qua quyền sở hữu quán của vendor. Refresh vẫn là JWT không lưu trạng thái (chưa có revocation/denylist/HttpOnly cookie). Router vendor/admin hiện có hồ sơ/duyệt quán, thực đơn và danh mục; đơn hàng và các chức năng quản trị khác sẽ bổ sung sau.

## API hồ sơ và duyệt quán

`restaurants/` có schema, service và API công khai; `vendor/` quản lý quán lấy từ membership của người đăng nhập; `admin/` có danh sách, duyệt và tạm ngừng. Các endpoint, request đầy đủ và lỗi nằm ở [API contract F.10.1](../../docs/API_CONTRACT.md#hồ-sơ-quán-và-duyệt-quán--f101).

- Công khai: GET `/api/v1/restaurants/` có phân trang, GET `/api/v1/restaurants/{restaurant_id}`; chỉ trả quán approved.
- Vendor: POST/GET/PUT `/api/v1/vendor/restaurant`. Tạo quán và membership trong cùng transaction, mặc định pending và chưa nhận đơn. PUT yêu cầu toàn bộ hồ sơ; chỉ approved mới bật nhận đơn được. Không nhận ID quán/người dùng hoặc trạng thái duyệt từ client.
- Admin: GET `/api/v1/admin/restaurants`, PATCH `/{restaurant_id}/approve` hoặc `/suspend` dưới prefix đó. Tạm ngừng luôn tắt nhận đơn; duyệt không tự bật lại. Chưa có API thêm/chuyển membership, xóa quán hoặc tự cấp admin.

Service tính giờ mở theo `Asia/Ho_Chi_Minh`, hỗ trợ qua đêm và quy ước hai giờ bằng nhau là 24 giờ. Response có `is_open` và `can_receive_orders` (approved + cờ nhận đơn + giờ mở), chưa bao gồm điều kiện vị trí khách/khả dụng món. DB vẫn giữ TIME địa phương và không có cột tính toán mới. Quán pending/suspended bị ẩn ở công khai nhưng chủ quán vẫn xem/sửa hồ sơ của mình với cờ nhận đơn false.

Ghi dữ liệu có rollback và khóa hàng khi DB hỗ trợ; kiểm thử SQLite tạm chưa chứng minh cạnh tranh/khóa trên PostgreSQL. Không thay models hoặc migration `001`; hồ sơ vendor đã có UI F.12.8, giao diện duyệt admin chưa triển khai.

## API thực đơn, món chuẩn và nguyên liệu

`menu/` có schema/service/router đọc công khai; `vendor/` quản lý món của quán lấy từ membership; `admin/` quản lý catalog. Chi tiết 17 thao tác, body và response ở [API contract F.10.2](../../docs/API_CONTRACT.md#thực-đơn-món-chuẩn-và-nguyên-liệu--f102).

- Công khai: GET `/api/v1/restaurants/{restaurant_id}/menu`, `/menu-items/{item_id}`, `/canonical-dishes`, `/ingredients`. Món phải đang bán và thuộc quán approved; quán đóng cửa/tắt nhận đơn vẫn cho đọc thực đơn.
- Vendor: GET/POST `/api/v1/vendor/menu-items`, GET/PUT/DELETE `/{item_id}` dưới prefix đó. PUT thay toàn bộ sáu trường; DELETE ngừng bán, giữ ID/liên kết/lịch sử, PUT có thể bật lại. Món ngoài quán hoặc chưa có membership trả 404.
- Admin: GET/POST `/api/v1/admin/canonical-dishes` và `/ingredients`, PUT/DELETE `/{entry_id}` dưới từng prefix. Xóa mục còn được sử dụng trả 409, kể cả món đã ngừng bán. Chuẩn hóa tên nguyên liệu, kiểm tra UNIQUE tên/source_id và cấm client tự gán cờ mô phỏng.

Giá là số nguyên VNĐ; các cờ nhận đúng Boolean JSON. Xác nhận nguyên liệu yêu cầu danh sách ID thực tế không rỗng; không suy thành phần thực tế từ JSON món chuẩn. Ghi món và thay liên kết nguyên liệu có tính nguyên tử/rollback. Menu quán trả mảng; các danh sách khác trả page có total/offset/limit. Frontend F.12.3 đã đọc thực đơn và chi tiết món công khai; F.12.9 có UI danh sách/tạo/sửa/ngừng bán vendor và chọn nguyên liệu thực tế. Catalog admin chưa có UI. Điều kiện đặt đơn được kiểm tra ở service orders; không đổi schema.

## API tìm kiếm món và quán

`app/search/` có schema, service và router theo C.5/F.10. GET công khai `/api/v1/search/dishes` và `/api/v1/search/restaurants` nhận lat/lng bắt buộc, q tùy chọn, radius mặc định 5 km (tối đa 50), offset/limit như các API danh sách. Xem [API contract F.10.3](../../docs/API_CONTRACT.md#tìm-kiếm-món-và-quán--f103).

Frontend `/search` nhận tọa độ từ định vị, nhập tay, ghim bản đồ hoặc kết quả tra địa chỉ Photon. Backend chỉ nhận tọa độ và tham số tìm món hoặc quán.

Tìm chữ tiếng Việt có/không dấu, không phân biệt hoa/thường; mọi từ phải khớp trong tên món bán/món chuẩn/quán, hoặc tên/địa chỉ khi tìm quán. Chỉ trả quán approved, món đang bán và trong cả bán kính khách lẫn phạm vi giao của quán. Quán đóng cửa/tắt nhận đơn vẫn xuất hiện cùng trạng thái công khai. Không áp bộ lọc AI/khẩu vị vào tìm kiếm.

Khoảng cách Haversine đường chim bay; sắp theo khoảng cách chưa làm tròn rồi ID, lọc trước total/phân trang. SQL giới hạn vùng ứng viên, Python chuẩn hóa Unicode và tính khoảng cách; phù hợp tập dữ liệu MVP, chưa có chỉ mục không gian/tìm kiếm cho dữ liệu lớn. Trả public DTO cùng distance_km, món có thêm restaurant để hiển thị giờ/trạng thái. Không ghi vị trí khách, không gọi Maps/geocode, không đổi schema/dependencies hoặc frontend.

Refresh dùng JWT không lưu trạng thái: token cũ vẫn còn hiệu lực đến hạn, chưa có thu hồi từng phiên/thiết bị hoặc logout phía máy chủ. Không gọi việc cấp token mới là rotation có chống dùng lại. Frontend auth đã tích hợp token trong localStorage hoặc sessionStorage theo lựa chọn ghi nhớ, tải lại User từ `/me`, tự refresh một lần và logout cục bộ; backend chưa cấp cookie HttpOnly. Phần auth không thay đổi schema hoặc revision `001`.

## Model tài khoản đã bổ sung

`app/users/models.py` định nghĩa bảng `users` và enum `UserRole`:

| Trường | Nội dung |
| :--- | :--- |
| `id` | Khóa chính tự tăng |
| `email` | Bắt buộc, duy nhất; ORM bỏ khoảng trắng đầu/cuối và chuyển chữ thường trước khi lưu |
| `full_name` | Họ tên bắt buộc; ORM loại khoảng trắng đầu/cuối, không nhận chuỗi rỗng |
| `hashed_password` | Chuỗi băm mật khẩu bắt buộc; module auth tạo/kiểm tra PBKDF2-SHA256 |
| `role` | `customer`, `vendor`, `admin`; mặc định `customer`, có CHECK constraint ở DB |
| `is_simulated` | Phân biệt tài khoản mô phỏng; mặc định `false` |
| `created_at` | Thời điểm tạo; mặc định UTC phía Python, có mặc định phía DB |

Alembic đã import model để nhận metadata và User nằm trong migration `001`. Cần chạy `alembic upgrade head` để tạo bảng trong DB ứng dụng. Kiểm thử dùng DB SQLite riêng, không thay đổi DB ứng dụng. Enum vai trò ở model giới hạn dữ liệu; dependency trong module auth thực hiện kiểm tra quyền API.

## Model khẩu vị đã bổ sung

`app/preferences/models.py` định nghĩa bảng `preferences`. `user_id` vừa là khóa chính vừa tham chiếu `users.id`, nên mỗi tài khoản có tối đa một hồ sơ. Xóa tài khoản sẽ xóa hồ sơ khẩu vị đi kèm. Người bỏ qua khai báo chưa có bản ghi Preference; không tự tạo hồ sơ rỗng khi tạo User.

API GET/PUT `/api/v1/preferences/` dành cho customer đã đăng nhập. GET chưa khai báo trả 404; PUT yêu cầu đủ năm câu hỏi và thay toàn bộ hồ sơ, lấy user_id từ token. Danh sách trim/loại trùng, nguyên liệu chuyển chữ thường; mức cay/khám phá là số nguyên nghiêm ngặt. Ghi transaction, rollback lỗi DB và xử lý tranh chấp tạo lần đầu. Xem [API contract F.10.7](../../docs/API_CONTRACT.md#hồ-sơ-khẩu-vị--f107); frontend PreferencePage đã nối hai API này ở F.12.1.

Năm câu hỏi được đối chiếu với [đặc tả frontend](../frontend/README.md), mục bản đồ route và luồng khách mới. Bản thiết kế cấu trúc yêu cầu năm câu hỏi nhưng chưa chốt từng cột; các quy ước chi tiết được ghi dưới đây để dùng thống nhất ở API và giao diện sau này.

| Câu hỏi | Trường | Quy ước dữ liệu |
| :--- | :--- | :--- |
| Thích hương vị vùng nào? | `regions` | Danh sách nhãn vùng miền; mặc định `[]` |
| Mức cay mong muốn? | `spice_level` | Số nguyên 0–3: không cay, ít cay, vừa cay, rất cay; mặc định 0 |
| Nguyên liệu yêu thích? | `liked_ingredients` | Danh sách nguyên liệu; mặc định `[]` |
| Nguyên liệu cần tránh? | `avoided_ingredients` | Danh sách nguyên liệu cần loại; mặc định `[]` |
| Sẵn sàng thử món mới đến đâu? | `exploration_level` | Số nguyên 0–2: món quen, cân bằng, ưu tiên khám phá; mặc định 1 |

Gán danh sách qua ORM sẽ bỏ khoảng trắng đầu/cuối và loại trùng không phân biệt hoa/thường; tên nguyên liệu được chuyển chữ thường. Các danh sách dùng MutableList để lưu được thay đổi tại chỗ như `append`/`remove`. Mức cay và mức khám phá có CHECK constraint ở DB. Việc kiểm tra API, mã hóa vector và áp dụng nguyên liệu cần tránh khi gợi ý sẽ được triển khai ở các phần sau; chưa có trong model này.

## API ghi nhận tương tác

`app/tracking/` có schema, service và POST `/api/v1/tracking/events` cho customer. Batch 1–100 sự kiện được ghi cùng transaction; `event_id` UUID v4 cho phép gửi lại cùng nội dung mà không tạo dòng trùng. Server đối chiếu chủ request, phiên và món trong danh sách gợi ý; chỉ ghi `displayed_at` khi nhận sự kiện `impression`. Các impression trong kết quả `/api/v1/recommendations/` bắt đầu với `displayed_at=NULL`. Xem [API contract F.10.8](../../docs/API_CONTRACT.md#ghi-nhận-sự-kiện-tương-tác--f108). Backend đã có ETL/KPI (last-click `attributed_impression_id`, 9 KPI, 8 BI views) và API gợi ý; giao diện frontend đã tích hợp đủ 6 sự kiện tracking (xem [EVENT_CATALOG.md](../../docs/EVENT_CATALOG.md)).

## Models quán và liên kết quản lý đã bổ sung

Theo mục C.5 và F.5 của [thiết kế](../../docs/THIET_KE_CAU_TRUC.md), `app/restaurants/models.py` định nghĩa `Restaurant`, `RestaurantMembership` và enum `RestaurantStatus`. Các giới hạn, kiểu dữ liệu và mặc định dưới đây là quy ước triển khai chi tiết để API/UI dùng thống nhất.

| Trường Restaurant | Quy ước |
| :--- | :--- |
| `id` | Khóa chính tự tăng |
| `name`, `address` | Bắt buộc; bỏ khoảng trắng đầu/cuối; tối đa 160/500 ký tự |
| `latitude`, `longitude` | Số hữu hạn; trong khoảng [-90, 90] và [-180, 180] |
| `delivery_radius_km` | Lớn hơn 0 và không quá 50 km; mặc định 5 km |
| `opens_at`, `closes_at` | Kiểu TIME theo giờ địa phương Việt Nam (UTC+7); ORM nhận `time` hoặc chuỗi `HH:MM` |
| `accepting_orders` | Cờ nhận đơn; mặc định `false` để quán mới chưa tự nhận đơn |
| `status` | `pending`, `approved`, `suspended`; mặc định `pending`, có CHECK constraint |
| `is_simulated` | Cờ dữ liệu mô phỏng; mặc định `false` |

Giờ phục vụ có độ chính xác đến phút. Chấp nhận khoảng qua đêm, ví dụ 22:00–02:00; hai mốc bằng nhau được quy ước là phục vụ 24 giờ. Mặc định cả hai là 00:00. Service F.10.1 đã tính giờ mở theo Việt Nam và kết hợp trạng thái duyệt/cờ nhận đơn trong response; model chỉ lưu giờ và các cờ.

`RestaurantMembership.user_id` vừa là khóa chính vừa tham chiếu `users.id`: mỗi tài khoản quản lý tối đa một quán, phù hợp API `/vendor/restaurant` trong bản thiết kế. `restaurant_id` tham chiếu `restaurants.id`, có index và cho phép nhiều tài khoản cùng liên kết một quán. Đây là quy ước MVP; chưa mở rộng một tài khoản quản lý chuỗi nhiều quán.

Khóa ngoại chặn xóa tài khoản/quán đang có membership để không làm mất liên kết ngoài ý muốn; cần xử lý membership trước khi xóa. FK chỉ kiểm tra đối tượng tồn tại; auth/vendor đã kiểm tra vai trò và suy ra đúng quán của tài khoản ở API hồ sơ. Hai model đã có trong migration `001`; bảng trong DB ứng dụng được tạo khi chạy upgrade.

## Models món chuẩn, thực đơn và nguyên liệu đã bổ sung

Theo mục C.5, D.16/33/34 và F.5 của [thiết kế](../../docs/THIET_KE_CAU_TRUC.md), `app/menu/models.py` có bốn model. Các giới hạn chi tiết dưới đây được ghi để API và dữ liệu nhập dùng thống nhất.

| Model | Nội dung |
| :--- | :--- |
| `CanonicalDish` | Món chuẩn: tên duy nhất, vùng miền, mức cay 0–3, cách chế biến, nguyên liệu đặc trưng và nhãn JSON; `source_id` tùy chọn/duy nhất để truy vết nguồn |
| `MenuItem` | Món bán tại một quán, tham chiếu Restaurant và CanonicalDish; có tên, giá, khả dụng và xác nhận nguyên liệu riêng |
| `Ingredient` | Danh mục nguyên liệu: tên tối đa 100 ký tự, chuẩn hóa chữ thường và duy nhất |
| `MenuItemIngredient` | Liên kết nguyên liệu thực tế của món bán; khóa chính ghép ngăn liên kết trùng một nguyên liệu |

Tên món tối đa 180 ký tự; vùng miền/cách chế biến tối đa 40 ký tự; mã nguồn tối đa 120 ký tự khi có. Tên được bỏ khoảng trắng đầu/cuối. Nguyên liệu đặc trưng và nhãn dùng MutableList để lưu cập nhật tại chỗ; khi gán danh sách qua ORM sẽ loại phần tử trùng, chuỗi rỗng và dữ liệu sai kiểu.

Giá dùng số nguyên VNĐ, lớn hơn 0 và không quá 10.000.000. Món mới mặc định `is_available=false`, `ingredients_verified=false`; API vendor cho chủ quán đặt các cờ và yêu cầu danh sách nguyên liệu khi xác nhận. CanonicalDish, MenuItem và Ingredient đều có `is_simulated`, mặc định false.

Nguyên liệu JSON của món chuẩn là đặc trưng tham khảo, không tự thay thế nguyên liệu thực tế trong MenuItemIngredient. API vendor đã nhận danh sách nguyên liệu thực tế và cờ xác nhận; nhập nguồn và lọc theo nguyên liệu cần tránh sẽ triển khai ở phần sau. Model chưa chứng minh một món đáp ứng điều kiện lọc chỉ từ cờ xác nhận.

Một món chuẩn có thể được nhiều quán bán với tên và giá khác nhau. FK chặn xóa quán/món chuẩn còn MenuItem và nguyên liệu còn được liên kết. Nếu xóa MenuItem trực tiếp khi chưa có tham chiếu khác, các liên kết nguyên liệu bị xóa theo và danh mục vẫn còn. API vendor luôn ngừng bán bằng cờ, giữ cả món lẫn liên kết; OrderItem có FK bảo vệ món từng được đặt và snapshot giữ tên/giá lần mua.

## Models đơn hàng, chi tiết và lịch sử đã bổ sung

Theo mục C.5, D.10–13, E.2/E.4/E.5 và F.5 của [thiết kế](../../docs/THIET_KE_CAU_TRUC.md), `app/orders/models.py` định nghĩa ba model và `OrderStatus` với đủ bảy giá trị: `pending`, `confirmed`, `preparing`, `delivering`, `completed`, `cancelled`, `rejected`.

| Model | Dữ liệu/ràng buộc |
| :--- | :--- |
| `Order` | Tham chiếu khách và một quán; trạng thái mặc định pending, tổng tiền, địa chỉ/tọa độ giao, session, idempotency key, hash nội dung yêu cầu, thời điểm tạo, cờ mô phỏng |
| `OrderItem` | Tham chiếu Order và MenuItem; lưu `snapshot_name`, `snapshot_price`, số lượng; mỗi MenuItem xuất hiện tối đa một dòng trong cùng đơn |
| `OrderStatusHistory` | Trạng thái, tài khoản thao tác, thời điểm, lý do tùy chọn; từ chối đơn bắt buộc có lý do ở DB |

Theo E.4, `Order.idempotency_key` có UNIQUE toàn bảng. Key và session nhận UUID v4 từ client, được chuẩn hóa qua kiểu UUID; backend không tự cấp key cho mỗi lần nhận request. `payload_hash` là trường bổ sung chứa SHA-256 dạng hex để service sau này phát hiện cùng key nhưng khác nội dung. Chính sách trả lại đơn cũ, kiểm tra người gửi và cửa sổ 24 giờ chưa được triển khai ở model.

Tổng tiền là số nguyên VNĐ dương dùng BIGINT để không tràn số khi cộng nhiều món. Giá chụp mỗi món trong (0, 10.000.000], số lượng 1–99, tên chụp tối đa 180 ký tự; đây là giới hạn triển khai chi tiết. Địa chỉ dài 5–500 ký tự; tọa độ nằm trong giới hạn địa lý hợp lệ. Các thời điểm mặc định UTC; thời điểm gán trực tiếp qua ORM phải có múi giờ và được đổi về UTC. `is_simulated` của Order mặc định false.

FK chặn xóa khách/quán/món bán đang được giao dịch tham chiếu và chặn xóa Order còn chi tiết hoặc lịch sử. Thay đổi tên/giá trong MenuItem không tự thay đổi snapshot đã lưu ở OrderItem. Lịch sử được đọc theo thời điểm rồi ID để giữ thứ tự ổn định.

Service đã tạo snapshot từ menu, tính tổng, kiểm tra cùng quán/khả dụng/giá/giờ/phạm vi và ghi lịch sử pending cùng transaction. API tạo, đọc, hủy và xử lý đơn đã tích hợp ở F.10.5; schema vẫn migration `001`.

### API đơn COD và idempotency

`orders/router.py` có 11 thao tác customer/vendor dưới `/api/v1`: POST/GET `/orders/`, GET `/orders/{order_id}`, PATCH cancel; GET `/vendor/orders`, GET chi tiết và PATCH confirm/reject/preparing/delivering/complete. Danh sách trả mảng phân trang, chỉ đơn của khách/quán từ membership. Chi tiết body/response/mã lỗi ở [API contract F.10.5](../../docs/API_CONTRACT.md#đơn-cod-và-chống-gửi-lặp--f105).

Body tạo gồm restaurant_id, items (menu_item_id/quantity/expected_price), địa chỉ/tọa độ giao, session_id và idempotency_key UUID v4. Backend xác minh giá và lưu snapshot/tổng tiền từ DB. Mã gửi lặp cùng khách/cùng payload trong dưới 24 giờ trả đơn cũ 200; khác payload/chủ sở hữu hoặc hết hạn trả 409, không tái sử dụng key. Khóa hàng khách/quán/món khi DB hỗ trợ; UNIQUE xử lý tranh chấp key, rollback khi lỗi. Hành vi idempotency, khóa hàng và rollback tạo đơn đã được kiểm chứng ở tầng service trên PostgreSQL 16 thật (`tests/test_postgresql_order_idempotency.py`); kiểm thử HTTP API vẫn chạy trên SQLite tạm.

### Chuyển trạng thái và lịch sử đơn

`orders/state_machine.py` thực hiện đúng E.2: vendor chuyển pending → confirmed/rejected, confirmed → preparing, preparing → delivering, delivering → completed; customer chỉ hủy pending → cancelled. Completed/cancelled/rejected là trạng thái kết thúc; không có chuyển về trước hoặc chuyển lặp cùng trạng thái. Admin không có quyền chuyển trạng thái thay người mua/chủ quán.

`orders/service.py::transition_order(db, order_id, actor_id, target, reason=...)` đã được API sử dụng. Caller lấy actor_id từ dependency xác thực và dùng session của request, không nhận ID người thao tác từ body. Service đọc lại User/membership/trạng thái từ DB; khách chỉ thao tác đơn của mình, vendor chỉ thao tác đơn thuộc quán liên kết. Đơn ngoài quyền và đơn không tồn tại cùng trả NotFoundError; tài khoản mất vai trò hợp lệ bị từ chối.

Từ chối bắt buộc lý do trim 1–500 ký tự; các thao tác khác không nhận lý do ở phiên bản này. Service khóa hàng Order khi DB hỗ trợ, UPDATE có điều kiện trạng thái cũ rồi ghi OrderStatusHistory cùng transaction. Chỉ commit khi cả hai thành công; lỗi nghiệp vụ/DB rollback. Không thay tổng tiền, snapshot hoặc dữ liệu giao hàng. Các quán tạm ngừng/đóng cửa vẫn có thể xử lý đơn đã tồn tại; điều kiện nhận đơn mới được kiểm tra trong create_order.

Service sở hữu commit/rollback nên không ghép các thay đổi không liên quan vào cùng session. Service tạo đơn ghi lịch sử pending cùng lúc tạo đơn; transition_order không tự bổ sung lịch sử cũ còn thiếu. Tranh chấp chuyển trạng thái, làm mới stale ORM state (`populate_existing=True`) và rollback nguyên tử đã được kiểm chứng ở tầng service trên PostgreSQL 16 thật (`tests/test_postgresql_order_transitions.py`); chưa có giao diện xử lý đơn vendor trên frontend.

## Model đánh giá món đã bổ sung

Theo mục C.5, D.14 và F.5 của [thiết kế](../../docs/THIET_KE_CAU_TRUC.md), `app/reviews/models.py` định nghĩa `Review`. Đây là đánh giá món đã mua, tách khỏi phản hồi phù hợp/không phù hợp của danh sách gợi ý.

| Trường | Quy ước |
| :--- | :--- |
| `id` | Khóa chính tự tăng |
| `order_id`, `menu_item_id` | Tham chiếu Order/MenuItem và có FK ghép tới cặp `(order_id, menu_item_id)` trong OrderItem; món phải thực sự xuất hiện trong đơn |
| `user_id` | Tài khoản gửi đánh giá; service sẽ gán từ người đang đăng nhập |
| `rating` | Số nguyên 1–5, có CHECK constraint ở DB |
| `comment` | Nhận xét tùy chọn, mặc định chuỗi rỗng, tối đa 2000 ký tự sau khi bỏ khoảng trắng đầu/cuối |
| `created_at` | Thời điểm tạo, mặc định UTC; giá trị gán qua ORM phải có múi giờ và được đổi về UTC |
| `is_simulated` | Phân biệt đánh giá mô phỏng với đánh giá thật; mặc định false |

UNIQUE trên `(order_id, menu_item_id)` ngăn đánh giá trùng một món trong cùng đơn. Cùng món bán được đánh giá lại khi có đơn mua khác. Quan hệ `order_item` chỉ đọc giúp lấy tên/giá snapshot đã mua dù thực đơn sau đó thay đổi. FK chặn xóa dữ liệu giao dịch đang được Review tham chiếu.

`reviews/service.py` đã kiểm tra người gửi sở hữu đơn, trạng thái completed và món thực sự có trong OrderItem; router cung cấp POST `/api/v1/orders/{order_id}/review` (kế thừa cờ mô phỏng `order.is_simulated OR user.is_simulated` khi tạo mới), cùng hai endpoint đọc `GET /api/v1/orders/{order_id}/reviews` và `GET /api/v1/menu-items/{item_id}/reviews`. Mỗi món trong một đơn chỉ đánh giá một lần, duplicate trả 409. Response dùng tên/giá snapshot và không lộ cờ mô phỏng; xem [API contract F.10.6](../../docs/API_CONTRACT.md#đánh-giá-món-đã-mua--f106). Bảng Review đã có trong migration `001`; frontend ReviewForm đã nối POST ở F.12.7 nhưng chưa nối API đọc; chưa có API sửa/xóa đánh giá.

## Models yêu cầu gợi ý, hiển thị và tương tác đã bổ sung

Theo mục C.5, D.6/7/20/21, E.5 và F.5 của [thiết kế](../../docs/THIET_KE_CAU_TRUC.md), `app/tracking/models.py` định nghĩa ba model. API F.10.8 đã tiếp nhận sự kiện; ETL/KPI chưa triển khai.

| Model | Dữ liệu/ràng buộc |
| :--- | :--- |
| `RecommendationRequest` | ID UUID v4 được backend/ORM sinh, tài khoản, session UUID v4, phiên bản thuật toán bắt buộc tối đa 40 ký tự, thời điểm tạo |
| `RecommendationImpression` | Request, món được trả về, thứ hạng 1–5; không lặp món hoặc thứ hạng trong cùng request; `displayed_at` mặc định NULL |
| `InteractionEvent` | `event_id` UUID v4 do client cấp là khóa chính chống trùng; tài khoản/session, loại sự kiện, request/món tùy ngữ cảnh, giá trị feedback, thời điểm phát sinh/tiếp nhận |

Mã sự kiện được lưu thống nhất: `impression`, `click`, `add_to_cart`, `feedback`, `session_start`, `session_end`. Các tên `rec_*` ở bản đặc tả frontend trước đây được thống nhất về các mã trên; chưa có API chuyển đổi alias. `impression`/`click`/`feedback` cần request và món; `add_to_cart` cần món nhưng có thể không đến từ gợi ý; sự kiện phiên không mang request/món. Chỉ feedback có giá trị, nhận số nguyên 0 hoặc 1. Các quy tắc ngữ cảnh có CHECK constraint ở DB.

FK ghép đảm bảo sự kiện có request phải khớp tài khoản/session của request, và món thuộc danh sách đã trả về trong request đó. Request và Impression được truy cập từ event qua quan hệ chỉ đọc để tránh tự sửa chủ sở hữu khi gán quan hệ. FK chặn xóa các bản ghi đang được tracking tham chiếu. Mỗi model có `is_simulated`, mặc định false.

Việc tạo dòng RecommendationImpression khi trả danh sách chưa chứng minh món đã hiện trên màn hình. Chỉ khi service nhận sự kiện hiển thị hợp lệ mới ghi `displayed_at`; KPI sau này phải loại các dòng chưa có giá trị này. Nhiều click khác `event_id` vẫn được lưu riêng; CTR sẽ đếm impression có click, không lấy số dòng click làm mẫu số hoặc số lần hiển thị.

`occurred_at` là thời điểm phát sinh do client gửi kèm múi giờ; `received_at` do máy chủ/ORM cấp mặc định. Thời điểm gán qua ORM được chuẩn hóa UTC. Service F.10.8 kiểm tra cửa sổ tiếp nhận, thứ tự hiển thị trước click/feedback, người gửi và xử lý HTTP khi gửi lại. Model chỉ bảo vệ cấu trúc dữ liệu; chưa kiểm tra cặp bắt đầu/kết thúc phiên hoặc quy thuộc đơn hàng.

## Kiểm thử hiệu năng API gợi ý

Chế độ `--api` chạy 10 yêu cầu làm nóng và 100 yêu cầu đo qua HTTP với 10 khách đồng thời. Xem [báo cáo và 100 số đo gốc](../../docs/BAO_CAO_HIEU_NANG_AI.md).

Chuẩn bị môi trường Python có cả `requirements.txt` và `requirements-dev.txt`. Khởi động PostgreSQL 16 cục bộ theo [hướng dẫn kiểm thử tích hợp](#postgresql-integration-tests). Nếu dùng Docker, chạy `docker compose up -d --wait db` tại thư mục nhóm. Công cụ đọc các biến `POSTGRES_*` trong môi trường hoặc `.env` và cần quyền tạo cơ sở dữ liệu tạm. Có thể giữ nguyên `DATABASE_URL` của ứng dụng đang dùng SQLite.

Trong PowerShell tại `src/backend`, chạy các lệnh sau.

```powershell
$previous = $env:RUN_POSTGRES_TESTS
try {
    $env:RUN_POSTGRES_TESTS = '1'
    .\.venv\Scripts\python.exe -m scripts.benchmark_recommendation --api
} finally {
    $env:RUN_POSTGRES_TESTS = $previous
}
```

Với Git Bash đã kích hoạt môi trường Python, có thể chạy `make benchmark-api` tại thư mục nhóm. Công cụ tự tạo cơ sở dữ liệu `viviet_test_*`, chạy migration, nạp dữ liệu mô phỏng và mở một tiến trình Uvicorn trên cổng cục bộ trống. Sau khi đo, công cụ dừng tiến trình và dọn cơ sở dữ liệu tạm. Dịch vụ PostgreSQL do người dùng khởi động vẫn chạy.

Kết quả JSON có `latency_ms`, `samples_ms` (mỗi hàng là một đợt, mỗi cột là một khách), `errors` và `matched_impressions`. Mã thoát bằng 0 khi p95 dưới 2 giây và kiểm tra toàn vẹn đạt. Thiếu phản hồi, mã yêu cầu trùng hoặc sai dữ liệu đã ghi đều khiến phép thử thất bại.

## Gợi ý món tự nấu

[Trợ lý Gemini](../../docs/GOI_Y_TU_NAU.md#trợ-lý-gemini) là tùy chọn. Backend dùng `httpx` gọi Gemini khi người dùng đăng nhập yêu cầu phân tích. Kiểm thử `python -m pytest tests/test_recipe_assistant.py` giả lập HTTP để tránh dùng hạn mức thật.

Sau `python -m alembic upgrade head`, dùng `python -m scripts.load_recipes <foods.csv> --dry-run` rồi bỏ `--dry-run` để nhập. Xem [nguồn dữ liệu và cách chạy](../../docs/GOI_Y_TU_NAU.md). Khách dùng `POST /api/v1/recipes/suggestions`, quản trị viên xem số lượt tìm tại `GET /api/v1/admin/recipes/stats`.

## Đánh giá mù gợi ý

Xem [hướng dẫn điều phối 30 người và 5 tình huống mỗi người](../../docs/DANH_GIA_MU.md). Thêm `--markdown` sau `--blind` hoặc `--preview` để in báo cáo tổng hợp. Mặc định hai lệnh này trả JSON. Khi chưa cấu hình đợt, `--blind` vẫn thống kê nguồn món và tài khoản khách có khẩu vị trong `study_inputs`.

Từ `src/backend`, chạy `python -m alembic upgrade head`. Mở ứng dụng với tài khoản khách hàng, khai báo khẩu vị rồi vào **Tài khoản → Đánh giá gợi ý** (`/evaluation`). Chọn vị trí và bán kính, bấm **Bắt đầu đánh giá**. Chọn **Phù hợp** hoặc **Không phù hợp** cho từng món rồi gửi. Nếu có nguyên liệu cần tránh, hệ thống tiếp tục loại các món chưa xác minh đủ nguyên liệu.

Mặc định, giữ dòng `EVALUATION_CUTOFF` trong `.env` ở dạng chú thích để chạy thử với dữ liệu hiện có. Thực thi các lệnh báo cáo trong cùng môi trường với API.

| Lệnh trong thư mục backend | Nguồn và phạm vi |
| --- | --- |
| `python -m scripts.benchmark_recommendation --preview` | Tất cả phiếu chạy thử của phiên bản hiện tại, kể cả tài khoản mô phỏng |
| `python -m scripts.benchmark_recommendation --blind` | Phiếu chính thức có cùng mốc khóa lịch sử và phiên bản thuật toán |
| `python -m scripts.benchmark_recommendation` | Đo offline với nhãn theo quy tắc từ dữ liệu mẫu, gồm p50 và p95 xử lý trong bộ nhớ. Xem [phép đo qua HTTP](#kiểm-thử-hiệu-năng-api-gợi-ý) để đánh giá độ trễ API. |

### Tổ chức một đợt chính thức

1. Kiểm tra tài khoản, quán, món chuẩn và thực đơn thật. Chốt phiên bản thuật toán, tham số và mốc bắt đầu có múi giờ. Đặt `EVALUATION_CUTOFF` trong `.env` theo định dạng ISO 8601 như `2026-12-14T08:00:00+07:00` rồi khởi động lại backend. Dùng đúng thời điểm của đợt khảo sát. Trước mốc này API từ chối tạo phiếu.
2. Giữ nguyên cấu hình và dữ liệu lịch sử trong cả đợt. Mỗi người dùng tài khoản riêng. Trang đánh giá dừng mời tạo phiếu khi đã gửi 5 lượt chính thức. API vẫn nhận được lượt vượt kế hoạch, chẳng hạn khi mở nhiều tab. Phiếu đã chấm được lưu độc lập với dữ liệu huấn luyện và BI.
3. Kiểm tra số người và số lượt thực tế trước khi báo cáo. Giữ riêng kết quả chạy thử. Nếu đổi mô hình hoặc đối chứng, cập nhật phiên bản trong mã và chọn mốc mới cho đợt tiếp theo.

### API và cách đọc kết quả

- `GET /api/v1/recommendations/evaluations/progress` trả tiến độ cá nhân theo phiên bản và mốc hiện hành. Chỉ những phiếu đã nộp mới tăng `submitted`. Khi chạy thử, `target` là `null`.
- `collection` đếm tài khoản nộp thiếu, đủ và vượt kế hoạch. `targets.met` là `null` cho tới khi đúng 30 tài khoản × 5 lượt và có phiếu đủ 5 món mỗi bên. Khi đó, kiểm tra đồng thời ngưỡng Precision@5 và chênh lệch. `identical_top5` đếm các phiếu hai bên chọn cùng 5 món, kể cả khi khác thứ tự. Báo cáo chạy thử không có `collection` và `targets`.

- `POST /api/v1/recommendations/evaluations/` nhận `latitude`, `longitude`, `radius_km` (mặc định 5). Hai thuật toán dùng chung tập ứng viên. Đợt chính thức loại dữ liệu mô phỏng. Đối chứng đếm số đơn thật có lịch sử hoàn tất trước mốc, mỗi đơn tính một lần cho mỗi món. Khi hòa, ưu tiên mã món nhỏ hơn. Nếu không có lịch sử cho các ứng viên, trường `fixed_order_submissions` đếm lượt đã nộp dùng thứ tự cố định. AI chỉ dùng phản hồi thật đã xảy ra và được tiếp nhận trước mốc.
- Máy chủ lưu hai Top 5, loại trùng theo mã món bán rồi xáo trộn phiếu chung. Trình duyệt chỉ nhận mã phiếu, cờ chạy thử và thông tin món. `POST /api/v1/recommendations/evaluations/{evaluation_id}/ratings` nhận `{"ratings":[{"menu_item_id":1,"relevant":true}]}` cho ví dụ phiếu một món. Nộp lại giống hệt được trả 204, thay đổi phiếu đã nộp trả 409.
- `started` đếm lượt tạo phiếu, gồm cả lượt rỗng (`empty`). `shortage_rate` tính tỷ lệ lượt dưới 5 ứng viên trên toàn bộ lượt tạo. Chỉ phiếu đã nộp được tính điểm. `all`, `new`, `returning` tương ứng toàn bộ, khách chưa có và đã có đơn thật hoàn tất trước mốc.
- `precision@5` lấy trung bình số món phù hợp chia 5 trên các lượt đủ 5 món mỗi bên. Lượt thiếu được tách theo `precision@1` đến `precision@4`. Một món chung đóng góp cùng một nhãn cho cả hai bên. `difference` là AI trừ đối chứng. Khoảng tin cậy 95% dùng 2.000 lần lấy mẫu lại theo người dùng, giữ nguyên mọi phiếu trong cùng nhóm của người được lấy mẫu. Dưới hai người, `ci95` là null. Khi chưa có phiếu, chỉ báo số lượt và người.

## Migration khởi tạo

`alembic/versions/001_initial_schema.py` là revision gốc, tạo đúng 15 bảng OLTP ở F.5 cùng PK, FK, UNIQUE, CHECK, index và mặc định phía DB. Migration dùng các thao tác cố định, không import models đang phát triển để tạo schema.

Sau khi cài dependencies và có DB theo `.env`, chạy từ thư mục backend:

```powershell
python -m alembic upgrade head
python -m alembic current
python -m alembic check
```

`current` cần báo `009 (head)`. Chuỗi `001 → 002 → 003 → 004 → 005` tạo 15 bảng OLTP, bổ sung cột ảnh món và 8 view BI. Revision `005` cập nhật cách quy thuộc từng dòng đơn, lọc mô phỏng và chờ đủ thời gian quan sát. Revision `006` bổ sung `blind_evaluations`. Revision `007` tạo `cooking_recipes` và `recipe_search_daily`. Revision `008` tạo `recipe_ai_usage` để giới hạn lượt phân tích. Revision `009` lưu nguồn và các ca phục vụ trong `restaurants.menu_reference`. `check` phát hiện các thay đổi schema/model mà Alembic hỗ trợ so sánh. Chạy `python -m app.etl.run_etl` để đối soát dữ liệu và kiểm tra view.

`alembic.ini` dùng đường dẫn theo vị trí file cấu hình, nên cũng có thể gọi từ thư mục nhóm với `python -m alembic -c src/backend/alembic.ini upgrade head`. URL kết nối được truyền nguyên dạng đã mã hóa từ Settings, không escape `%` hai lần. SQLite bật kiểm tra FK trong migration; mặc định Boolean được viết bằng biểu thức SQLAlchemy để sinh đúng SQL theo từng hệ quản trị.

`migration_support.py` so sánh các giá trị mặc định JSON dạng literal khi kiểm tra schema PostgreSQL, tránh phép so sánh bằng không được hỗ trợ cho kiểu `json`. Các kiểu dữ liệu khác vẫn do Alembic so sánh.

Đã kiểm thử nâng/hạ/nâng lại, schema lệch model, dữ liệu/constraint trên cả SQLite tạm (`tests/test_migrations.py`) lẫn PostgreSQL 16 thật qua database tạm cô lập (`tests/test_postgresql_migrations.py`, `tests/test_postgresql_constraints.py`). Các bài test chỉ dùng DB tạm và không tác động tới database ứng dụng `viviet`. Hạ về `base` sẽ xóa các bảng và dữ liệu, chỉ dùng trên DB kiểm thử có thể bỏ; không chạy trên DB cần giữ dữ liệu.

Khi revision đã được commit/áp dụng, thay đổi schema bằng revision kế tiếp thay vì sửa hoặc sinh lại `001`. Xem hướng dẫn cài đặt để chạy migration local/Docker. [ERD](../../docs/ERD.md) và [từ điển dữ liệu](../../docs/TU_DIEN_DU_LIEU.md) ở F.7 đối chiếu đủ 15 bảng, các cột và ràng buộc hiện có.

## Liveness, Readiness và Kiểm thử Infrastructure

### Liveness và Database Readiness

- `GET /health`: trả HTTP `200` `{"status": "ok"}`, chỉ kiểm tra FastAPI liveness và không truy vấn database.
- `GET /ready`: không yêu cầu JWT, thực hiện truy vấn đọc `SELECT 1` qua `app.database.engine` (không thay đổi dữ liệu):
  - Trả HTTP `200` và `{"status": "ready", "database": "ok"}` khi database khả dụng.
  - Trả HTTP `503` và `{"status": "not_ready", "database": "unavailable"}` khi gặp `SQLAlchemyError` (không lộ credentials hay raw exception).
  - `/ready` chỉ xác nhận khả năng kết nối database, không chứng minh schema đã migrate hoặc toàn bộ API nghiệp vụ hoạt động. Vite dev server hiện chưa proxy `/ready`.
- `POSTGRES_CONNECT_TIMEOUT` (mặc định `3` giây, hợp lệ `2`–`30` giây): chỉ áp dụng cho PostgreSQL `psycopg2` (không áp dụng cho SQLite), chỉ giới hạn thời gian thiết lập kết nối — không phải hard deadline cho toàn bộ HTTP request, không đặt `statement_timeout` và không đổi `pool_timeout`.

### Kiểm thử Infrastructure (không cần PostgreSQL/Docker)

Bốn file unit/API test kiểm tra cấu hình, liveness, readiness và timeout không cần PostgreSQL thật:

- `tests/test_config.py`: đường dẫn `.env`, `DATA_DIR` trên local/Docker và validate `Settings`.
- `tests/test_health.py`: `/health`, `X-Request-ID`, error envelope, CORS, `database_url`.
- `tests/test_readiness.py`: unit test `check_database_readiness()` và API test `GET /ready` (`200`/`503`, an toàn log/response).
- `tests/test_database_timeout.py`: `build_connect_args()` cho PostgreSQL `psycopg2`, độ ưu tiên `connect_args` và tương thích SQLite.

### PostgreSQL Integration Tests

Các kiểm thử thông thường trong `tests/` chủ yếu dùng SQLite tạm. Để kiểm tra trên [PostgreSQL 16 cục bộ](../../docs/HUONG_DAN_CAI_DAT.md#khởi-chạy-postgresql-với-docker-desktop-trên-windows-git-bash), đặt `RUN_POSTGRES_TESTS=1`. Có **74 ca tích hợp trong 11 tệp** gắn nhãn `postgresql`, gồm 12 ca nhóm A, 58 ca nhóm B và 4 ca nhóm C. Bộ kiểm tra điều kiện an toàn trong `tests/test_postgres_test_support.py` chạy được khi chưa bật PostgreSQL. Xem [kết quả kiểm thử](../../docs/TIEN_DO_TRIEN_KHAI.md).

- **Nhóm A – Infrastructure PostgreSQL tests (2 modules, chỉ đọc trên cấu hình DB ứng dụng):**
  - `tests/test_postgresql_connection.py`: dialect/driver, kết nối thật, `SELECT 1`, phiên bản major 16, `SessionLocal`, vòng đời `get_db` và rollback transaction đọc.
  - `tests/test_postgresql_readiness.py`: `check_database_readiness()`, `GET /ready` (`200`), kiểm tra không rò rỉ connection qua các lần gọi tuần tự, lỗi xác thực thật (`503`) bằng temporary engine và khôi phục engine. *(Lưu ý: negative authentication test có thể ghi log xác thực thất bại trong PostgreSQL local.)*
- **Nhóm B – Isolated Backend Core PostgreSQL tests (8 modules, tạo/migrate/ghi/xóa trên DB tạm cô lập):**
  - `tests/test_postgresql_fixture.py`: xác minh fixture cô lập PostgreSQL 16 rỗng và dọn DB tạm sau thoát bình thường hoặc exception.
  - `tests/test_postgresql_migrations.py`: `alembic upgrade head` tới revision `009`, đối chiếu reflection 19 bảng và 8 regular BI views (`dim_date`, `dim_user`, `dim_restaurant`, `dim_dish`, `fact_order_item`, `fact_rec_impression`, `fact_session`, `fact_review`), ẩn danh `dim_user`, `alembic check` (gồm JSON defaults), phát hiện drift cố ý, ORM persistence, `upgrade head` lặp và `downgrade base` → `upgrade head`.
  - `tests/test_postgresql_constraints.py`: thực thi PK/UNIQUE (`23505`), FK đơn và đủ 3 composite FK (`23503`), CHECK (`23514`), NOT NULL (`23502`), `ON DELETE RESTRICT`, đủ 2 `ON DELETE CASCADE` và rollback/phục hồi transaction.
  - `tests/test_postgresql_order_idempotency.py`: cạnh tranh tạo đơn cùng khách/cùng key/cùng payload, khác payload, khác khách (kích hoạt `23505` recovery), đảo thứ tự món và rollback nguyên tử khi ghi lịch sử lỗi.
  - `tests/test_postgresql_order_transitions.py`: cạnh tranh hủy/xác nhận/từ chối/xác nhận trùng, chuyển trạng thái tương thích tuần tự, làm mới stale ORM state (`populate_existing=True`) và rollback nguyên tử trạng thái/lịch sử.
  - `tests/test_postgresql_reviews_concurrency.py`: cạnh tranh đánh giá trùng, đánh giá đồng thời nhiều món, tranh chấp giữa `create_review()` và `transition_order(..., COMPLETED)`, và rollback CHECK `23514`.
  - `tests/test_postgresql_preferences_concurrency.py`: tạo hồ sơ khẩu vị lần đầu đồng thời, cập nhật full replacement đồng thời, cô lập giữa hai customer và rollback CHECK `23514`.
  - `tests/test_postgresql_tracking_concurrency.py` (16 cases): 10 cases gốc Commit 33 (batch giống hệt recovery `23505`, cùng `event_id` khác payload, va chạm cross-customer, batch giao nhau một phần, tranh chấp `IMPRESSION`/`CLICK`, nhất quán `displayed_at`, rollback batch & `displayed_at`, hai batch độc lập), 5 cases Commit 50 kiểm chứng thứ tự khóa ổn định `(request_id, menu_item_id)` (reverse-order contention 2 chiều, 2 direct `FOR UPDATE NOWAIT` probes `SQLSTATE 55P03` cho `same_request`/`cross_request`, và bảo toàn thứ tự xử lý sự kiện/tính nguyên tử), và 1 case Commit 53 kiểm chứng cờ mô phỏng, replay và `23505` đồng thời.
- **Nhóm C – Isolated Auth PostgreSQL tests (1 module, tạo/migrate/ghi/xóa trên DB tạm cô lập):**
  - `tests/test_postgresql_auth_registration.py` (4 kịch bản cho `app.auth.service.register`):
    1. Đăng ký đồng thời cùng email sau chuẩn hóa: đồng bộ trước `INSERT` bằng barrier trên 2 physical worker `Connection` độc lập (`Session(bind=conn)`), quan sát `SQLSTATE 23505` / `uq_users_email`, 1 winner + 1 `ConflictError("EMAIL_EXISTS")` không phát sinh recovery `SELECT`, phục hồi cùng `Session` và đối chiếu persistence + `verify_password()` trên `Session` mới.
    2. Đăng ký đồng thời hai email khác nhau: cả hai thành công với production password hashing/verification và salt độc lập.
    3. Vi phạm CHECK thật trên PostgreSQL (`SQLSTATE 23514` / `ck_users_role`): xác minh rollback, không ánh xạ nhầm sang `EMAIL_EXISTS`, phục hồi cùng `Session` và retry hợp lệ thành công.
    4. Lỗi phi-`IntegrityError` thật trên PostgreSQL (`DataError`, `SQLSTATE 22001`): xác minh rollback, phục hồi cùng `Session` và retry hợp lệ thành công.
    *(Chưa kiểm chứng mất kết nối mạng đột ngột hay kết quả `COMMIT` mơ hồ.)*
- **Safety guard unit tests (không cần PostgreSQL thật):** `tests/test_postgres_test_support.py` kiểm thử 80 trường hợp validate URL, `libpq` env guards, xác minh Docker Compose local, đặt tên DB tạm, OID ownership và cleanup bằng mock; chạy độc lập và không cộng vào số ca PostgreSQL integration tests.

#### Điều kiện tiên quyết và an toàn dữ liệu

- PostgreSQL 16 local đang chạy (native loopback hoặc container `db` trong `nhom14-65httt/docker-compose.yml`), môi trường `.venv` đã cài đủ dependencies và `.env` cấu hình URL local hợp lệ (`postgresql://` hoặc `postgresql+psycopg2://` trên `localhost`/`127.0.0.1`/`::1`, không query parameters, không đặt biến ghi đè `libpq` như `PGHOST`, `PGPORT`, `PGDATABASE`, `PGSERVICE`, `PGOPTIONS`, ...).
- Tài khoản PostgreSQL local cần có quyền `CREATE DATABASE` và quyền xóa database tạm do chính fixture tạo (không hướng dẫn cấp `SUPERUSER` hay tự động thay đổi role).
- **Opt-in bắt buộc:** marker `postgresql` đã đăng ký trong `pyproject.toml`; toàn bộ 11 integration modules mặc định bị **skip** nếu `RUN_POSTGRES_TESTS` khác `"1"`. Khi đã opt-in mà sai cấu hình hoặc không xác minh được máy chủ PostgreSQL 16 local, fixture sẽ **fail closed** (không fallback SQLite).
- Phân biệt rõ **Nhóm A** (truy vấn đọc trên cấu hình DB ứng dụng) với **Nhóm B và Nhóm C** (tạo/migrate/ghi/xóa trên từng DB tạm cô lập `viviet_test_<uuid4 hex>`). Không chạy các bài test nhóm B/C lên remote database hoặc ghi dữ liệu Auth test vào database ứng dụng `viviet`.

#### Vòng đời database tạm (`postgres_test_db` & `postgres_migrated_db`)

1. Xác minh opt-in `RUN_POSTGRES_TESTS=1`, validate URL local và danh tính máy chủ PostgreSQL 16 (loopback trực tiếp hoặc xác minh read-only Docker context local + container `db` thuộc đúng Compose project + cổng publish loopback + khớp `inet_server_addr()`).
2. Sinh tên DB tạm duy nhất `viviet_test_<uuid4 hex>` (≤ 63 byte, từ chối mọi tên hệ thống/ứng dụng), chạy `CREATE DATABASE ... TEMPLATE template0` và lưu `oid` từ `pg_database`.
3. `postgres_migrated_db` ràng buộc tạm `settings.DATABASE_URL` trong phạm vi hẹp `MonkeyPatch.context()` để chạy `alembic upgrade head` trên đúng DB tạm rồi khôi phục ngay `settings.DATABASE_URL`.
4. Mỗi test chạy cô lập hoàn toàn ở function scope, đóng hết `Session`/`Connection` trước teardown.
5. Trong `finally`, fixture đóng `test_engine`, xác minh lại `oid` khớp trong `pg_database` rồi chạy `DROP DATABASE` thuần (không dùng `WITH (FORCE)` hay `pg_terminate_backend`). Nếu teardown thất bại do còn kết nối mở, dừng lại và kiểm tra nguyên nhân thay vì xóa cưỡng bức hoặc xóa hàng loạt mọi database `viviet_test_*`.

#### Kiến trúc kiểm thử đồng thời (bài học Commit 30–33)

- Vì engine kiểm thử dùng `NullPool`, mỗi worker phải mở `with engine.connect() as conn:`, thiết lập `SET SESSION statement_timeout` và `SET SESSION lock_timeout` cục bộ trên connection đó (thuộc test harness, không phải global production timeout), đọc `SELECT pg_backend_pid()`, gọi `conn.commit()`, rồi bind `with Session(bind=conn) as session:` để giữ ổn định physical connection và backend PID xuyên suốt service call.
- Tranh chấp khóa hàng (`SELECT ... FOR UPDATE`) được chứng minh xác định bằng `Event`/`Barrier`, listener `before_cursor_execute`/`after_cursor_execute` gắn đúng `Connection`, và truy vấn read-only `pg_blocking_pids()` trên observer connection độc lập, kết hợp xác minh SQLSTATE (`23505`, `23503`, `23514`, `23502`), đối chiếu trạng thái đã commit bằng `Session` mới và đóng toàn bộ worker trước khi gỡ event listener.

#### Lệnh chạy kiểm thử (Makefile và pytest trực tiếp)

Từ thư mục `nhom14-65httt/` với **GNU Make** (trên Windows Git Bash thêm `SHELL=bash` và kích hoạt `.venv` trước, xem [hướng dẫn cài đặt](../../docs/HUONG_DAN_CAI_DAT.md#sử-dụng-gnu-make-và-kiểm-thử-smoke-docker)):

| Lệnh Make | Phạm vi |
| :--- | :--- |
| `make test-infra` | 4 bộ test hạ tầng backend không cần PostgreSQL/Docker |
| `make test-readiness` | Unit & API tests cho database readiness |
| `make test-postgres` | Nhóm A: 2 modules hạ tầng PostgreSQL (`connection`, `readiness`) |
| `make test-postgres-schema` | Nhóm B: `fixture`, `migrations`, `constraints` |
| `make test-postgres-orders` | Nhóm B: `order_idempotency`, `order_transitions` |
| `make test-postgres-reviews` | Nhóm B: `reviews_concurrency` |
| `make test-postgres-preferences` | Nhóm B: `preferences_concurrency` |
| `make test-postgres-tracking` | Nhóm B: `tracking_concurrency` |
| `make test-postgres-auth` | Nhóm C: `auth_registration` (đăng ký đồng thời và rollback) |
| `make test-postgres-core` | Nhóm B: toàn bộ 8 modules Backend Core trong 1 tiến trình pytest (runtime dài) |
| `make test-postgres-all` | Toàn bộ 11 modules PostgreSQL (nhóm A + nhóm B + nhóm C) trong 1 tiến trình pytest (runtime dài) |

Ví dụ chạy focused targets trong Git Bash (từ `nhom14-65httt/`):

```bash
source src/backend/.venv/Scripts/activate
make SHELL=bash test-postgres-schema
make SHELL=bash test-postgres-orders
make SHELL=bash test-postgres-reviews
make SHELL=bash test-postgres-preferences
make SHELL=bash test-postgres-tracking
make SHELL=bash test-postgres-auth
```

*(Các target tổng hợp `test-postgres-core` và `test-postgres-all` tạo và migrate nhiều database tạm tuần tự nên thời gian chạy dài hơn; chỉ nên chạy khi nghiệm thu đợt lớn thay vì mỗi lần sửa nhỏ.)*

Chạy trực tiếp bằng Python khi không có GNU Make (từ `nhom14-65httt/src/backend/`):

```bash
# Git Bash:
source .venv/Scripts/activate
python -m pytest tests/test_postgres_test_support.py -q
python -m pytest tests/ -m "not postgresql" -q
RUN_POSTGRES_TESTS=1 python -m pytest tests/test_postgresql_connection.py tests/test_postgresql_readiness.py -v
RUN_POSTGRES_TESTS=1 python -m pytest tests/test_postgresql_migrations.py tests/test_postgresql_constraints.py -v
RUN_POSTGRES_TESTS=1 python -m pytest tests/test_postgresql_auth_registration.py -v
```

```powershell
# PowerShell:
.\.venv\Scripts\python.exe -m pytest tests/test_postgres_test_support.py -q
$prev = $env:RUN_POSTGRES_TESTS
try {
    $env:RUN_POSTGRES_TESTS = '1'
    .\.venv\Scripts\python.exe -m pytest tests/test_postgresql_auth_registration.py -v
} finally {
    if ($null -eq $prev) { Remove-Item Env:RUN_POSTGRES_TESTS -ErrorAction SilentlyContinue } else { $env:RUN_POSTGRES_TESTS = $prev }
}
```

## Phạm vi dự kiến

- Xác thực và phân quyền khách hàng, chủ quán, quản trị viên.
- Hồ sơ quán, giờ mở cửa, phạm vi phục vụ, thực đơn, nguyên liệu và trạng thái món.
- Giỏ hàng, kiểm tra khả dụng khi đặt, xử lý đơn và lịch sử trạng thái.
- Hồ sơ khẩu vị, lọc ứng viên, gợi ý theo nội dung và giải thích bằng đặc trưng thực.
- Ghi nhận yêu cầu gợi ý, lượt hiển thị, nhấp, đặt và phản hồi; cấp dữ liệu cho ETL/BI.

## Quy tắc nghiệp vụ cần giữ

- Mỗi đơn thuộc một quán; kiểm tra lại giá và khả dụng ở thời điểm đặt.
- Yêu cầu gửi lặp không tạo thêm đơn; chỉ cho phép chuyển trạng thái hợp lệ.
- Chủ quán chỉ xử lý dữ liệu và đơn thuộc quán mình.
- Phải lọc điều kiện bắt buộc trước xếp hạng; không suy diễn nguyên liệu còn thiếu hoặc tự nới điều kiện để đủ 5 gợi ý.
- Phản hồi đánh giá sau đơn hoàn tất; không coi dữ liệu người dùng ViFoodRec là tài khoản khách hàng website.

## Công nghệ và đầu ra khi lập trình

Python >=3.11, FastAPI, SQLAlchemy, PostgreSQL và scikit-learn. Phụ thuộc được khai báo trong `requirements.txt` và `requirements-dev.txt`. Chạy từ thư mục này: `python -m uvicorn app.main:app --reload`; kiểm tra: `python -m pytest tests -q`. Xem [hướng dẫn cài đặt](../../docs/HUONG_DAN_CAI_DAT.md) để tạo môi trường trước khi chạy.

Alembic trong backend quản lý schema. Chạy `python -m alembic current` để kiểm tra revision đang dùng.

Xem [README nhóm](../../README.md), [nguồn dữ liệu](../../docs/NGUON_DU_LIEU.md) và [kế hoạch](../../docs/KE_HOACH_THUC_HIEN.md).

