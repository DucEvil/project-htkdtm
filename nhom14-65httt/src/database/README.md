# Cơ sở dữ liệu Vị Việt

Xem [hướng dẫn Docker và Superset](../../docs/HUONG_DAN_CAI_DAT.md#docker-và-apache-superset) để mở dashboard trực tiếp trên PostgreSQL. Superset dùng cùng 8 view với Power BI, có database riêng để lưu dashboard và tài khoản quản trị.

Alembic quản lý schema tại `src/backend/alembic/versions/`. Revision `009` có 19 bảng gồm 15 bảng giao dịch gốc, `blind_evaluations`, `cooking_recipes`, `recipe_search_daily` và `recipe_ai_usage`. Nhóm giữ nguyên 8 view phân tích. Xem [hướng dẫn ETL và định nghĩa KPI](bi/README.md) cùng [hướng dẫn Power BI](powerbi/README.md).

## Thực đơn và nhận đơn

Từ revision `009`, cột `restaurants.menu_reference` lưu nguồn, ngày ghi nhận và khung giờ công bố. Khi chủ quán bật nhận đơn, hệ thống dùng giờ phục vụ trong hồ sơ quán. Hai mốc giờ trùng nhau cho phép nhận đơn cả ngày.

Quán phải được duyệt và bật nhận đơn tại `/vendor/profile`. Khách có thể đặt món đang bán trong bán kính phục vụ. Chủ quán đăng nhập bằng tài khoản đã liên kết để xác nhận và xử lý đơn tại `/vendor/orders`. Trang đặt món dùng chung một giao diện cho các nguồn thực đơn. Cờ `is_simulated` được giữ để đối soát số liệu.

Dữ liệu của bản local được giữ trong SQLite. Chạy `python -m alembic upgrade head` từ `src/backend` khi nâng cấp một cơ sở dữ liệu khác. Lệnh chỉ cập nhật cấu trúc, không tạo thêm quán hoặc món.

## Dữ liệu giao dịch hiện có

[ERD](../../docs/ERD.md) mô tả đủ 15 bảng và 24 khóa ngoại của revision `001`. [Từ điển dữ liệu](../../docs/TU_DIEN_DU_LIEU.md) ghi từng cột, kiểu, NULL, mặc định, khóa, CHECK, index và những kiểm tra thuộc ORM/service.

| Nhóm | Thực thể chính |
| :--- | :--- |
| Tài khoản và khẩu vị | User, Preference |
| Quán và người quản lý | Restaurant, RestaurantMembership |
| Món và nguyên liệu | CanonicalDish, MenuItem, Ingredient, MenuItemIngredient |
| Giao dịch | Order, OrderItem, OrderStatusHistory |
| Đánh giá món đã mua | Review |
| Gợi ý và hành vi | RecommendationRequest, RecommendationImpression, InteractionEvent |

`CanonicalDish` là món chuẩn; `MenuItem` là món bán cụ thể tại một quán. Lưu thông tin món tại thời điểm đặt để dữ liệu đơn không thay đổi theo lần cập nhật thực đơn sau đó. Sự kiện cần mã duy nhất và thời điểm để chống đếm trùng, đối soát và hạn chế sử dụng dữ liệu tương lai.

## Dữ liệu phân tích

| Bảng Fact | Mức chi tiết một dòng | Số đo hoặc thuộc tính chính |
| :--- | :--- | :--- |
| Fact_OrderItem | Một mục món trong một đơn | Số lượng, mã đơn, cờ hoàn tất, liên kết quy thuộc gợi ý khi có |
| Fact_RecImpression | Một món trong một yêu cầu gợi ý | Thời điểm hiển thị, thứ hạng, cờ nhấp/thêm giỏ và phiên bản thuật toán |
| Fact_Session | Một phiên theo tài khoản và mã phiên | Cờ tương tác, đơn hàng, quy thuộc và đủ thời gian quan sát |
| Fact_Review | Một đánh giá | Món, quán, ngày đánh giá và số sao |

Các chiều dùng chung: ngày, người dùng đã ẩn danh, quán và món; có thể bổ sung khu vực, thuật toán khi cần. Đếm đơn bằng `OrderID` duy nhất, không lấy số dòng món làm số đơn.

## Định nghĩa KPI

- CTR gợi ý: số lượt hiển thị có ít nhất một lần nhấp chia tổng lượt hiển thị hợp lệ.
- Tỷ lệ phiên đặt từ gợi ý tính trên các phiên có hiển thị đã đủ 30 phút quan sát sau lần hiển thị hoặc nhấp cuối.
- Quy thuộc: lần nhấp cùng món bán gần nhất trước đặt trong 30 phút, cùng phiên; loại đơn hủy/từ chối, chờ cửa sổ quan sát kết thúc trước khi chốt.
- Theo dõi riêng tỷ lệ đơn hoàn tất, lý do từ chối và món được xem nhiều nhưng ít được đặt; các chênh lệch quan sát không tự chứng minh quan hệ nhân quả.

## Tài liệu và vận hành

- ERD/từ điển dữ liệu F.7 đã có theo revision `001`; cần cập nhật cùng mỗi revision mở rộng.
- Xem [hướng dẫn cài đặt](../../docs/HUONG_DAN_CAI_DAT.md) để nâng schema lên `009`.
- Seed có phân biệt dữ liệu mô phỏng và dữ liệu thật.
- Xem [hướng dẫn nạp dữ liệu](seed/README.md).
- Chạy `python -m app.etl.run_etl` trong `src/backend` để đối soát và xem 9 KPI.

Không đưa thông tin giao hàng chi tiết vào dashboard công khai. Xem [nguồn dữ liệu](../../docs/NGUON_DU_LIEU.md), [kế hoạch đánh giá](../../docs/KE_HOACH_THUC_HIEN.md) và [README nhóm](../../README.md).

