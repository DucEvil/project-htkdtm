# Danh sách nhóm và phân công nhiệm vụ

## 1. Thông tin chung

- **Tên nhóm và nhánh làm việc:** `nhom14-65httt`.
- **Học phần:** Hệ thống kinh doanh thông minh.
- **Lớp của nhóm:** 65HTTT.
- **Tên đề tài:** Xây dựng website đặt món trực tuyến tích hợp trí tuệ nhân tạo gợi ý ẩm thực Việt Nam.
- **Tên website:** Vị Việt.
- **Giảng viên hướng dẫn:** TS. Đỗ Oanh Cường.
- **Trường:** Trường Đại học Thuỷ Lợi, Khoa Công nghệ thông tin.
- **Giai đoạn hiện tại** là nghiệm thu ứng dụng và hoàn thiện hồ sơ bàn giao.

## 2. Danh sách thành viên

Nhóm 14 gồm 4 thành viên theo [đề cương](docs/De_cuong_Vi_Viet.docx). Xem [bảng phân công chi tiết](docs/THIET_KE_CAU_TRUC.md#c-bảng-trách-nhiệm-từng-nhóm-file) để tra cứu người phụ trách từng phần.

| STT | Họ và tên | Mã sinh viên | Lớp sinh hoạt | Vai trò | Nhiệm vụ phân công dự kiến | Tỷ lệ đóng góp (%) | Email |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Đinh Văn Mạnh | 2351106536 | 65HTTT | Nhóm trưởng | Điều phối nhóm, phát triển backend lõi, xác thực và đơn hàng. Phụ trách Docker, PostgreSQL, sơ đồ dữ liệu, từ điển dữ liệu và các view BI. |   | 2351106536@e.tlu.edu.vn |
| 2 | Đỗ Đình Đức | 2351106510 | 65HTTT | Thành viên | Xây dựng giao diện React cho khách hàng, chủ quán và quản trị viên. Tích hợp API và ghi nhận sự kiện trên trình duyệt. |   | 2351106510@e.tlu.edu.vn |
| 3 | Phạm Hồng Thái | 2351160551 | 65HTTT | Thành viên | Phát triển API quản lý quán, thực đơn, tìm kiếm theo vị trí, đánh giá, quản trị và tiếp nhận sự kiện. Phụ trách ETL, kiểm tra và đối soát dữ liệu. |   | 2351106551@e.tlu.edu.vn |
| 4 | Nguyễn Mạnh Đức | 2351106511 | 65HTTT | Thành viên | Chuẩn hóa ViFoodRec, chuẩn bị dữ liệu ban đầu, xây dựng và đánh giá hệ thống gợi ý. Phụ trách tính KPI và lập báo cáo trên Power BI và Superset. |   | 2351106511@e.tlu.edu.vn |

Nhóm sẽ xác nhận tỷ lệ đóng góp của từng thành viên dựa trên công việc đã hoàn thành.

## 3. Cấu trúc mã nguồn và tài liệu

| Đường dẫn | Nội dung |
| :--- | :--- |
| [README.md](README.md) | Tổng quan, tính năng và cách khởi chạy |
| [Đề cương](docs/De_cuong_Vi_Viet.docx) | Mục tiêu và phạm vi đề tài |
| [Kiến trúc](docs/KIEN_TRUC.md) | Sơ đồ triển khai, luồng đơn hàng và dữ liệu báo cáo |
| [Backend](src/backend/README.md) | API, gợi ý, ghi sự kiện, migration và đối soát |
| [Frontend](src/frontend/README.md) | Giao diện web ba vai trò |
| [Dữ liệu](src/database/README.md) | Nguồn dữ liệu, truy vấn BI, Power BI và Superset |

## 4. Hướng dẫn cài đặt và thực thi mã nguồn

### 4.1. Môi trường

Chuẩn bị Git hoặc GitHub Desktop để lấy mã nguồn. Khi chạy bằng Docker, dùng Docker Compose v2 với Linux containers và Python 3.11 trở lên cho bước tạo cấu hình. Xem [hướng dẫn cài đặt](docs/HUONG_DAN_CAI_DAT.md) nếu muốn chạy từng thành phần trên máy.

### 4.2. Lấy bản mới nhất trên máy đã clone

Chạy tại thư mục gốc của repository sau khi đã lưu hoặc commit những thay đổi đang làm dở:

```bash
git checkout nhom14-65httt
git pull --ff-only origin nhom14-65httt
```

### 4.3. Khởi chạy ứng dụng

Bật Docker Desktop rồi chạy từ thư mục gốc của kho mã nguồn.

```powershell
cd nhom14-65httt
python scripts/setup_docker.py
docker compose --profile bi up -d --build --wait --wait-timeout 240
docker compose --profile bi ps -a
```

Mở [giao diện](http://127.0.0.1:5173) và [báo cáo Superset](http://127.0.0.1:8088/superset/dashboard/vi-viet/) theo cổng trong `.env`. Xem [kịch bản trình diễn](docs/HUONG_DAN_DEMO.md) để chuẩn bị tài khoản, dữ liệu và đối chiếu kết quả.
