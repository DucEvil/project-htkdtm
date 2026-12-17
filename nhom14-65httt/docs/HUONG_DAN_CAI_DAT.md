# Cài đặt và tạo cơ sở dữ liệu Vị Việt

Hướng dẫn chạy FastAPI, React và cơ sở dữ liệu Vị Việt. Migration `009` gồm 19 bảng và 8 view BI. Xem [hướng dẫn đánh giá mù](../src/backend/README.md#đánh-giá-mù-gợi-ý) để chạy thử hoặc cấu hình đợt đánh giá.

Nếu chạy bằng Docker, xem [cách khởi động kèm Superset](#docker-và-apache-superset) để tạo cấu hình tự động. Phần dưới hướng dẫn thiết lập thủ công.

## Cấu hình khóa JWT

Sau khi tạo `.env` từ `.env.example`, thay `SECRET_KEY` mẫu bằng khóa ngẫu nhiên riêng. Có thể chạy lệnh sau với Python đã cài và lưu kết quả vào `SECRET_KEY` trong `.env` một lần:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Giữ nguyên khóa giữa các lần khởi động nếu muốn token tiếp tục hợp lệ; không commit `.env` hoặc đưa khóa vào frontend. Các thao tác cần JWT trả 503 `AUTH_NOT_CONFIGURED` nếu khóa dưới 32 byte hoặc còn bắt đầu bằng `changeme`; health/docs vẫn chạy. `ALGORITHM` chỉ nhận HS256, access mặc định 60 phút và refresh 7 ngày; cấu hình ở `.env.example`. Khi chạy lại phần local bên dưới, không ghi đè `.env` đã chỉnh bằng file mẫu.

## Cấu hình ảnh món với Cloudinary

Backend đã có luồng upload ảnh qua SDK Cloudinary. Cài lại `src/backend/requirements.txt` nếu máy chưa có `cloudinary` và `pillow`. Trong `.env` tại thư mục `nhom14-65httt/`, điền thông tin tài khoản Cloudinary của bạn:

```dotenv
CLOUDINARY_CLOUD_NAME=ten_cloud_cua_ban
CLOUDINARY_API_KEY=api_key_cua_ban
CLOUDINARY_API_SECRET=api_secret_cua_ban
```

Lấy các giá trị từ trang quản lý API Keys của Cloudinary. Giữ `.env` ngoài Git; không đưa API secret vào chat, mã nguồn hoặc biến `VITE_*`. Backend dùng upload có chữ ký, không cần unsigned upload preset. Sau khi điền, khởi động lại backend để đọc cấu hình mới.

Đăng nhập chủ quán đã có hồ sơ → **Thực đơn** → **Thêm món/Chỉnh sửa món** → chọn **Ảnh món ăn** từ máy → **Tải ảnh lên Cloudinary** → **Tạo món/Lưu thay đổi món**. Nhận JPEG/PNG/WebP tối đa 5 MB, một khung và tối đa 20 triệu điểm ảnh. Có xem trước, báo lỗi và chặn lưu khi ảnh đã chọn chưa tải xong. Sau khi lưu món, tải lại thực đơn/chi tiết món để kiểm tra URL đã được lưu.

Nếu thông báo chưa bật tải ảnh, kiểm tra ba biến và khởi động lại backend, rồi bấm **Kiểm tra lại chức năng tải ảnh**. Có cấu hình chưa đồng nghĩa khóa đã hợp lệ: lỗi tài khoản/mạng khi upload vẫn được báo và ảnh cũ được giữ. Có thể tiếp tục lưu món với ảnh hiện tại hoặc URL HTTPS. Ảnh AI đóng gói vẫn được giữ làm ảnh minh họa. File đã upload nhưng chưa gắn vào món hoặc đã thay thế hiện cần quản lý thủ công trong Cloudinary Media Library; ứng dụng chưa tự xóa file trên cloud.

## Chạy local trên Windows

Cần Python 3.11 trở lên; Node.js 20.19+, 22.12+ hoặc 24+ theo `engines` frontend. Với PostgreSQL, DB/tài khoản trong `.env` cần tồn tại và máy chủ DB đang chạy; có thể chạy riêng DB bằng `docker compose up db -d` từ thư mục nhóm nếu có Docker. Để thử local chưa có PostgreSQL, dùng lựa chọn SQLite được chú thích trong đoạn lệnh dưới. Từ thư mục `nhom14-65httt/`:

```powershell
# Chỉ copy ở lần đầu; sau đó cấu hình SECRET_KEY như hướng dẫn phía trên:
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv src/backend/.venv
src/backend/.venv/Scripts/python.exe -m pip install -r src/backend/requirements.txt -r src/backend/requirements-dev.txt
Set-Location src/backend
# Chỉ bỏ chú thích dòng này nếu muốn dùng SQLite local thay PostgreSQL:
# $env:DATABASE_URL = 'sqlite:///./viviet.db'
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m alembic current
.venv/Scripts/python.exe -m alembic check
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Backend: `http://localhost:8000/health`; tài liệu API: `http://localhost:8000/docs`.

Trong `/docs`, thử lần lượt `POST /api/v1/auth/register`, `/login`, nhập access token vào nút Authorize rồi gọi `GET /api/v1/auth/me`. `/refresh` nhận refresh token trong JSON. Mật khẩu/role và mã lỗi xem [API contract](API_CONTRACT.md). Refresh chưa thu hồi token cũ; chưa có logout phía máy chủ. Chưa có tài khoản admin mẫu hoặc seed quán.

Sau khi đăng nhập bằng vendor, có thể tạo quán qua POST `/api/v1/vendor/restaurant`, xem/sửa hồ sơ bằng GET/PUT cùng đường dẫn. Quán mới chờ duyệt và chưa nhận đơn. Admin được cấp hợp lệ dùng GET `/api/v1/admin/restaurants`, PATCH `/{restaurant_id}/approve` hoặc `/suspend` dưới prefix đó; duyệt xong vendor mới bật `accepting_orders=true` qua PUT được. Xem payload đầy đủ và các giới hạn ở API contract. API công khai `/api/v1/restaurants/` và `/{restaurant_id}` chỉ trả quán approved; frontend quản lý quán chưa được tích hợp ở lượt này.

Để thử thực đơn trong `/docs`, dùng admin đã được cấp hợp lệ tạo nguyên liệu qua POST `/api/v1/admin/ingredients`, tạo món chuẩn qua POST `/api/v1/admin/canonical-dishes`, ghi lại ID trả về. Đổi sang access token vendor có quán, POST `/api/v1/vendor/menu-items` với canonical_dish_id/name/price; món mặc định chưa bán/chưa xác nhận nguyên liệu. PUT `/{item_id}` với đủ sáu trường theo [API contract F.10.2](API_CONTRACT.md#thực-đơn-món-chuẩn-và-nguyên-liệu--f102), đặt is_available=true và ingredient_ids thực tế. Với quán approved, GET công khai `/api/v1/restaurants/{restaurant_id}/menu` và `/api/v1/menu-items/{item_id}` sẽ trả món đó. DELETE vendor ngừng bán, món vẫn còn trong GET vendor; xóa catalog đang dùng trả 409. Frontend F.12.9 có UI quản lý thực đơn vendor tại /vendor/menu; chưa có seed hoặc UI catalog admin, không đăng ký công khai được tài khoản admin.

Thử tìm kiếm công khai qua `/api/v1/search/dishes?q=pho&lat=21.0285&lng=105.8542&radius=5` và `/api/v1/search/restaurants?q=&lat=21.0285&lng=105.8542`. Thay tọa độ bằng điểm trong phạm vi giao của quán đã tạo. Chỉ quán approved/món đang bán trong phạm vi mới xuất hiện; quán đóng cửa vẫn hiện trạng thái để khách cân nhắc. Kiểm tra thêm q tiếng Việt không dấu, radius nhỏ và offset vượt tổng để thấy kết quả lọc/phân trang. Không có dữ liệu phù hợp trả page rỗng; thiếu vị trí trả 422. [API contract F.10.3](API_CONTRACT.md#tìm-kiếm-món-và-quán--f103) mô tả đầy đủ response và giới hạn; SearchPage đã có ở F.12.2, hỗ trợ tra địa điểm và chọn ghim.

Sau migrate, `current` cần báo `001 (head)`, `check` không báo thay đổi schema mới. File SQLite local là dữ liệu phát sinh và được Git bỏ qua. Nếu dùng biến môi trường DATABASE_URL cho SQLite, cần giữ cùng giá trị khi chạy backend và các lệnh Alembic. Không cần seed ở bước này vì chưa có dữ liệu mẫu.

Mở terminal khác tại thư mục nhóm:

```powershell
Set-Location src/frontend
npm ci
npm run dev
```

Frontend: `http://localhost:5173`. Vite chuyển `/api` và `/health` sang backend local. `.env` backend luôn được đọc từ thư mục nhóm, không phụ thuộc thư mục chạy lệnh. Frontend dùng cấu hình riêng tại `src/frontend/.env.local` nếu cần; xem `.env.example` bên cạnh.

Mở `/register` để tạo tài khoản khách hàng hoặc chủ quán, sau đó đăng nhập ở `/login`. Khách đến `/account`, chủ quán đến `/vendor`, quản trị viên đến `/admin`. Từ đây có thể mở trang tổng quan `/vendor/dashboard` hoặc `/admin/dashboard` theo quyền. Tài khoản quản trị Vị Việt phải được cấp riêng. Xem [kịch bản ba vai trò](HUONG_DAN_DEMO.md) để thử luồng đặt đơn và kiểm tra báo cáo.

## Chạy bằng Docker

### Khởi chạy PostgreSQL với Docker Desktop trên Windows (Git Bash)

Mở **Docker Desktop** trên Windows và chờ engine sẵn sàng. Từ thư mục nhóm `nhom14-65httt/` trong **Git Bash**:

1. Tạo `.env` từ `.env.example` nếu chưa có (không ghi đè `.env` đã cấu hình):

```bash
[ -f .env ] || cp .env.example .env
```

2. Mở `.env` và điền giá trị thực cho các biến bắt buộc (không dùng mật khẩu thật trong tài liệu và không commit `.env`):
   - `POSTGRES_PASSWORD`: **bắt buộc không được để trống**. `docker-compose.yml` không còn fallback `changeme` mà yêu cầu `${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}`, nên Compose sẽ báo lỗi ngay nếu biến bị thiếu hoặc rỗng.
   - `POSTGRES_CONNECT_TIMEOUT`: mặc định `3` giây (hợp lệ `2`–`30` giây), có thể ghi đè qua process environment hoặc `.env`. Biến này chỉ áp dụng cho PostgreSQL `psycopg2` (không áp dụng cho SQLite); chỉ giới hạn thời gian thiết lập kết nối, **không** phải hard deadline cho toàn bộ HTTP request, không giới hạn thời gian thực thi câu lệnh SQL sau khi kết nối và không đổi `pool_timeout`.
   - `SECRET_KEY`: giữ nguyên khóa đã tạo ở mục [Cấu hình khóa JWT](#cấu-hình-khóa-jwt) hoặc tạo khóa mới đủ mạnh nếu thiết lập lần đầu.

3. Hiểu rõ cấu hình mạng, đồng bộ cấu hình và cổng:
   - Service `db` publish cổng theo dạng `127.0.0.1:${POSTGRES_PORT:-5432}:5432`, chỉ lắng nghe trên `127.0.0.1`, không mở ra mạng ngoài, đồng thời vẫn cho phép đổi cổng host qua `POSTGRES_PORT`.
   - Phần trước dấu `:` (`${POSTGRES_PORT:-5432}`) là cổng publish trên máy host (Windows); phần sau dấu `:` (`5432`) là cổng PostgreSQL cố định bên trong container và mạng nội bộ Docker.
   - `POSTGRES_DB`, `POSTGRES_USER` và `POSTGRES_PASSWORD` được nội suy **đồng nhất** cho cả service `db` và service `backend` trong `docker-compose.yml`. Biến môi trường trong shell có thể ghi đè giá trị trong `.env` khi Compose nội suy cho cả hai service; tuy nhiên cần phân biệt sự đồng nhất cấu hình giữa hai container với mật khẩu thực tế đã được khởi tạo trước đó trong persistent volume `pgdata`.
   - Khi chạy **backend local** (ngoài Docker), backend dùng `POSTGRES_HOST=localhost` và cổng publish `POSTGRES_PORT` trong `.env`. Khi chạy **backend trong Docker**, `docker-compose.yml` đặt cố định `POSTGRES_HOST=db`, `POSTGRES_PORT=5432` và buộc `DATABASE_URL=""` để backend dựng URL PostgreSQL qua mạng nội bộ Docker.

4. Kiểm tra cấu hình và khởi động riêng PostgreSQL:

```bash
docker compose version
docker compose config --quiet
docker compose up -d db
docker compose ps db
docker compose port db 5432
docker compose exec -T db pg_isready
```

`docker compose port db 5432` cần trả về địa chỉ bắt đầu bằng `127.0.0.1:`. Lưu ý rằng `pg_isready` chỉ xác nhận tiến trình PostgreSQL đang sẵn sàng nhận kết nối TCP/socket, **không** thay thế kiểm thử xác thực credentials hay kết nối SQLAlchemy. Để kiểm chứng kết nối và readiness thực tế từ ứng dụng, xem mục [PostgreSQL Integration Tests](../src/backend/README.md#postgresql-integration-tests).

### An toàn dữ liệu và persistent volume

- Service `db` lưu dữ liệu trong persistent volume `pgdata` (`/var/lib/postgresql/data`).
- PostgreSQL chỉ thiết lập mật khẩu tài khoản mặc định ở lần khởi tạo volume đầu tiên. Việc sửa `POSTGRES_PASSWORD` trong `.env` sau đó **không** tự động đổi mật khẩu của tài khoản đã tồn tại trong database.
- Khi gặp lỗi xác thực mật khẩu, không xóa volume như cách xử lý thông thường; cần đối chiếu lại mật khẩu hiện dùng của DB hoặc đổi mật khẩu có chủ đích bên trong PostgreSQL nếu muốn giữ dữ liệu.
- Phân biệt lệnh dừng container:
  - `docker compose down`: dừng và xóa container/network, **giữ nguyên** volume `pgdata` và dữ liệu database.
  - `docker compose down -v`: xóa cả volume được khai báo; **cảnh báo: lệnh này có thể xóa toàn bộ dữ liệu database** trong `pgdata`.

### Docker và Apache Superset

Cần Docker Compose v2 trở lên chạy Linux containers và Python 3.11+ trên máy. Từ thư mục `nhom14-65httt`, chạy lần đầu hoặc sau khi cập nhật mã nguồn.

```powershell
python scripts/setup_docker.py
docker compose --profile bi up -d --build --wait --wait-timeout 240
docker compose --profile bi ps -a
```

Script tạo `.env` từ mẫu và sinh mật khẩu PostgreSQL cùng khóa JWT nếu chưa có file. Nếu đã có `.env`, kiểm tra `POSTGRES_PASSWORD` và `SECRET_KEY` trước khi chạy. Script giữ nguyên file cũ và các khóa đã tạo. Lệnh tương đương với GNU Make là `make dev-bi`.

| Dịch vụ | Địa chỉ mặc định | Biến cổng trên máy |
| --- | --- | --- |
| Giao diện | http://127.0.0.1:5173 | FRONTEND_PORT |
| FastAPI | http://127.0.0.1:8000/docs | BACKEND_PORT |
| PostgreSQL 16 | 127.0.0.1:5432 | POSTGRES_PORT |
| Apache Superset | http://127.0.0.1:8088/superset/dashboard/vi-viet/ | SUPERSET_PORT |

Nếu bản chạy trực tiếp đang dùng 5173 và 8000, đặt `FRONTEND_PORT=5174` và `BACKEND_PORT=8001` trong `.env` trước khi chạy Compose. Các cổng công bố chỉ lắng nghe trên máy cục bộ. Giao diện Docker gọi API cùng nguồn qua proxy. Compose đặt `DATABASE_URL` rỗng trong backend để dùng PostgreSQL ở `db:5432`. Bản chạy trực tiếp có thể tiếp tục dùng SQLite. Hai DB độc lập, không có đồng bộ tự động.

**Đăng nhập Superset** bằng tên `admin`. Mật khẩu ban đầu ở `.runtime/superset/admin`. Trong PowerShell có thể sao chép bằng `Get-Content -Raw .runtime/superset/admin | Set-Clipboard`. Nếu đã đổi mật khẩu trong Superset, dùng mật khẩu đã đổi. Tài khoản này tách biệt với tài khoản quản trị Vị Việt.

**Giữ lại** `.env`, toàn bộ thư mục `.runtime/superset/` và volume `pgdata`. Không đưa mật khẩu hoặc các file này vào Git. Khóa `key` dùng để mã hóa thông tin kết nối trong Superset. Khi chuyển máy, cần sao lưu cả khóa và database. Tạo lại file mật khẩu không thay đổi mật khẩu đã lưu trong PostgreSQL hay Superset.

**Kiểm tra sau khi chạy**

- Bốn dịch vụ `db`, `backend`, `frontend`, `superset` cần đạt `healthy`. Tác vụ `superset-init` hoàn tất với `Exited (0)` sau khi tạo database metadata `vv_superset`, quyền, tài khoản, datasets và dashboard. Xem lỗi bằng `docker compose --profile bi logs --tail 50 superset-init superset`.
- Mở dashboard **Vị Việt · Tổng quan quán và đơn hàng**. Tài khoản `vv_reader` chỉ được cấp SELECT trên 9 [view BI](../src/database/bi/README.md). Dataset ảo `viviet_catalog` ghép `dim_restaurant` với `dim_dish`. Thống kê danh mục gồm nguồn mô phỏng. Đơn hợp lệ loại đơn hủy/từ chối. Doanh thu chỉ lấy đơn hoàn tất. Hai chỉ tiêu giao dịch đều loại đơn mô phỏng.
- Khi chưa có dữ liệu, các chỉ số có thể bằng 0. Quá trình khởi động Compose và tác vụ `superset-init` **không** tự nạp dữ liệu nghiệp vụ (quán, thực đơn, đơn hàng) vào PostgreSQL — cần nhập qua giao diện hoặc chạy script seed riêng (`scripts/seed_bi_sample.py` cho dữ liệu mô phỏng). Khi chạy lại, `superset-init` (`bootstrap.py` → `sync_dashboard_filters()`) thực hiện đồng bộ **idempotent** cấu hình 3 Native Filters (`Quán`, `Khoảng thời gian`, `Khoảng giá`) và trường thời gian `granularity_sqla = "created_at"` của hai thẻ giao dịch trên dashboard đã có theo slug `vi-viet` mà không tạo trùng dashboard/biểu đồ hay thay đổi bố cục hiện có. Nếu đã tùy chỉnh bộ lọc thủ công trên giao diện Superset, hãy lưu lại cấu hình trước khi khởi tạo lại.
- Để kiểm tra bộ lọc, chọn mã quán rồi bấm **Apply filters**. **Quán** áp dụng cho cả sáu biểu đồ (`restaurant_id`). **Khoảng thời gian** lọc riêng hai thẻ đơn và doanh thu thực tế theo `fact_order_item.created_at` (lưu ý preset `Last quarter` trong Superset 6.1.0 là cửa sổ trượt 3 tháng, còn quý trước theo lịch chọn `Previous → previous calendar quarter`). **Khoảng giá** lọc riêng biểu đồ phân bố giá và bảng thực đơn theo quán (`price_band`).
- Kiểm tra tích hợp bằng `bash scripts/smoke_compose.sh` và `docker compose exec backend python -m app.etl.run_etl`. Kiểm tra Superset bằng `curl --max-time 10 http://127.0.0.1:8088/health` rồi đăng nhập để xác nhận biểu đồ truy vấn được dữ liệu.

**Báo cáo 100 đơn mô phỏng.** Sau khi dịch vụ đã sẵn sàng, chạy [hai lệnh tạo dashboard riêng](DOI_SOAT_BI.md#4-chạy-lại). Mở [Vị Việt BI](http://127.0.0.1:8088/superset/dashboard/vi-viet-bi/) bằng tài khoản Superset hiện có. Giữ bộ lọc thời gian ở `No filter` để xem đủ bộ dữ liệu chốt ngày 05/12/2026. Hai dashboard cùng chạy trên Superset và dùng hai database khác nhau.

Dừng bằng `docker compose --profile bi stop`. Mở lại bằng `docker compose --profile bi up -d --wait --wait-timeout 240`. Dùng `docker compose --profile bi down` để gỡ container mà vẫn giữ volume. Tránh `down -v` khi cần giữ dữ liệu. Cấu hình này dành cho phát triển và demo trên máy cá nhân.

### Khởi chạy riêng ứng dụng và PostgreSQL

Từ thư mục nhóm `nhom14-65httt/`, sau khi đã cấu hình `.env` hợp lệ:

```bash
docker compose up --build
```

Đặc điểm môi trường Docker phát triển hiện tại (chưa phải cấu hình production-ready):

- Compose chờ PostgreSQL sẵn sàng qua `pg_isready`, chạy Alembic rồi khởi động backend. Sau khi `GET /ready` thành công, frontend khởi động và kiểm tra `/health` qua proxy. Profile `bi` còn chạy tác vụ khởi tạo trước khi mở Superset.
- **Quyền runtime và bind mount:** `backend` chạy bằng non-root user `appuser` (`UID/GID 10001`). Phân biệt **Docker image độc lập** (mã nguồn `/app` và dữ liệu `/data` thuộc quyền `root`, chỉ đọc đối với `appuser`) với **container Compose phát triển** có bind mount (`./src/backend:/app`, `./src/database:/data` cho hot-reload).
- **Liveness và Readiness:**
  - `GET /health`: trả HTTP `200` `{"status": "ok"}`, chỉ kiểm tra FastAPI liveness, không truy vấn DB. Vite proxy `/api` và `/health` tới `http://backend:8000` (chưa cấu hình proxy cho `/ready`).
  - `GET /ready`: trả HTTP `200` `{"status": "ready", "database": "ok"}` khi `SELECT 1` thành công, hoặc HTTP `503` `{"status": "not_ready", "database": "unavailable"}` khi lỗi kết nối DB (`SQLAlchemyError`). Không yêu cầu JWT, không ghi dữ liệu và không trả credentials/raw exception; chỉ xác nhận kết nối DB, không chứng minh schema đã migrate hay toàn bộ API nghiệp vụ hoạt động. Xem chi tiết tại [README backend](../src/backend/README.md#liveness-readiness-và-kiểm-thử-infrastructure).

Kiểm tra nhanh bằng `curl` có timeout hữu hạn:

```bash
curl --max-time 5 -i http://localhost:8000/health
curl --max-time 5 -i http://localhost:8000/ready
curl --max-time 5 -i http://localhost:5173/health
```

Backend của Compose chạy `alembic upgrade head` trước khi khởi động Uvicorn. Khi chạy trực tiếp bằng Python, cần chạy migration thủ công. Có thể kiểm tra lại trong Compose bằng các lệnh sau.

```bash
docker compose exec backend python -m alembic upgrade head
docker compose exec backend python -m alembic current
docker compose exec backend python -m alembic check
```

### Sử dụng GNU Make và kiểm thử smoke Docker

`Makefile` trong `nhom14-65httt/` cung cấp các lệnh rút gọn. **Lưu ý:** GNU Make không được cài mặc định trên Windows hoặc Git Bash; trên Windows Git Bash có cài GNU Make, thêm `SHELL=bash` khi cần (ví dụ `make SHELL=bash help`). Các biến có thể ghi đè: `PYTHON` (mặc định `python`), `BASH` (mặc định `bash`), `IMAGE` (mặc định rỗng để dùng `nhom14-65httt-backend:latest`).

| Lệnh Make | Chức năng |
| :--- | :--- |
| `make help` | Liệt kê tất cả target và mô tả |
| `make dev` / `make dev-db` / `make stop` | Khởi động toàn bộ stack / chỉ PostgreSQL / dừng container |
| `make dev-bi` | Tạo cấu hình lần đầu rồi khởi chạy cả ứng dụng và Superset |
| `make install-backend` | Cài dependencies Python local bằng `$(PYTHON) -m pip` |
| `make test` / `make lint-backend` | Chạy toàn bộ pytest backend / kiểm tra Ruff local |
| `make test-infra` | Chạy 4 bộ test hạ tầng backend không cần PostgreSQL/Docker |
| `make test-readiness` | Chạy unit & API tests cho database readiness |
| `make test-postgres` | Chạy 2 bộ PostgreSQL integration tests hạ tầng (chỉ đọc trên cấu hình DB ứng dụng, tự bật `RUN_POSTGRES_TESTS=1`) |
| `make test-postgres-schema` | Chạy 3 bộ test fixture, Alembic migration và constraints trên DB tạm PostgreSQL 16 |
| `make test-postgres-orders` | Chạy 2 bộ test Order idempotency và state transitions trên DB tạm PostgreSQL 16 |
| `make test-postgres-reviews` | Chạy bộ test Reviews concurrency trên DB tạm PostgreSQL 16 |
| `make test-postgres-preferences` | Chạy bộ test Preferences concurrency trên DB tạm PostgreSQL 16 |
| `make test-postgres-tracking` | Chạy bộ test Tracking transaction & concurrency trên DB tạm PostgreSQL 16 |
| `make test-postgres-auth` | Chạy bộ test đăng ký tài khoản đồng thời và rollback trên DB tạm PostgreSQL 16 |
| `make test-postgres-core` | Chạy toàn bộ 8 bộ test Backend Core trên DB tạm PostgreSQL 16 (runtime dài) |
| `make test-postgres-all` | Chạy toàn bộ 11 bộ test PostgreSQL (2 hạ tầng + 8 Backend Core + 1 Auth, runtime dài) |
| `make smoke-backend` | Chạy smoke test trên backend Docker image độc lập (hỗ trợ `IMAGE=...`) |
| `make smoke-compose` | Chạy smoke test tích hợp toàn bộ Docker Compose stack đang chạy |
| `make migrate` / `make migrate-status` / `make migrate-check` | Nâng schema / xem revision / kiểm tra lệch schema trong container |
| `make migrate-new msg="add order index"` | Tạo migration mới (bắt buộc `msg` không rỗng) |

**Cơ chế kiểm tra an toàn (safety guards) trong Makefile:**

- `make migrate-new` yêu cầu `msg` không rỗng (ví dụ: `make migrate-new msg="add order index"`); nếu thiếu sẽ báo lỗi và không gọi Docker/Alembic.
- `make load-vifoodrec input="/tmp/foods.csv"` nhận đường dẫn bên trong container backend. Xem [cách tải CSV, chạy thử và nhập 100 món chuẩn](../src/database/vifoodrec/README.md).
- Để dùng `/recipes`, [nhập 4.000 công thức tự nấu](GOI_Y_TU_NAU.md) từ cùng tệp CSV bằng `python -m scripts.load_recipes`. Migration chỉ tạo bảng trống.
- Để bật [phân tích ảnh và mô tả](GOI_Y_TU_NAU.md#trợ-lý-gemini), thêm `GEMINI_API_KEY` trong `.env` của nhóm rồi khởi động lại backend.
- `make seed`, `make load-vifoodrec` và `make etl` kiểm tra module trong `src/backend/` trước khi gọi Docker. Chạy `python -m scripts.load_vifoodrec <đường-dẫn-CSV> --dry-run` trong backend để kiểm tra trước khi ghi dữ liệu.

**Docker smoke tests** (và lệnh tương đương khi không có GNU Make):

```bash
# Với GNU Make (từ thư mục nhom14-65httt/):
make smoke-backend
make smoke-compose

# Không cần GNU Make (chạy trực tiếp trong Git Bash từ nhom14-65httt/):
bash scripts/smoke_backend_image.sh
bash scripts/smoke_compose.sh
```

- **Backend image smoke test** (`scripts/smoke_backend_image.sh`): chạy trên container độc lập từ image đã build (`--network none`, không cần PostgreSQL thật, không tự build/pull image), kiểm tra non-root `appuser` (`10001:10001`), `.dockerignore`, file/quyền đọc, dependencies (`pip check`), cấu hình và HTTP `/health`. Lưu ý **image freshness**: script chỉ kiểm chứng đúng image đang chọn, không bảo đảm image chứa mã nguồn mới nhất nếu bạn chưa chạy `docker compose build backend`.
- **Docker Compose smoke test** (`scripts/smoke_compose.sh`): yêu cầu stack đang chạy (không tự `up`/`stop`/`restart`), kiểm tra `db`/`backend`/`frontend`, đồng nhất cấu hình PostgreSQL, non-root user, kết nối SQLAlchemy thật (`SELECT 1`, `current_database()`, `current_user`), `GET /health`, `GET /ready`, frontend HTTP và Vite Proxy `/health`.

Khi không có GNU Make, có thể chạy trực tiếp các bộ kiểm thử hạ tầng bằng Python (xem lệnh tương đương tại [README backend](../src/backend/README.md#liveness-readiness-và-kiểm-thử-infrastructure)).

### Kiểm thử nghiệm thu Backend Core, Auth và Business API trên PostgreSQL 16

- **Điều kiện cần:** PostgreSQL 16 local đang chạy (`docker compose up -d db` hoặc cài native loopback), `.env` cấu hình đúng host local (`localhost`/`127.0.0.1`/`::1`), virtual environment `src/backend/.venv` đã cài đủ `requirements.txt` và `requirements-dev.txt`, migration head hiện tại là `009` (19 bảng và 8 regular BI views: `dim_date`, `dim_user`, `dim_restaurant`, `dim_dish`, `fact_order_item`, `fact_rec_impression`, `fact_session`, `fact_review`), và role PostgreSQL có quyền `CREATE DATABASE` để fixture tự tạo/xóa database tạm.
- **Bộ kiểm thử PostgreSQL gồm 74 ca trong 11 tệp.**
  - Nhóm A có 12 ca kiểm tra kết nối và trạng thái sẵn sàng. Lệnh `make test-postgres` chỉ đọc trên cơ sở dữ liệu đã cấu hình.
  - Nhóm B có 58 ca trong 8 tệp. Dùng `make test-postgres-schema` cho 20 ca về cơ sở dữ liệu tạm, migration và ràng buộc, `make test-postgres-orders` cho 13 ca đơn hàng, `make test-postgres-reviews` cho 5 ca đánh giá, `make test-postgres-preferences` cho 4 ca khẩu vị và `make test-postgres-tracking` cho 16 ca ghi sự kiện.
  - Nhóm C có 4 ca đăng ký tài khoản, chạy bằng `make test-postgres-auth`. Mỗi ca thuộc nhóm B hoặc C tạo và dọn cơ sở dữ liệu riêng có tên dạng `viviet_test_<uuid4 hex>`.
- Mặc định pytest bỏ qua các ca tích hợp này. Các lệnh `make test-postgres*` tự bật `RUN_POSTGRES_TESTS=1`. Nếu dùng pytest trực tiếp, xem [cách đặt biến trong Git Bash hoặc PowerShell](../src/backend/README.md#postgresql-integration-tests).
- Khi nghiệm thu, chạy `make test-postgres-core` cho toàn bộ nhóm B hoặc `make test-postgres-all` cho cả ba nhóm.
- Các mốc F.8–F.12 bên dưới ghi nhận kết quả tại thời điểm triển khai. Xem [tiến độ triển khai](TIEN_DO_TRIEN_KHAI.md) để đối chiếu với lần chạy PostgreSQL gần nhất.
- **Xử lý sự cố thường gặp:**
  - *Lỗi kết nối / Docker identity guard:* kiểm tra `docker compose ps db`, `docker compose port db 5432` (phải bind trên `127.0.0.1`), đảm bảo không có biến ghi đè `PGHOST`/`PGPORT`/`PGSERVICE` hoặc remote Docker context.
  - *Lỗi thiếu quyền `CREATE DATABASE`:* kiểm tra lại tài khoản DB local (không tự cấp `SUPERUSER` cho môi trường dùng chung).
  - *Lỗi cleanup `DROP DATABASE`:* dừng lại kiểm tra session đang giữ kết nối thay vì dùng `DROP DATABASE ... WITH (FORCE)` hoặc `pg_terminate_backend`.
- **Ghi chú tùy chọn cho Windows Antigravity:** nếu môi trường sandbox chặn PostgreSQL TCP, Docker Engine hoặc GNU Make, sử dụng cơ chế phê duyệt lệnh chính thức (command approval) cho đúng lệnh kiểm thử đã rà soát thay vì tắt sandbox toàn cục. Thành viên không dùng Antigravity chạy bình thường qua Git Bash hoặc PowerShell.

## Triển khai phiên bản dùng chung

**Bản trực tuyến.** [Vị Việt](https://viviet-nhom14.vercel.app) kết nối API Render với PostgreSQL trên Neon. Thành viên nhóm có thể [tạo tài khoản](https://viviet-nhom14.vercel.app/register) hoặc [đăng nhập](https://viviet-nhom14.vercel.app/login). Khi thử đặt món, hãy dùng thông tin giao hàng mẫu.

Lần triển khai đầu tiên ngày 16/12/2026 đã chuyển 40 quán, 428 món, 180 nguyên liệu và 4.000 công thức. Tài khoản cá nhân, đơn hàng, lịch sử tương tác và liên kết giữa chủ quán với quán cũ vẫn ở máy local. Muốn xử lý đơn của một quán đã chuyển, cần liên kết quán với tài khoản chủ quán trực tuyến tương ứng. Tài khoản kỹ thuật PostgreSQL không dùng để đăng nhập giao diện quản trị.

Nhóm dùng một giao diện trên Vercel, một API FastAPI trên Render và một PostgreSQL trên Neon. Việc kéo mã từ GitHub không đồng bộ các bản ghi. Docker trên từng máy vẫn có database riêng trong volume `pgdata`.

| Thành phần | Cấu hình triển khai |
| --- | --- |
| Vercel | Thư mục `nhom14-65httt/src/frontend`, Vite, Node 24, `npm run build`, đầu ra `dist`. Tệp `vercel.json` hỗ trợ mở trực tiếp các đường dẫn React. |
| Render | Docker, thư mục build `./nhom14-65httt`, Dockerfile `./nhom14-65httt/src/backend/Dockerfile`, cổng 8000. Dùng lệnh khởi chạy trong Dockerfile. |
| Neon | PostgreSQL 16 tại Singapore. Dùng kết nối trực tiếp có TLS khi di chuyển dữ liệu. Sao lưu và kiểm tra phiên bản Alembic trước khi cập nhật schema. |

### Kết nối các dịch vụ

1. Trên Render, đặt `DATABASE_URL` cho tài khoản ứng dụng `viviet_web` theo dạng `postgresql+psycopg2://viviet_web:<mật-khẩu-đã-mã-hóa-URL>@<máy-chủ>.neon.tech:5432/viviet?sslmode=verify-full&sslrootcert=/etc/ssl/certs/ca-certificates.crt`. Dùng tài khoản riêng khi chạy migration. Tạo `SECRET_KEY` riêng cho môi trường dùng chung và đặt `BACKEND_CORS_ORIGINS` thành `["https://viviet-nhom14.vercel.app"]`.
2. Nếu dùng chức năng tải ảnh hoặc phân tích nguyên liệu bằng AI, cấu hình các biến `CLOUDINARY_*` và `GEMINI_API_KEY` riêng trên Render. Không đưa chuỗi kết nối hoặc khóa bí mật vào biến bắt đầu bằng `VITE_`, Git hoặc ảnh chụp báo cáo.
3. Trên Vercel, đặt `VITE_API_BASE_URL=https://viviet-nhom14-api.onrender.com/api/v1` cho môi trường Production. Build lại khi đổi địa chỉ API.
4. Kiểm tra API trước khi gắn tên miền. `/health` xác nhận tiến trình FastAPI đang chạy. `/ready` phải trả HTTP 200 để xác nhận kết nối database. Sau đó kiểm tra danh sách quán, thực đơn, đăng nhập và quy trình tạo đơn bằng dữ liệu thử của nhóm.

Lần triển khai này dùng Vercel CLI từ thư mục frontend và triển khai thủ công backend từ GitHub. Khi cập nhật, kiểm tra đúng commit trên Render và đúng dự án Vercel trước khi phát hành. Đẩy mã lên GitHub chưa tự động cập nhật hai dịch vụ.

```powershell
$api = "https://viviet-nhom14-api.onrender.com"
Invoke-RestMethod "$api/ready"
(Invoke-RestMethod "$api/api/v1/restaurants/?limit=1").total
```

[Render Free](https://render.com/docs/free) có thể tạm dừng dịch vụ khi không có lưu lượng. Lần truy cập sau thời gian nghỉ có thể mất khoảng một phút. Xem thêm hướng dẫn [định tuyến Vite trên Vercel](https://vercel.com/docs/frameworks/frontend/vite) và [khôi phục PostgreSQL trên Neon](https://neon.com/docs/import/migrate-from-postgres).

### Chọn nguồn dữ liệu cho dashboard tổng quan

Mặc định Superset đọc PostgreSQL trong Docker. Để đọc Neon, lưu chuỗi kết nối của tài khoản `vv_reader` trong `.runtime/superset/cloud/reader` theo mẫu `postgresql://vv_reader:<mat-khau-da-ma-hoa-URL>@<may-chu>.neon.tech:5432/viviet`. Không thêm tham số truy vấn. Tác vụ khởi tạo tự cấu hình kiểm tra chứng chỉ TLS, kiểm tra quyền đọc 9 view BI và từ chối tài khoản có quyền thao tác trực tiếp trên các bảng nghiệp vụ.

Khi nâng Neon lên revision `010`, cấp quyền cho view mới trước khi chạy lại Superset: `GRANT SELECT ON public.fact_review_aspect TO vv_reader;`.

Chạy từ thư mục nhóm sau khi đổi nguồn. Để trở lại dữ liệu local, di chuyển tệp `reader` ra ngoài thư mục `cloud` rồi chạy lại lệnh này.

```powershell
docker compose --profile bi up -d --build --wait --wait-timeout 240
```

Dashboard 100 đơn luôn dùng `viviet_bi_sample` tại máy local. Tài khoản Superset và cấu hình dashboard vẫn được lưu trong database metadata riêng.

## Kiểm tra

Mốc F.12.13: danh sách quán admin ở /admin/restaurants, mở từ tài khoản admin đã được cấp hợp lệ. Thử lọc chờ duyệt/đã duyệt/tạm ngừng, phân trang và mở thông tin quán. Chưa có nút duyệt/tạm ngừng trong mốc này. 366 kiểm thử frontend và một Playwright adminRestaurants đạt, TypeScript/lint/build đạt. Chạy `npx playwright test e2e/adminRestaurants.spec.ts` với frontend dev server và E2E_BASE_URL/E2E_BROWSER_CHANNEL như các mốc trước; test chặn API, chưa kiểm chứng backend/PostgreSQL thật.

Mốc F.12.12: ba Playwright đơn vendor đạt với Edge/API kiểm soát. Chạy frontend dev server, đặt `E2E_BASE_URL` theo cổng đang chạy và `E2E_BROWSER_CHANNEL=msedge`, rồi chạy `npx playwright test e2e/vendorOrders.spec.ts` trong src/frontend. Các ca kiểm tra đủ bước nhận/chuẩn bị/giao/hoàn tất, lý do từ chối, mất phản hồi và tải lại lỗi. Test không tạo hay thay đổi đơn thật. Ảnh lưu trong .runtime/playwright-results, không commit. Đã xem ảnh desktop/mobile, kiểm tra không tràn ngang 360/390/768/1280px; TypeScript/lint/format đạt. Unit/UI có mốc 360 ca đạt ở F.12.11; không chạy lại trong lượt chỉ thêm E2E. Chưa kiểm chứng luồng với backend/PostgreSQL thật.

Mốc F.12.9: **349 kiểm thử frontend đạt** (321 trước + 28 ca thực đơn vendor mới), TypeScript/lint/format/build đạt. Hai Playwright vendorMenu mới và hai vendorProfile đạt với Edge/API kiểm soát: tạo/sửa đủ sáu trường, chọn nguyên liệu thực tế, dialog Escape/focus, DELETE giữ record và POST mất phản hồi không gửi lặp. Đã xem ảnh desktop/mobile, không tràn ngang 360/390/768/1280px. Chưa chạy UI thực đơn với backend/PostgreSQL thật; không thay backend/schema/dependencies.

Thử thủ công: chuẩn bị món chuẩn/nguyên liệu bằng API admin như trên, đăng nhập vendor có quán và mở **Quản lý thực đơn** từ tài khoản. Thêm tên/giá, chọn món chuẩn và nguyên liệu quán thực sự dùng, chọn cờ xác nhận/bán rồi lưu. Thử sửa giá/thành phần, ngừng bán và kiểm tra món vẫn còn trong danh sách quản lý nhưng không còn công khai; bật lại qua form sửa. Khi tạo lỗi chưa rõ kết quả, form khóa gửi và cho xem danh sách đối chiếu. Chạy `npx playwright test e2e/vendorMenu.spec.ts e2e/vendorProfile.spec.ts` với frontend dev server và E2E_BASE_URL/E2E_BROWSER_CHANNEL như trước; test chặn API, không tạo/sửa thực đơn thật. Không chạy kèm auth.spec.ts nếu chưa bật backend riêng.

Mốc F.12.8: **321 kiểm thử frontend đạt** (297 trước + 24 ca hồ sơ vendor mới), TypeScript/lint/format/build đạt. Hai Playwright vendorProfile đạt với Edge/API kiểm soát: tạo mất phản hồi → GET hồ sơ, duyệt không tự bật nhận đơn, PUT đầy đủ, trạng thái đổi/409 giữ draft và responsive 360/390/768/1280px. Đã xem ảnh desktop/mobile. Chưa chạy UI profile với backend/PostgreSQL thật. Lượt gọi kèm bộ E2E auth cũ không đạt hai ca đăng ký do backend 127.0.0.1:8000 không chạy (ECONNREFUSED); đã dừng và không tính là xác nhận auth mới.

Thử thủ công: đăng nhập vendor, tại tài khoản mở **Quản lý hồ sơ quán**. Nếu chưa liên kết quán, nhập tên/địa chỉ/tọa độ/bán kính/giờ và tạo quán chờ duyệt. Admin duyệt bằng API Swagger, vendor bấm **Kiểm tra trạng thái duyệt**, sau đó chủ động bật nhận đơn và lưu. Thử giờ 22:00–06:00 (qua đêm), 00:00–00:00 (cả ngày), pending/suspended không bật nhận đơn. Địa chỉ chưa tự geocode; không gửi status/owner/id từ UI. Chạy `npx playwright test e2e/vendorProfile.spec.ts` với frontend dev server và E2E_BASE_URL/E2E_BROWSER_CHANNEL như trước; API được chặn trong test, không tạo quán thật. Bộ auth.spec.ts vẫn cần backend riêng như hướng dẫn bên dưới.

Mốc F.12.7: **297 kiểm thử frontend đạt** (271 trước + 26 ca review mới), TypeScript/lint/format/build đạt. Hai Playwright reviews mới và hai orders đạt trên Edge/API kiểm soát: chọn sao bằng bàn phím, validation, lỗi giữ nội dung, 409 không giả điểm cũ, gửi thành công và các form độc lập. Đã xem ảnh desktop/mobile, không tràn ngang 360/390/768/1280px. Chưa chạy UI review với backend/PostgreSQL thật.

Để thử đánh giá món, dùng tài khoản khách có đơn thử nghiệm đã hoàn tất. Trong **Đơn hàng**, mở chi tiết đơn rồi chọn sao và gửi nhận xét cho một món. Nhận xét sẽ xuất hiện công khai trên trang món nên tránh ghi thông tin cá nhân. Tải lại chi tiết đơn để kiểm tra số sao, nội dung và thời gian đã lưu. Các món chưa đánh giá trong cùng đơn vẫn có biểu mẫu. Mở `/menu-items/{id}` của món đang bán ở cửa sổ riêng tư để xem điểm trung bình, tổng số lượt và nhận xét ẩn danh. Giao diện phân trang khi có hơn 5 lượt. Nếu chỉ cần chạy thử bằng API kiểm soát, dùng `npx playwright test e2e/reviews.spec.ts e2e/catalog.spec.ts` với Vite và các biến E2E như trên.

Mốc F.12.6: **271 kiểm thử frontend đạt** (247 trước + 24 ca đơn hàng mới), TypeScript/lint/format/build đạt. Hai Playwright orders mới và hai checkout đạt với Edge/API kiểm soát: danh sách/chi tiết/hủy, xác nhận và Escape/focus, lỗi 409 đọc trạng thái quán mới, snapshot/lý do từ chối, reload và responsive 360/390/768/1280px. Đã xem ảnh desktop/mobile. Chưa chạy UI đơn với backend/PostgreSQL thật.

Thử thủ công với backend: đăng nhập customer, mở **Đơn hàng** trên Navbar hoặc từ tài khoản. Chọn một đơn để xem snapshot/lịch sử. Vendor xử lý đơn qua API Swagger; chi tiết customer sẽ GET lại mỗi 15 giây khi tab hiện, dừng khi đơn kết thúc; có nút cập nhật thủ công. Chỉ pending cho hủy, cần xác nhận; nếu quán vừa nhận đơn, API trả lỗi và UI đọc trạng thái mới. Đơn ngoài quyền và ID không tồn tại cùng hiện không tìm thấy; không hiển thị dữ liệu cũ khi bị 401/403/404. Chạy riêng `npx playwright test e2e/orders.spec.ts` với frontend dev server và E2E_BASE_URL/E2E_BROWSER_CHANNEL như trước; response được chặn trong test, không hủy đơn thật.

Mốc F.12.5: **247 kiểm thử frontend đạt** (229 trước + 18 ca checkout mới), TypeScript/lint/format/build đạt. Hai Playwright checkout mới và hai cart đạt trên Edge với API kiểm soát: mất phản hồi → reload → retry cùng payload/key, đổi giá không tự gửi lại, responsive 360/390/768/1280px. Đã xem ảnh desktop/mobile. Chưa chạy UI checkout với backend/PostgreSQL thật; không nâng kết quả test mock thành nghiệm thu giao dịch thực tế.

Thử thủ công với backend: đăng nhập customer, thêm món đang bán tại quán approved/mở cửa/nhận đơn, mở giỏ → **Tiếp tục đặt hàng**. Chọn đúng tọa độ giao trong bán kính quán, nhập địa chỉ 5–500 ký tự và xác nhận hai thông tin cùng điểm/COD. Bấm đặt đơn và chỉ coi được ghi nhận khi có mã đơn từ API. Địa chỉ chưa geocode nên phải tự kiểm tra điểm giao. Giá đổi sẽ yêu cầu đồng ý cập nhật rồi bấm gửi lại. Lỗi mạng giữ yêu cầu chờ; dùng **Thử lại cùng đơn**, tránh lập đơn mới khi chưa rõ kết quả.

Yêu cầu chờ (địa chỉ/tọa độ/payload/key) lưu theo customer trong sessionStorage của tab để khôi phục khi reload; localStorage chỉ giữ key. Yêu cầu thành công hoặc bị từ chối chắc chắn được dọn; chưa rõ kết quả được giữ qua logout/login cùng tài khoản. Nếu storage bị chặn chỉ còn bộ nhớ và có cảnh báo, không reload/đóng tab khi cần thử lại. Key hết hạn/xung đột có nút kiểm tra 20 đơn gần đây trước khi chủ động bỏ yêu cầu cũ; danh sách không tự đối chiếu key và có thể chưa bao phủ toàn bộ lịch sử. Chạy `npx playwright test e2e/checkout.spec.ts` với frontend dev server và E2E_BASE_URL/E2E_BROWSER_CHANNEL như các mốc trước; API bị chặn trong test, không tạo đơn thật.

Mốc F.12.4: **229 kiểm thử frontend đạt** (206 trước + 23 ca giỏ mới), TypeScript/lint/format/build đạt. Hai kịch bản Playwright cart mới và hai catalog đạt với Edge/API đọc kiểm soát. Kiểm tra thêm/gộp/sửa/xóa, xác nhận đổi quán, Escape/focus, giữ giỏ qua route login, reload mất giỏ và không tràn ngang ở 360/390/768/1280px; đã xem ảnh desktop/mobile. Chưa gửi POST tạo đơn trong luồng này.

Thử giỏ với dữ liệu backend thật: mở một món đang bán tại quán approved/mở cửa/nhận đơn, chọn số phần rồi thêm vào giỏ, bấm link Giỏ hàng trên thanh điều hướng. Thử tăng/giảm/xóa, chọn thêm món cùng quán và món quán khác để thấy xác nhận. Guest/customer được thêm, vendor/admin không thêm như khách. Giỏ trong bộ nhớ giữ qua điều hướng nhưng mất khi reload/đóng ứng dụng; logout/đổi tài khoản xóa giỏ. Chưa có checkout/tạo đơn trên giao diện. Chạy riêng test `npx playwright test e2e/cart.spec.ts` với frontend dev server, E2E_BASE_URL/E2E_BROWSER_CHANNEL như các mốc trước; test đọc dữ liệu API bằng route interception, không cần backend.

Mốc F.12.3: **206 kiểm thử frontend đạt** (188 trước + 18 ca quán/món mới). TypeScript/lint/format/build đạt. Hai kịch bản Playwright catalog mới và hai search đạt với Edge/API kiểm soát trong test: điều hướng search → món → quán, lỗi/retry/404 và ảnh responsive hai trang ở 360/390/768/1280px. Đã xem ảnh desktop/mobile; chưa chạy UI quán/món với backend/PostgreSQL thật.

Thử thủ công khi có backend và dữ liệu quán approved/món đang bán: vào `/search`, bấm tên món để xem `/menu-items/{id}` hoặc tên quán để mở `/restaurants/{id}`. Có thể mở thẳng hai URL này khi chưa đăng nhập và chưa chọn vị trí. Trang quán có thực đơn 12 món/trang; trang món phân biệt nguyên liệu quán với tham khảo món chuẩn. Thử ID không có hoặc món ngừng bán để thấy 404. Giỏ hàng/checkout chưa có. Chạy test trình duyệt riêng bằng `npx playwright test e2e/catalog.spec.ts`, cần frontend dev server và E2E_BASE_URL/E2E_BROWSER_CHANNEL như các mốc trước; response API được chặn trong test nên không cần backend cho bộ test này.

Mốc F.12.2: **188 kiểm thử frontend đạt** (165 trước + 23 ca tìm kiếm/vị trí mới). TypeScript/lint/format/build đạt. Bốn kịch bản Playwright khẩu vị và tìm kiếm đạt trên Edge với API được kiểm soát trong test; hai ca search mới kiểm tra phân trang, chế độ, rỗng/lỗi/retry, từ chối định vị và responsive. Đã xem ảnh 360/1280px, kiểm tra không tràn ngang ở 360/390/768/1280px. Chưa chạy UI search với backend/PostgreSQL thật.

Sau khi cập nhật nhánh, chạy `npm ci` rồi `npm run dev` trong `src/frontend` để cài Leaflet và chạy giao diện. Mở `/search`, tra “Đại học Thủy Lợi Hà Nội” và chọn trường trong danh sách. Thử **Ghim trên bản đồ**, chọn điểm và bấm **Dùng điểm đã ghim**. Có thể thay bằng định vị hoặc tọa độ nhập tay. Thử đổi bán kính và chọn Quán ăn. Xem [cấu hình Photon và giới hạn sử dụng](../src/frontend/README.md#tra-địa-chỉ-và-chọn-điểm-trên-bản-đồ).

Mốc F.12.1: **165 kiểm thử frontend đạt** (152 trước + 13 ca khẩu vị mới), TypeScript/lint/format/build đạt. Hai kịch bản Playwright mới dùng Edge và API được kiểm soát trong test đạt: luồng bỏ qua/lưu lỗi/thử lại/tải lại, bốn kích thước 360/390/768/1280px, focus và bàn phím. Đã xem ảnh desktop/mobile; chưa chạy UI khẩu vị với backend/PostgreSQL thật.

Để thử thủ công với backend đang chạy: đăng nhập customer, mở tài khoản → **Khai báo khẩu vị**, chọn mức cay/khám phá, thêm vùng/nguyên liệu nếu muốn và đồng ý lưu. Bấm **Lưu khẩu vị**, chờ thông báo từ API rồi tải lại để kiểm tra hồ sơ. Bấm **Bỏ qua lúc này** khi chưa khai báo sẽ về tài khoản và không tạo hồ sơ. Chưa tự chuyển onboarding sau lần đăng nhập đầu. Chạy riêng test trình duyệt (không cần backend, cần frontend dev server) từ `src/frontend/`: đặt E2E_BASE_URL theo server, E2E_BROWSER_CHANNEL=msedge rồi `npx playwright test e2e/preferences.spec.ts`. Test khẩu vị trả API bằng route interception; test auth cũ vẫn cần backend thật như hướng dẫn bên dưới.

Mốc F.11.4: **152 kiểm thử frontend đạt**, gồm 28 ca API admin mới và 124 ca trước. TypeScript, ESLint, Prettier và Vite production build đạt. Các ca mới dùng fetch thay thế để kiểm tra 11 endpoint, token/thiếu phiên, bộ lọc/phân trang, 204, lỗi nghiệp vụ, hủy tải và PUT gửi lại sau refresh. Chưa có UI admin để chạy E2E. Vitest/Vite chạy trực tiếp bằng Node hiện có như các mốc F.11 trước; không đổi dependencies/lockfile.

Mốc F.11.3: **124 kiểm thử frontend đạt**, gồm 34 ca API vendor mới và 90 ca trước. TypeScript, ESLint, Prettier và Vite production build đạt. Các ca mới dùng fetch thay thế để kiểm tra 15 endpoint, token/thiếu phiên, phân trang, lỗi 403/404/409, 204 và hủy tải. Chưa có UI vendor để chạy E2E. Vitest/Vite chạy trực tiếp bằng Node hiện có như các mốc F.11 trước; không đổi dependencies/lockfile.

Mốc F.11.2: **90 kiểm thử frontend đạt**, gồm 21 ca API khách hàng mới và 69 ca trước. TypeScript, ESLint, Prettier và Vite production build đạt. Các ca mới kiểm tra token, bảy method/URL/body, giữ key khi gửi lại đơn và refresh, lỗi nghiệp vụ, hủy tải; fetch được thay thế trong kiểm thử. Chưa có UI nghiệp vụ để chạy E2E. Trong phiên này chạy Vitest/Vite trực tiếp bằng Node như mốc F.11.1; dependencies/lockfile giữ nguyên.

Mốc F.11.1: **69 kiểm thử frontend đạt**, gồm 15 ca API công khai mới và 54 ca trước. TypeScript, ESLint, Prettier và Vite production build đạt. Các ca mới dùng fetch thay thế để kiểm tra URL/query, token, lỗi và hủy request; chưa có màn hình nghiệp vụ để chạy E2E. Chạy `npm test` và `npm run build` từ `src/frontend/`. Trong phiên này chạy Vitest/Vite trực tiếp bằng Node hiện có vì lệnh npm test gặp lỗi nạp native binding từ môi trường; không đổi dependencies hoặc lockfile.

Mốc F.10.8: **1133 kiểm thử backend đạt**, gồm 31 ca API tracking mới và 1102 ca trước. Ruff/format đạt. Kiểm thử dùng SQLite tạm để kiểm tra quyền, ngữ cảnh sự kiện, idempotency, hiển thị trước tương tác, cửa sổ thời gian và rollback batch. PostgreSQL thực tế chưa kiểm chứng.

POST `/api/v1/tracking/events` nhận batch 1–100 sự kiện từ customer theo [API contract F.10.8](API_CONTRACT.md#ghi-nhận-sự-kiện-tương-tác--f108). Để thử `impression`/`click`/`feedback`, cần có RecommendationRequest và RecommendationImpression đúng tài khoản/phiên/món từ luồng tạo gợi ý; luồng đó chưa có API nên hiện kiểm thử tự tạo dữ liệu trong SQLite tạm. Sự kiện phiên và `add_to_cart` không có request không cần dữ liệu gợi ý. Không dùng UUID request mẫu trong tài liệu như dữ liệu tồn tại sẵn.

Mốc F.10.7: **1102 kiểm thử backend đạt**, gồm 36 ca API khẩu vị mới và 1066 ca trước. Ruff/format đạt. Kiểm thử API dùng SQLite tạm do migration tạo: quyền riêng tư, đủ năm câu, chuẩn hóa, ghi đè, rollback và mô phỏng tranh chấp tạo lần đầu. PostgreSQL thực tế chưa kiểm chứng.

Thử hồ sơ khẩu vị bằng access token customer: GET `/api/v1/preferences/` trước khi khai báo trả 404; PUT cùng đường dẫn với đủ năm câu trong [API contract F.10.7](API_CONTRACT.md#hồ-sơ-khẩu-vị--f107) trả hồ sơ đã chuẩn hóa; GET lại thấy dữ liệu đó. Vendor/admin nhận 403. Bỏ qua onboarding không gọi PUT nên không tạo bản ghi. Màn hình PreferencePage đã bổ sung ở F.12.1.

Mốc F.10.6: **1066 kiểm thử backend đạt**, gồm 30 ca đánh giá mới và 1036 ca đã có. Ruff/format đạt. Các ca mới kiểm tra quyền người mua, trạng thái completed, món thực sự có trong đơn, chống trùng, snapshot và rollback trên SQLite tạm. PostgreSQL thực tế/chạy đồng thời chưa kiểm chứng.

Để thử đánh giá, tạo đơn customer và cho vendor đúng quán chuyển đến completed, sau đó dùng access token của customer gọi POST `/api/v1/orders/{order_id}/review` với `{"menu_item_id":1,"rating":5,"comment":"Rất ngon"}`. ID món phải thuộc OrderItem của đơn đó; gửi lại cùng đơn/món trả 409. Response trả tên/giá snapshot của lần mua. Xem [API contract F.10.6](API_CONTRACT.md#đánh-giá-món-đã-mua--f106).

Mốc hiện tại F.10.5: **1036 kiểm thử backend đạt**, gồm 86 ca API đơn COD mới và 950 ca trước; Ruff/format đạt. Kiểm thử API dùng SQLite tạm tạo bằng migration, gồm scope, validation, snapshot, idempotency 24 giờ, mô phỏng tranh chấp UNIQUE và rollback. Chưa kiểm chứng PostgreSQL thực tế. Các đoạn dưới giữ kết quả của mốc trước.

Để thử đơn hàng trong Swagger: tạo quán approved đang mở/bật nhận đơn và món đang bán; đăng nhập customer, gọi POST `/api/v1/orders/` với payload tại [API contract F.10.5](API_CONTRACT.md#đơn-cod-và-chống-gửi-lặp--f105). Dùng UUID v4 mới cho session/key và giá hiện tại cho expected_price. Gửi nguyên payload lần hai nhận 200/cùng ID; sửa quantity với cùng key nhận 409. Đổi sang vendor đúng quán, gọi GET `/api/v1/vendor/orders`, PATCH confirm → preparing → delivering → complete; thử customer hủy một đơn pending khác. Chưa có giao diện checkout hoặc xử lý đơn.

Ở lượt chuyển trạng thái đơn F.10.4, toàn bộ **950 kiểm thử backend đạt**, gồm 167 ca mới và 783 ca trước. Ruff/format đạt. Phần mới là service nội bộ, chưa có endpoint đơn hàng để thử trong Swagger; chạy `python -m pytest tests/test_order_state_machine.py -q` từ backend để kiểm tra riêng. Bộ kiểm thử dùng SQLite tạm, chưa xác nhận khóa hàng/cạnh tranh thực tế trên PostgreSQL. Chi tiết mốc API trước được giữ bên dưới.

```powershell
# Từ src/backend
.venv/Scripts/python.exe -m pytest tests -q

# Từ src/frontend
npm run build
npm run lint
npm run format:check
npm test
```

Toàn bộ 783 kiểm thử backend đạt, gồm 99 ca tìm kiếm, 167 ca thực đơn/catalog, 92 ca quán/phân quyền, 84 ca auth, các model OLTP và 23 ca migration. Kiểm thử dùng production app với DB SQLite tạm do migration tạo: tạo/duyệt/tạm ngừng quán, membership, giờ qua đêm, phân trang, validation, CRUD catalog, cô lập thực đơn, ngừng bán giữ snapshot và rollback món/liên kết nguyên liệu khi lỗi ghi. Tìm kiếm kiểm tra tiếng Việt có/không dấu, literal, Haversine, cả hai bán kính, sát biên, vùng cực/kinh tuyến 180°, total sau lọc, thứ tự ổn định, không ghi DB và tránh truy vấn theo từng món. OpenAPI đã đối chiếu hai endpoint search; Ruff/format đạt trên các file Python thay đổi. Migration kiểm tra nâng/hạ/nâng lại, lệch schema, constraint, đường dẫn, URL và mặc định JSON. PostgreSQL mới kiểm tra SQL offline; chưa xác nhận PostgreSQL/Docker, khóa hàng cạnh tranh thực tế hoặc API giao dịch/tracking.

Frontend có 54 kiểm thử Vitest/React UI và bốn kịch bản Playwright đạt với backend thật trên SQLite tạm; đã kiểm tra ảnh login/register Material Design 3 ở 360/390/768/1280px, bàn phím, hiện/ẩn mật khẩu, dialog và lựa chọn ghi nhớ đăng nhập. Build, TypeScript (gồm tests/config), lint và format check đạt. Kết quả 425 ca backend là mốc của commit backend auth; lượt frontend không đổi mã Python. npm audit còn bốn cảnh báo thuộc Vite 5/React Router 6 đã có; chưa nâng major toolchain trong phần auth này.

## Kiểm thử auth trên trình duyệt

Các kịch bản E2E tạo tài khoản thử qua giao diện, vì vậy chạy backend với DB SQLite riêng. Sau khi đã cài dependencies, mở terminal tại thư mục nhóm:

```powershell
New-Item -ItemType Directory -Force .runtime | Out-Null
$testDatabase = Join-Path (Get-Location).Path '.runtime/auth-e2e.db'
$backendPython = Join-Path (Get-Location).Path 'src/backend/.venv/Scripts/python.exe'
$env:DATABASE_URL = 'sqlite:///' + $testDatabase.Replace('\', '/')
$env:SECRET_KEY = & $backendPython -c "import secrets; print(secrets.token_urlsafe(48))"
Set-Location src/backend
& $backendPython -m alembic upgrade head
& $backendPython -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Terminal thứ hai, từ `src/frontend/`:

```powershell
$env:API_PROXY_TARGET = 'http://127.0.0.1:8001'
npm run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

Terminal thứ ba, từ `src/frontend/` trên Windows có Microsoft Edge:

```powershell
$env:E2E_BASE_URL = 'http://127.0.0.1:5174'
$env:E2E_BROWSER_CHANNEL = 'msedge'
npm run test:e2e
```

Nếu chưa có Edge, có thể cài Chromium dành cho Playwright bằng `npx playwright install chromium`, bỏ biến `E2E_BROWSER_CHANNEL` và chạy lại. Bộ test không tự khởi động server hay chọn DB thay bạn. Không trỏ E2E vào DB ứng dụng cần giữ; dùng Ctrl+C để dừng hai server thử sau khi kiểm tra. Ảnh kiểm tra nằm trong `.runtime/playwright-results/`, không đưa vào Git. Trên Windows bị chặn `npm.ps1`, dùng `npm.cmd` thay `npm`.

## Thay đổi schema sau này

Chạy `alembic revision --autogenerate -m "mo ta thay doi"` rồi review thao tác và kiểm thử trước khi áp dụng. Revision `001` là bản khởi tạo cố định; không sửa để thay cho việc tạo revision mới sau khi nó đã được commit/áp dụng.

Lệnh `alembic downgrade base` xóa 19 bảng và dữ liệu của chúng. Chỉ dùng để kiểm tra trên DB tạm có thể bỏ, không dùng trên DB cần giữ dữ liệu. Bộ test migration đã kiểm tra rollback trong DB tạm; chưa chạy rollback trên DB ứng dụng của bạn.

Các bước chạy và kiểm tra ở trên không cần `.runtime/pending-implementation/`. Khi clone trên máy khác, cài lại môi trường từ requirements và `package-lock.json`; không cần sao chép bản nháp cục bộ.

Không đưa `.env`, `.venv/`, `node_modules/`, `dist/` hay `.runtime/` vào commit.
