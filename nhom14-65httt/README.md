# Vị Việt

Website đặt món trực tuyến tích hợp trí tuệ nhân tạo gợi ý ẩm thực Việt Nam.

**Nhóm:** 14, lớp 65HTTT. **Học phần:** Hệ thống kinh doanh thông minh. **Nhánh làm việc:** `nhom14-65httt`.

## Trạng thái hiện tại

Vị Việt đã chạy trên Docker với PostgreSQL 16 và Apache Superset. Nhóm đã kiểm tra luồng từ tạo quán, duyệt quán, đăng món và đặt đơn COD đến hoàn tất giao hàng, chấm sao và đối soát doanh thu. Bài thử dùng dữ liệu mô phỏng riêng. Nhóm còn cần thu thập đánh giá mù từ người dùng thực tế.

Trong [bài đo API gợi ý](docs/BAO_CAO_HIEU_NANG_AI.md) trên máy phát triển với 10 khách đồng thời, 100/100 yêu cầu trả về đủ 5 món. Thời gian phản hồi p95 đạt **972,22 ms**, dưới mục tiêu 2 giây.

**[Chạy dự án](#lấy-tài-liệu-và-chạy-dự-án)** · **[Demo ba vai trò](docs/HUONG_DAN_DEMO.md)** · **[Sơ đồ kiến trúc](docs/KIEN_TRUC.md)** · **[Kết quả kiểm thử](docs/TIEN_DO_TRIEN_KHAI.md)**

| Vai trò | Luồng sử dụng |
| --- | --- |
| Khách hàng | Khai báo khẩu vị tại `/onboarding/taste`, chọn vị trí, xem gợi ý hoặc tìm món ở `/search`. Kiểm tra giỏ một quán tại `/cart`, đặt COD ở `/checkout`, theo dõi đơn và xem lại đánh giá ở `/orders`. Trang `/menu-items/:id` hiển thị điểm trung bình và nhận xét ẩn danh. |
| Chủ quán | Tạo hồ sơ và bật nhận đơn tại `/vendor/profile`, quản lý thực đơn tại `/vendor/menu`, xử lý từng đơn tại `/vendor/orders` và xem thống kê ở `/vendor/stats`. |
| Quản trị viên | Duyệt hoặc tạm ngừng quán tại `/admin/restaurants`, quản lý món chuẩn và nguyên liệu, xem tổng quan tại `/admin/dashboard` và kiểm tra dữ liệu ở `/admin/data-quality`. |

Chủ quán có thể chọn ảnh JPEG, PNG hoặc WebP từ máy, xem trước và [tải lên Cloudinary](docs/HUONG_DAN_CAI_DAT.md#cấu-hình-ảnh-món-với-cloudinary). Dự án cũng có 8 ảnh minh họa AI và hỗ trợ liên kết HTTPS.

Đơn lưu tên và giá món tại thời điểm mua. Khi mất phản hồi, khách gửi lại cùng [khóa chống trùng](src/backend/README.md#api-đơn-cod-và-idempotency). Chủ quán cập nhật trạng thái và lịch sử trong cùng giao dịch. Báo cáo đối chiếu từng dòng đơn với lần nhấp gợi ý phù hợp gần nhất theo [danh mục sự kiện](docs/EVENT_CATALOG.md).

## Dữ liệu demo

Để xem dữ liệu local: sau migration, chạy `python -m scripts.seed` trong `src/backend/`. Bộ hiện tại có 14 quán/14 tài khoản chủ quán và 116 món bán, dùng tên/địa chỉ theo khảo sát, các tài khoản/tọa độ/giờ/biến thể là mô phỏng. Bộ `[Demo]` cũ đã được xóa theo yêu cầu. Chạy lại giữ nguyên dữ liệu đã sửa; tìm tại **21.0100, 105.8255**, bán kính **5 km**. Xem [hướng dẫn dữ liệu local](src/database/seed/README.md#4-cách-nạp-dữ-liệu-vào-cơ-sở-dữ-liệu). Đây chưa phải quán đối tác hoặc dữ liệu đánh giá AI/BI.

## Vấn đề và mục tiêu

Hỗ trợ khách lựa chọn món Việt phù hợp khẩu vị và điều kiện phục vụ, thực hiện đặt món trong cùng website; kết nối dữ liệu tương tác với đơn hàng để chủ quán hiểu nhu cầu và chất lượng phục vụ. Các giả thuyết về khó khăn lựa chọn sẽ được kiểm chứng bằng khảo sát.

Xem [phân công của nhóm](danhsachnhom.md) và [các mục còn cần xác nhận trước khi nộp](docs/CHECKLIST_NOP_BAI.md).

## Phạm vi bản mẫu

- Thử nghiệm tại một khu vực quanh trường ở Hà Nội; bán kính tìm kiếm mặc định 5 km, đồng thời phải thỏa phạm vi phục vụ của quán.
- Mỗi đơn thuộc một quán; quán tự giao, khách thanh toán khi nhận món.
- Chỉ quán tham gia hệ thống được nhận đơn qua website. Bản đồ hỗ trợ vị trí và chỉ đường; dữ liệu địa điểm không thay thế thực đơn.
- Gợi ý theo nội dung kết hợp khẩu vị, vị trí, khả dụng và phản hồi đã có; có phương án đối chứng để đánh giá.
- BI tập trung hành vi chọn món, phễu hiển thị–nhấp–đặt và trạng thái đơn.
- [Hôm nay nấu gì?](docs/GOI_Y_TU_NAU.md) tại `/recipes` gợi ý công thức theo nguyên liệu sẵn có và thời gian nấu. Sau khi đăng nhập, khách có thể dùng Gemini để đọc ảnh hoặc tách nguyên liệu và thời gian từ câu tiếng Việt. Khách có thể xem nguyên liệu cần thêm, các bước nấu và tìm quán gần mình.
- Chatbot, lọc cộng tác, thanh toán trực tuyến và điều phối tài xế là hướng mở rộng.

## Dữ liệu và công nghệ

Vị Việt dùng 4.000 công thức ViFoodRec cho tính năng tự nấu và chọn 100 trong số đó làm món chuẩn để liên kết với thực đơn. Xem [cách nạp và kiểm tra nguồn](src/database/vifoodrec/README.md). Chủ quán có thể chọn món chuẩn khi tạo hoặc sửa món bán. Giá, nguyên liệu thực tế và trạng thái bán do từng quán quản lý.

| Thành phần | Công nghệ | Tình trạng |
| :--- | :--- | :--- |
| Giao diện web | React/Vite/TypeScript | Có tìm món, đặt đơn, đánh giá, quản lý quán và báo cáo quản trị |
| API nghiệp vụ và dịch vụ gợi ý | FastAPI/Python | Có auth, hồ sơ/duyệt quán, thực đơn vendor, catalog admin, tìm món/quán theo chữ và khoảng cách, đơn COD, khẩu vị, tracking và API gợi ý, ETL đối soát và 9 KPI |
| Cơ sở dữ liệu | PostgreSQL và SQLite | Alembic `009` gồm 19 bảng và 8 view BI. Đã kiểm tra bản `009` trên SQLite và bản `008` trên PostgreSQL 16 |
| Xử lý đặc trưng và gợi ý | Python, NumPy | Có xếp hạng, giải thích và [đánh giá mù theo Precision@5](src/backend/README.md#đánh-giá-mù-gợi-ý) tại `/evaluation` |
| Báo cáo phân tích | Power BI, Apache Superset | [Dashboard Superset](docs/HUONG_DAN_CAI_DAT.md#docker-và-apache-superset) đọc 8 view PostgreSQL. Xem [đối soát 9 KPI](docs/DOI_SOAT_BI.md) và [cách cập nhật báo cáo mẫu](src/database/powerbi/README.md) |

Yêu cầu Python >=3.11; Node.js 20.19+, 22.12+ hoặc 24+ theo `engines` frontend. Frontend có `package-lock.json`; phụ thuộc backend nằm trong `src/backend/requirements*.txt`.

## Các tài liệu và thư mục

| Đường dẫn | Mục đích |
| :--- | :--- |
| [danhsachnhom.md](danhsachnhom.md) | Thông tin thành viên, phân công dự kiến, môi trường và hướng dẫn lấy tài liệu |
| [docs/De_cuong_Vi_Viet.docx](docs/De_cuong_Vi_Viet.docx) | Đề cương project |
| [docs/NGUON_DU_LIEU.md](docs/NGUON_DU_LIEU.md) | Nguồn dữ liệu và quy tắc chuẩn bị |
| [docs/KE_HOACH_THUC_HIEN.md](docs/KE_HOACH_THUC_HIEN.md) | Lộ trình và tiêu chí đánh giá |
| [docs/DANH_GIA_MU.md](docs/DANH_GIA_MU.md) | Chuẩn bị 30 người × 5 tình huống, kiểm tra tiến độ và xuất báo cáo Precision@5 |
| [docs/THIET_KE_CAU_TRUC.md](docs/THIET_KE_CAU_TRUC.md) | Thiết kế ban đầu và thứ tự triển khai |
| [docs/CHECKLIST_NOP_BAI.md](docs/CHECKLIST_NOP_BAI.md) | Các mục cần kiểm tra trước nộp |
| [docs/ERD.md](docs/ERD.md) | Sơ đồ 15 bảng OLTP và bảng phiếu đánh giá mù, quan hệ và quy tắc xóa |
| [docs/TU_DIEN_DU_LIEU.md](docs/TU_DIEN_DU_LIEU.md) | Từng cột, kiểu, mặc định, ràng buộc và giới hạn kiểm tra |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Hợp đồng API auth và nghiệp vụ, gồm tracking; JWT, mã lỗi và giới hạn refresh |
| [src/backend/README.md](src/backend/README.md) | Cài đặt API, nghiệp vụ và kiểm thử backend |
| [src/frontend/README.md](src/frontend/README.md) | Màn hình, luồng thao tác và kiểm thử frontend |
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

