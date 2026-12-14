# Vị Việt

Website đặt món trực tuyến tích hợp trí tuệ nhân tạo gợi ý ẩm thực Việt Nam.

**Nhóm:** 14, lớp 65HTTT. **Học phần:** Hệ thống kinh doanh thông minh. **Nhánh làm việc:** `nhom14-65httt`.

## Trạng thái hiện tại

Bổ sung ảnh món theo yêu cầu: giữ 8 ảnh minh họa AI, bỏ ảnh thử lấy từ web. Chủ quán có thể chọn file JPEG/PNG/WebP từ máy, xem trước và tải lên Cloudinary trong biểu mẫu thêm/sửa món; vẫn hỗ trợ URL HTTPS. Cần migration `002` và ba biến Cloudinary phía backend; xem [hướng dẫn cấu hình](docs/HUONG_DAN_CAI_DAT.md#cấu-hình-ảnh-món-với-cloudinary) và [hướng dẫn frontend](src/frontend/README.md#ảnh-món-tại-quán).

Ứng dụng có giao diện khách hàng, chủ quán, quản trị viên, gợi ý món, tracking, đánh giá mù, ETL và dashboard. Xem [tiến độ triển khai](docs/TIEN_DO_TRIEN_KHAI.md) và [thiết kế cấu trúc](docs/THIET_KE_CAU_TRUC.md).

Thông tin thành viên được ghi tại [danhsachnhom.md](danhsachnhom.md). Cần hoàn thiện các trường đang đánh dấu trước khi xác nhận hồ sơ nộp đầy đủ.

Phần đơn hàng đã có API COD, snapshot giá, chống gửi lặp và chuyển trạng thái/lịch sử cùng transaction (F.10.4–F.10.5). Customer có thể gửi đánh giá món trong đơn completed qua API F.10.6; giao diện đơn customer đã có ở F.12.6, ReviewForm đã nối ở F.12.7 cho đơn completed. Xem [README backend](src/backend/README.md#api-đơn-cod-và-idempotency).

Customer có thể lưu năm câu trả lời khẩu vị qua API F.10.7 và màn hình `/onboarding/taste` ở F.12.1; mở từ tài khoản, bỏ qua không tạo hồ sơ. Trang chủ đã gọi API `/api/v1/recommendations/` và nối tracking cho hiển thị thực tế, nhấp, thêm giỏ, phản hồi và phiên. Queue tách theo tài khoản/phiên, giữ UUID khi retry; backend chỉ tính hiển thị khi nhận `impression`. Xem [danh mục sự kiện](docs/EVENT_CATALOG.md). Báo cáo BI đối chiếu từng dòng đơn với lượt hiển thị dẫn đến lần nhấp cuối. Đánh giá người dùng còn cần hoàn thiện.

Frontend F.11.1 đã có types và tám hàm gọi API đọc quán, món, danh mục, tìm kiếm. F.12.2 có `/search`; F.12.3 có trang quán/thực đơn `/restaurants/:id` và chi tiết món `/menu-items/:id`. F.12.4 có giỏ một quán `/cart`; F.12.5 có `/checkout` customer tạo đơn COD, xác nhận giá/địa chỉ/tọa độ và retry cùng key khi mất phản hồi. F.12.6 thêm lịch sử/chi tiết và hủy đơn customer tại /orders, /orders/:id. F.12.7 bổ sung đánh giá món đã mua trong đơn completed; trang chủ, tìm kiếm và thanh toán dùng chung bộ tra cứu địa chỉ và ghim vị trí trên bản đồ. Xem [README frontend](src/frontend/README.md#checkout-cod--f125).

F.11.2 bổ sung types và bảy hàm gọi API khách hàng: khẩu vị, đơn COD và đánh giá món đã mua. Dùng phiên đăng nhập hiện có, giữ key khi gửi lại đơn; các màn hình nghiệp vụ sẽ tích hợp ở F.12.

F.11.3 bổ sung types quản lý và 15 hàm API chủ quán cho hồ sơ, thực đơn và xử lý đơn. Xem [API vendor frontend](src/frontend/README.md#api-chủ-quán-đã-chuẩn-bị--f113); hồ sơ vendor có ở /vendor/profile (F.12.8), thực đơn ở /vendor/menu với tạo/sửa món, chọn nguyên liệu thực tế và ngừng bán (F.12.9). Chủ quán xử lý đơn tại `/vendor/orders`.

F.11.4 bổ sung 11 hàm API quản trị để duyệt/tạm ngừng quán và quản lý món chuẩn/nguyên liệu, kèm types và kiểm thử. Xem [API admin frontend](src/frontend/README.md#api-quản-trị-đã-chuẩn-bị--f114) và trang tổng quan `/admin/dashboard`.

## Dữ liệu demo

Để xem dữ liệu local: sau migration, chạy `python -m scripts.seed` trong `src/backend/`. Bộ hiện tại có 14 quán/14 tài khoản chủ quán và 116 món bán, dùng tên/địa chỉ theo khảo sát, các tài khoản/tọa độ/giờ/biến thể là mô phỏng. Bộ `[Demo]` cũ đã được xóa theo yêu cầu. Chạy lại giữ nguyên dữ liệu đã sửa; tìm tại **21.0100, 105.8255**, bán kính **5 km**. Xem [hướng dẫn dữ liệu local](src/database/seed/README.md#4-cách-nạp-dữ-liệu-vào-cơ-sở-dữ-liệu). Đây chưa phải quán đối tác hoặc dữ liệu đánh giá AI/BI.

## Vấn đề và mục tiêu

Hỗ trợ khách lựa chọn món Việt phù hợp khẩu vị và điều kiện phục vụ, thực hiện đặt món trong cùng website; kết nối dữ liệu tương tác với đơn hàng để chủ quán hiểu nhu cầu và chất lượng phục vụ. Các giả thuyết về khó khăn lựa chọn sẽ được kiểm chứng bằng khảo sát.

Hệ thống dự kiến phục vụ ba vai trò:

| Vai trò | Chức năng chính dự kiến |
| :--- | :--- |
| Khách hàng | Khai báo khẩu vị, chọn vị trí, tìm món và quán, nhận gợi ý có lý do, đặt món, theo dõi đơn và phản hồi |
| Chủ quán | Quản lý hồ sơ, giờ mở cửa, thực đơn, nguyên liệu, phạm vi phục vụ, trạng thái món và đơn hàng |
| Quản trị viên | Duyệt quán, quản lý danh mục, tài khoản, chất lượng dữ liệu và dashboard toàn hệ thống |

## Phạm vi bản mẫu

- Thử nghiệm tại một khu vực quanh trường ở Hà Nội; bán kính tìm kiếm mặc định 5 km, đồng thời phải thỏa phạm vi phục vụ của quán.
- Mỗi đơn thuộc một quán; quán tự giao, khách thanh toán khi nhận món.
- Chỉ quán tham gia hệ thống được nhận đơn qua website. Bản đồ hỗ trợ vị trí và chỉ đường; dữ liệu địa điểm không thay thế thực đơn.
- Gợi ý theo nội dung kết hợp khẩu vị, vị trí, khả dụng và phản hồi đã có; có phương án đối chứng để đánh giá.
- BI tập trung hành vi chọn món, phễu hiển thị–nhấp–đặt và trạng thái đơn.
- Công thức tự nấu, chatbot, lọc cộng tác, thanh toán trực tuyến và điều phối tài xế là hướng mở rộng.

## Dữ liệu và công nghệ dự kiến

Danh mục ViFoodRec gồm 100 công thức được chọn từ 4.000 dòng gốc. Xem [cách nạp và kiểm tra nguồn](src/database/vifoodrec/README.md). Chủ quán có thể chọn món chuẩn khi tạo hoặc sửa món bán. Giá, nguyên liệu thực tế và trạng thái bán do từng quán quản lý.

| Thành phần | Công nghệ dự kiến | Tình trạng |
| :--- | :--- | :--- |
| Giao diện web | React/Vite/TypeScript | Có tìm món, đặt đơn, đánh giá, quản lý quán và báo cáo quản trị |
| API nghiệp vụ và dịch vụ gợi ý | FastAPI/Python | Có auth, hồ sơ/duyệt quán, thực đơn vendor, catalog admin, tìm món/quán theo chữ và khoảng cách, đơn COD, khẩu vị, tracking và API gợi ý, ETL đối soát và 9 KPI |
| Cơ sở dữ liệu | PostgreSQL và SQLite | Alembic `006` gồm 16 bảng và 8 view BI. Đã thử bản `006` trên PostgreSQL 16 và SQLite |
| Xử lý đặc trưng và gợi ý | Python, NumPy | Có xếp hạng, giải thích và [đánh giá mù theo Precision@5](src/backend/README.md#đánh-giá-mù-gợi-ý) tại `/evaluation` |
| Báo cáo phân tích | Power BI, Apache Superset | [Dashboard Superset](docs/HUONG_DAN_CAI_DAT.md#docker-và-apache-superset) đọc 8 view PostgreSQL. Có [báo cáo mẫu và hướng dẫn cập nhật DAX](src/database/powerbi/README.md) cho revision `005` |

Yêu cầu Python >=3.11; Node.js 20.19+, 22.12+ hoặc 24+ theo `engines` frontend. Frontend có `package-lock.json`; phụ thuộc backend nằm trong `src/backend/requirements*.txt`.

## Các tài liệu và thư mục

| Đường dẫn | Mục đích |
| :--- | :--- |
| [danhsachnhom.md](danhsachnhom.md) | Thông tin thành viên, phân công dự kiến, môi trường và hướng dẫn lấy tài liệu |
| [docs/De_cuong_Vi_Viet.docx](docs/De_cuong_Vi_Viet.docx) | Đề cương project |
| [docs/NGUON_DU_LIEU.md](docs/NGUON_DU_LIEU.md) | Nguồn dữ liệu và quy tắc chuẩn bị |
| [docs/KE_HOACH_THUC_HIEN.md](docs/KE_HOACH_THUC_HIEN.md) | Lộ trình và tiêu chí đánh giá |
| [docs/CHECKLIST_NOP_BAI.md](docs/CHECKLIST_NOP_BAI.md) | Các mục cần kiểm tra trước nộp |
| [docs/ERD.md](docs/ERD.md) | Sơ đồ 15 bảng OLTP và bảng phiếu đánh giá mù, quan hệ và quy tắc xóa |
| [docs/TU_DIEN_DU_LIEU.md](docs/TU_DIEN_DU_LIEU.md) | Từng cột, kiểu, mặc định, ràng buộc và giới hạn kiểm tra |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Hợp đồng API auth và nghiệp vụ, gồm tracking; JWT, mã lỗi và giới hạn refresh |
| [src/backend/README.md](src/backend/README.md) | Phạm vi backend dự kiến |
| [src/frontend/README.md](src/frontend/README.md) | Phạm vi frontend dự kiến |
| [src/database/README.md](src/database/README.md) | Phạm vi dữ liệu giao dịch và BI |

## Lấy tài liệu và chạy dự án

Tại thư mục repository đã clone, sau khi xử lý các thay đổi đang làm dở:

```bash
git checkout nhom14-65httt
git pull --ff-only origin nhom14-65httt
```

Từ thư mục `nhom14-65httt`, bật Docker Desktop rồi chạy ứng dụng cùng PostgreSQL và Apache Superset.

```powershell
python scripts/setup_docker.py
docker compose --profile bi up -d --build --wait --wait-timeout 240
```

Mặc định, [giao diện](http://127.0.0.1:5173) dùng cổng 5173, [API](http://127.0.0.1:8000/docs) dùng 8000 và [Superset](http://127.0.0.1:8088/superset/dashboard/vi-viet/) dùng 8088. Có thể đổi cổng trong `.env`. Tài khoản Superset là `admin`, mật khẩu ban đầu lưu riêng trong `.runtime/superset/admin`. Xem [hướng dẫn cấu hình và kiểm tra](docs/HUONG_DAN_CAI_DAT.md#docker-và-apache-superset).

## Cập nhật và nộp bài

Chỉ thêm hoặc sửa tệp bên trong `nhom14-65httt/`, làm việc trên nhánh cùng tên. Kiểm tra thay đổi trước khi commit:

```bash
git status
git add nhom14-65httt/
git diff --cached --stat
git commit -m "docs(nhom14-65httt): cap nhat tai lieu Vi Viet"
git push origin nhom14-65httt
```

Khi nộp PR, đích là `oanhcuongdo/project-htkdtm:main`, nguồn là `DucEvil/project-htkdtm:nhom14-65httt`. Nhóm không tự gộp vào nhánh chung; giảng viên kiểm duyệt theo quy định repository. Không đưa `.env`, khóa API, gói phụ thuộc hoặc tệp nén lớn lên Git.

