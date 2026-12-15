# Kiến trúc Vị Việt

Vị Việt dùng một ứng dụng FastAPI chia theo nghiệp vụ. Khách hàng, chủ quán và quản trị viên dùng chung giao diện React. PostgreSQL lưu giao dịch và cung cấp các view cho báo cáo. Sơ đồ mô tả cấu hình [Docker Compose](../docker-compose.yml) của nhóm ở bản Alembic `008`.

## 1. Thành phần và kết nối

```mermaid
flowchart LR
    Browser["Trình duyệt<br/>Khách · Chủ quán · Quản trị"] --> Web["React + Vite<br/>frontend:5173"]
    Web -->|"/api/v1 và /health"| Api["FastAPI<br/>backend:8000"]
    Browser -->|Tra địa chỉ| Photon["Photon"]
    Api -->|Ảnh món| Cloud["Cloudinary"]
    Api -->|Ảnh hoặc mô tả theo yêu cầu| Gemini["Google Gemini"]
    Api -->|SQLAlchemy| DB[("PostgreSQL 16<br/>db:5432 · 19 bảng")]
    DB --> Views["8 view phân tích"]
    DB --> Check["Đối soát và kiểm tra chất lượng"]
    Views --> Check
    Views -->|vv_reader| BI["Apache Superset<br/>superset:8088"]
    Views --> PBI["Power BI Desktop"]
    BI --> Meta[("vv_superset<br/>cấu hình báo cáo")]
```

Các cổng trong sơ đồ là cổng bên trong Docker. Tra địa chỉ truy cập trên máy bằng `docker compose --profile bi ps`. Profile `bi` bổ sung Superset. Power BI Desktop kết nối từ máy người dùng qua cổng PostgreSQL đã công bố.

| Thành phần | Trách nhiệm và điểm vào mã nguồn |
| --- | --- |
| Web | [router.tsx](../src/frontend/src/router.tsx) tách trang công khai và trang theo vai trò. [App.tsx](../src/frontend/src/App.tsx) quản lý phiên và ghi nhận tương tác. [Vite](../src/frontend/vite.config.ts) chuyển tiếp API cùng nguồn. |
| API | [main.py](../src/backend/app/main.py) đăng ký các router. [auth](../src/backend/app/auth/) xác thực JWT. Backend kiểm tra vai trò và quyền với từng quán hoặc đơn, kể cả khi người dùng nhập trực tiếp URL. |
| Giao dịch | [restaurants](../src/backend/app/restaurants/), [menu](../src/backend/app/menu/), [orders](../src/backend/app/orders/) và [reviews](../src/backend/app/reviews/) quản lý dữ liệu dùng chung cho ba vai trò. |
| Gợi ý và tương tác | [ai](../src/backend/app/ai/) chọn và xếp hạng món. [tracking](../src/backend/app/tracking/) nhận các sự kiện gắn với phiên, món và lần gợi ý. |
| Tự nấu | [recipes](../src/backend/app/recipes/) xếp hạng công thức theo nguyên liệu. [Bộ nhập](../src/backend/scripts/load_recipes.py) và bộ đếm lượt tìm theo ngày độc lập với đơn hàng, khẩu vị và lượt hiển thị món bán. |
| Báo cáo | [etl](../src/backend/app/etl/) chạy [SQL đối soát và KPI](../src/database/bi/). [Superset](../src/database/superset/) cấu hình quyền đọc, tập dữ liệu, biểu đồ và bộ lọc. |

## 2. Một đơn hàng đi qua hệ thống như thế nào?

```mermaid
sequenceDiagram
    participant V as Chủ quán
    participant A as Quản trị viên
    participant C as Khách hàng
    participant S as FastAPI
    participant D as PostgreSQL
    V->>S: Tạo hồ sơ quán
    S->>D: Lưu quán chờ duyệt và liên kết chủ quán
    A->>S: Duyệt quán
    V->>S: Bật nhận đơn, mở bán món
    C->>S: Đặt COD kèm giá đã xem và khóa chống trùng
    S->>D: Kiểm tra quán, địa chỉ, món, giá và lưu đơn
    S-->>C: Trả mã đơn và tổng tiền
    loop Mỗi lần chủ quán chuyển trạng thái
        V->>S: Xác nhận thao tác
        S->>D: Cập nhật trạng thái và ghi lịch sử cùng giao dịch
        V->>S: Đọc lại đơn để hiển thị trạng thái hiện tại
    end
    C->>S: Chấm sao cho món trong đơn đã hoàn tất
    S->>D: Lưu một đánh giá cho mỗi cặp đơn và món
    S-->>C: Trả đánh giá đã lưu
```

- Món chuẩn lưu đặc trưng dùng để gợi ý. Món bán tại quán có giá, hình ảnh, nguyên liệu thực tế và trạng thái riêng. Ảnh tải lên đi qua backend, khóa Cloudinary chỉ cấu hình phía máy chủ.
- Một giỏ thuộc một quán. Khi gửi lại cùng đơn sau lỗi mạng, frontend giữ nguyên nội dung và khóa chống trùng. Tên và giá được chụp lại lúc đặt để hóa đơn cũ vẫn đúng khi thay đổi thực đơn.
- Luồng giao thành công đi từ `pending` → `confirmed` → `preparing` → `delivering` → `completed`. Khi còn chờ xác nhận, khách có thể hủy hoặc chủ quán có thể từ chối kèm lý do.
- Người mua xem lại đánh giá trong chi tiết đơn. Trang món công khai hiển thị điểm, nội dung và thời gian, ẩn danh tính người mua. Xem [hợp đồng API](API_CONTRACT.md) và [sơ đồ dữ liệu](ERD.md).

## 3. Từ gợi ý tới báo cáo

1. [Dịch vụ gợi ý](../src/backend/app/ai/service.py) lọc theo khả năng phục vụ, vị trí và ràng buộc khẩu vị. Khi có hồ sơ, hệ thống chấm điểm, đa dạng hóa và giải thích kết quả. Khi chưa khai báo khẩu vị, hệ thống dùng phương án khám phá.
2. Việc trả danh sách tạo bản ghi gợi ý. Frontend gửi `impression` khi ít nhất 50% thẻ nằm trong vùng nhìn thấy của tab đang hiện. Các sự kiện nhấp, thêm giỏ và phản hồi dùng chung thông tin phiên. Xem [danh mục sự kiện](EVENT_CATALOG.md).
3. Với đơn hợp lệ, hệ thống đối chiếu từng dòng món với lần nhấp sau hiển thị gần nhất của cùng người, phiên và món trong 30 phút trước khi đặt. Một đơn có thể chứa cả món được gợi ý và món khách tự tìm.
4. [Các view BI](../src/database/bi/README.md) gồm bốn chiều ngày, người dùng, quán, món và bốn bảng sự kiện dạng view cho dòng đơn, lượt gợi ý, phiên, đánh giá. Lệnh ETL so sánh nguồn với view, kiểm tra chất lượng và tính 9 KPI trực tiếp trên dữ liệu hiện có.
5. Superset dùng tài khoản `vv_reader` để đọc 8 view. Cấu hình biểu đồ và tài khoản BI nằm trong cơ sở dữ liệu riêng `vv_superset`. Hai thẻ đơn và doanh thu loại dữ liệu mô phỏng. Các biểu đồ danh mục tính cả dữ liệu mô phỏng.

Đánh giá món sau mua, phản hồi về gợi ý và [đánh giá mù](../src/backend/README.md#đánh-giá-mù-gợi-ý) phục vụ ba mục đích khác nhau. Điểm sao của món không được dùng làm kết quả Precision@5.

## 4. Vận hành

- [Alembic](../src/backend/alembic/versions/) quản lý thay đổi cấu trúc. Compose chờ PostgreSQL sẵn sàng, chạy migration rồi mở API. `/health` kiểm tra tiến trình và `/ready` kiểm tra kết nối dữ liệu.
- SQLite chạy cục bộ và PostgreSQL trong Compose có dữ liệu độc lập. Dùng cùng một môi trường cho cả ba vai trò và báo cáo khi trình diễn.
- Xem [hướng dẫn cài đặt](HUONG_DAN_CAI_DAT.md), [kịch bản demo](HUONG_DAN_DEMO.md) và [tiến độ kiểm thử](TIEN_DO_TRIEN_KHAI.md).
