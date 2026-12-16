# Tiến độ triển khai theo từng phần

## Nghiệm thu PostgreSQL Acceptance Testing – TASK 5.3.18.3 (15/12/2026)

- **Bối cảnh & môi trường (`ec8014e`):** Sau các lượt regression chế độ mặc định (`RUN_POSTGRES_TESTS=0`) tại TASK 5.3.15.1 và TASK 5.3.17 ghi nhận 74 ca PostgreSQL ở trạng thái `SKIPPED`, đợt nghiệm thu TASK 5.3.18.3 đã thực thi toàn bộ bộ kiểm thử tích hợp trên **PostgreSQL 16.15 thật** (`nhom14-65httt-db-1`, `127.0.0.1:5432`), không dùng SQLite hay mock.
- **Kết quả thực thi (11 tệp kiểm thử):** **74/74 PASS, 0 FAIL, 0 SKIPPED, 0 ERROR** (`exit code 0`), thời gian thực thi **`1915.65` giây (`0:31:55`)**.
  - **Hạ tầng (12 PASS):** `test_postgresql_connection.py` (8), `test_postgresql_readiness.py` (4).
  - **Backend Core (58 PASS):** `test_postgresql_fixture.py` (2), `test_postgresql_migrations.py` (9), `test_postgresql_constraints.py` (9), `test_postgresql_order_idempotency.py` (5), `test_postgresql_order_transitions.py` (8), `test_postgresql_reviews_concurrency.py` (5), `test_postgresql_preferences_concurrency.py` (4), `test_postgresql_tracking_concurrency.py` (16).
  - **Authentication (4 PASS):** `test_postgresql_auth_registration.py` (4).
- **Phạm vi bao phủ:** Kiểm chứng đầy đủ chuỗi migration `001`–`008` (19 bảng OLTP và 8 view BI), ràng buộc toàn vẹn (`constraints`), `order idempotency`, `order transitions`, `reviews concurrency`, `preferences concurrency`, `tracking concurrency` và `authentication registration`.
- **An toàn sau kiểm thử & cảnh báo:** Database ứng dụng `viviet` được bảo toàn nguyên vẹn, **`0` database tạm `viviet_test_*` tồn đọng**, Docker container `nhom14-65httt-db-1` duy trì `healthy`, hai volume `nhom14-65httt_pgdata` và `viviet-e2e-538_pgdata` còn nguyên, Git working tree sạch. Ghi nhận minh bạch 1 cảnh báo `StarletteDeprecationWarning` từ `fastapi.testclient` (không phải lỗi kiểm thử).

## Nhận diện nguyên liệu và phân tích mô tả (15/12/2026)

- [Trợ lý Gemini](GOI_Y_TU_NAU.md#trợ-lý-gemini) ở `/recipes` tiếp nhận ảnh hoặc mô tả của người dùng đã đăng nhập. Người dùng sửa kết quả rồi chủ động tìm công thức trong ViFoodRec. Việc nhập thủ công vẫn hoạt động độc lập.
- Đã thử hai yêu cầu thật với Gemini 3.1 Flash-Lite. Mô tả về trứng và cà chua trả về hai nguyên liệu và 25 phút, dùng 177 token. Ảnh minh họa lẩu của nhóm trả về 9 tên nguyên liệu, dùng 723 token. Đây là số đo cho hai ví dụ, chưa đánh giá độ chính xác trên bộ ảnh lớn.
- Đã nâng SQLite và PostgreSQL lên `008`, kiểm tra còn đủ 4.000 công thức. Đạt 125 ca backend liên quan, 9 ca migration PostgreSQL, 96 ca Vitest và 9 ca Playwright. Kiểm thử tự động dùng phản hồi Gemini giả lập, tách biệt với hai lần gọi thật.

## Gợi ý món theo nguyên liệu sẵn có (15/12/2026)

- [Hôm nay nấu gì?](GOI_Y_TU_NAU.md) cho phép chọn nguyên liệu, lọc thời gian nấu, xem công thức và tìm món tại quán gần vị trí đã chọn. [Ảnh kết quả](images/demo/hom-nay-nau-gi.png) chụp trên trình duyệt với dữ liệu ViFoodRec.
- Đã nâng SQLite và PostgreSQL lên revision `007`, nạp 4.000 công thức vào mỗi cơ sở dữ liệu. Kiểm tra nhập lại không phát sinh dòng mới. Trang quản trị thống kê lượt tìm theo ngày, độc lập với 8 view BI.
- Đã kiểm tra 143 ca backend liên quan, 9 ca migration PostgreSQL, 35 ca giao diện và 3 ca Playwright. Đã thử luồng nhập nguyên liệu và mở công thức qua API thật ở 360 px và 1.360 px. Trên bản sao SQLite của nhóm, trình duyệt tìm được hai kết quả cho cơm rang dưa bò gần trường và mở đúng trang món bán có nhãn thử nghiệm.

## Thu thập và tổng hợp đánh giá mù (15/12/2026)

- Trang `/evaluation` hiển thị tiến độ cá nhân theo đợt, phân biệt lượt chạy thử và dừng mời tạo phiếu sau 5 lần gửi chính thức. Báo cáo Markdown kiểm tra đúng 30 tài khoản × 5 lượt, tách phiếu thiếu món và so sánh hai ngưỡng chất lượng.
- 227 ca kiểm thử backend về gợi ý, đo tải và đánh giá mù cùng 5 ca trình duyệt về khẩu vị và đánh giá đều đạt. Đã thử luồng 150 phiếu và 30 lần gửi lại trên PostgreSQL tạm. TypeScript, ESLint, Prettier, Ruff và bản dựng Vite đều đạt trên phạm vi kiểm tra.
- [Hướng dẫn triển khai khảo sát](DANH_GIA_MU.md) ghi nhận **0/150 phiếu thực tế**. Hai cơ sở dữ liệu hiện chỉ có món bán mô phỏng. Cần bổ sung thực đơn thật trước khi mở đợt chính thức.

## Đối soát PostgreSQL, Power BI và Superset (15/12/2026)

- [Báo cáo đối soát](DOI_SOAT_BI.md) ghi riêng dữ liệu nhóm và bộ mẫu. Cả 6 cặp số liệu khớp. Dữ liệu nhóm còn hai cảnh báo về thực đơn và nguyên liệu.
- Bổ sung mốc `--end-at` để tái lập bộ mẫu Power BI. Đã kiểm tra 9 KPI trên PostgreSQL và SQLite. Tính lại được 8 KPI từ bản PBIX, còn tỷ lệ hoàn tất chung cần lịch sử đơn hàng. Đã chuẩn bị [truy vấn DAX](../src/database/powerbi/kiem_tra_kpi.dax) và [hướng dẫn cập nhật trên Desktop](../src/database/powerbi/README.md).
- 55 ca kiểm thử ETL và dữ liệu mẫu đạt. Cả 6 biểu đồ và 3 bộ lọc của [dashboard Superset](images/demo/superset-bi.png) đã được kiểm tra qua trình duyệt.

## Đo hiệu năng API gợi ý (15/12/2026)

- Sau 10 yêu cầu làm nóng, 10 khách mô phỏng gửi 100 yêu cầu đến `POST /api/v1/recommendations/`. Trung bình 832,42 ms, p95 đạt 972,22 ms và cả 100 yêu cầu thành công. Đã đối chiếu đủ 500 vị trí gợi ý trong PostgreSQL 16.15.
- Xem [báo cáo, cấu hình và số đo gốc](BAO_CAO_HIEU_NANG_AI.md) và [cách chạy lại](../src/backend/README.md#kiểm-thử-hiệu-năng-api-gợi-ý). Cần thu thập riêng 150 tình huống đánh giá mù để đo chất lượng gợi ý.
- Đã chạy thành công 300 ca kiểm thử liên quan đến gợi ý, đánh giá mù, công cụ đo và điều kiện an toàn PostgreSQL, gồm 11 ca mới. Ruff kiểm tra thành công 154 tệp Python.

## Chuẩn hóa mã nguồn và kiểm thử backend (15/12/2026)

- Đã xử lý 18 lỗi Ruff và định dạng lại 7 tệp. Ruff 0.17.6 kiểm tra thành công cả 152 tệp Python với cấu hình hiện có. Đã bỏ import thừa và hàm khởi động rỗng để FastAPI dùng cơ chế mặc định. Các chuỗi SQL và ràng buộc dữ liệu giữ nguyên.
- Đã bỏ ba trọng số đặc trưng mà thuật toán không sử dụng. Món ăn và hồ sơ khẩu vị dùng chung hàm chuẩn hóa độ cay từ 0 đến 3. Bổ sung 7 ca kiểm tra, gồm cả dữ liệu thiếu và ngoài phạm vi. Công thức xếp hạng và hệ số tính điểm giữ nguyên.
- Pytest thu thập **1.871 ca**. Toàn bộ 1.797 ca không yêu cầu PostgreSQL đều đạt khi chia 36 tệp thành 4 nhóm chạy độc lập. Đã khởi động Uvicorn với SQLite trong bộ nhớ, xác nhận `/health`, `/ready` và `/openapi.json` đều trả HTTP 200 rồi dừng máy chủ thành công.
- Cả 74 ca tích hợp trong 11 tệp đều đạt trên PostgreSQL 16.15. Đợt kiểm tra dùng dự án Docker Compose riêng với cổng, tài khoản và volume tạm. Sau khi chạy, số cơ sở dữ liệu `viviet_test_*` còn lại là 0. Đã dọn container, mạng và volume của đợt kiểm thử.
- Kiểm tra phụ thuộc bằng `uv pip check` xác nhận 63 gói tương thích. Starlette vẫn cảnh báo về việc dùng `httpx` với `TestClient`. Đợt này giữ nguyên các phụ thuộc.

## Giao diện và thông báo thao tác cho ba vai trò (15/12/2026)

- Dùng chung màu vàng, xanh navy và kiểu nút của trang chủ Vị Việt. Thanh điều hướng trên điện thoại có lối tắt riêng cho khách hàng, chủ quán và quản trị viên. Khi mua món, khách thấy số phần và tổng tiền ngay trên thanh dưới cùng.
- Thông báo nổi cho biết kết quả thao tác với tài khoản, giỏ hàng, đơn hàng, thực đơn và danh mục. Lỗi cần sửa hiển thị cạnh trường nhập. Xem ảnh [thêm món thành công trên điện thoại](images/them-mon.jpg) và [đăng nhập sai trên máy tính](images/loi-dang-nhap.jpg) chụp bằng dữ liệu kiểm thử.
- Khi mất phản hồi hủy đơn, giao diện đọc lại trạng thái trước khi báo kết quả. Hộp xác nhận bỏ yêu cầu đặt đơn đang chờ giải thích nguy cơ đặt trùng. Thao tác này chỉ xóa yêu cầu chờ trên thiết bị và không tự gửi đơn mới.
- Bản dựng frontend, TypeScript, ESLint và định dạng các tệp mã đã sửa đều đạt. Đã chạy thành công 441 kiểm thử Vitest và 59 kịch bản Playwright trên Edge. Luồng xác thực dùng FastAPI với SQLite tạm. Các tình huống nghiệp vụ dùng phản hồi API được kiểm soát để kiểm tra cả lỗi mạng và kết quả thành công.

## Nghiệm thu ba vai trò trên PostgreSQL và Superset (15/12/2026)

- Chạy Docker Compose với tên dự án, cổng, tài khoản, khóa và volume PostgreSQL riêng. Dùng các image sẵn có trên máy, gắn mã nguồn hiện tại của ứng dụng và cấu hình Superset. Không thử dựng lại image từ đầu trong đợt này. Bốn dịch vụ đều báo `healthy`, `superset-init` kết thúc với mã 0. Alembic ở `006`, có 16 bảng nghiệp vụ và 8 view BI.
- Trên Edge, chủ quán gửi hồ sơ, quản trị viên duyệt, chủ quán bật nhận đơn và đăng món. Khách đặt hai đơn COD qua FastAPI, chủ quán xử lý từng đơn đến hoàn tất. Khách chấm 5 và 4 sao, tải lại đơn và xem trang món trong phiên chưa đăng nhập. Điểm công khai là 4,5/5. Xem [kịch bản và ảnh chụp](HUONG_DAN_DEMO.md).
- Sửa thông báo trên trang xử lý đơn của chủ quán. Sau mỗi thao tác, giao diện báo trạng thái vừa đọc từ máy chủ và cảnh báo nếu khác trạng thái yêu cầu. Nếu mất phản hồi, ứng dụng chỉ đọc lại đơn và không tự gửi lại lệnh chuyển trạng thái.
- Cả 6 phép đối soát và 14 kiểm tra chất lượng đều đạt. Khi tính cả mô phỏng, hai đơn có tổng 80.000 đồng và hai đánh giá có điểm trung bình 4,5/5. Khi loại mô phỏng, doanh thu bằng 0 đồng. Hai đơn được đặt trực tiếp từ trang món nên chưa kiểm tra quy thuộc doanh thu qua lượt nhấp gợi ý trong kịch bản này.
- Superset tải đủ 6 biểu đồ. Đã thử lần lượt bộ lọc mã quán, khoảng giá và thời gian trên trình duyệt. Hai truy vấn thẻ giao dịch nhận khoảng thời gian `Last week`. Báo cáo Power BI và 150 tình huống đánh giá mù thực tế nằm ngoài lần chạy này.
- Frontend đạt TypeScript, bản dựng và ESLint. Đạt 56/56 Playwright với API kiểm soát và FastAPI dùng SQLite tạm cho đăng nhập. Một ca đăng nhập Vitest quá 5 giây khi chạy đồng thời nhiều bộ kiểm thử. Chạy lại riêng toàn bộ Vitest với cùng giới hạn đạt 437/437 trên 28 tệp.
- Bổ sung [sơ đồ kiến trúc](KIEN_TRUC.md) và cập nhật [checklist bàn giao](CHECKLIST_NOP_BAI.md). Đã dọn các container và volume riêng của buổi thử.

## Xem đánh giá món ăn và lịch sử đánh giá (15/12/2026)

- **Đã hoàn thành FE-02.** Trong chi tiết đơn đã hoàn tất, khách xem lại số sao, nhận xét và thời gian gửi của từng món qua `GET /orders/{order_id}/reviews`. Khi nhận lỗi gửi trùng (`409 REVIEW_ALREADY_EXISTS`), giao diện đọc lại đánh giá đã lưu và giữ nội dung đang nhập ở các món khác.
- Trang chi tiết món dùng `GET /menu-items/{item_id}/reviews` để hiển thị điểm trung bình, tổng số lượt và nhận xét ẩn danh, mới nhất trước, 5 lượt mỗi trang. Giao diện thông báo số liệu có thể bao gồm đánh giá mô phỏng. Nếu chuyển trang thất bại, khách vẫn đọc được trang hiện tại và có thể thử lại.
- TypeScript, ESLint và bản dựng frontend đều đạt. Đã chạy thành công 436 kiểm thử Vitest, 56 kiểm thử Playwright và 88 kiểm thử pytest cho mô hình và API đánh giá.
- Đã thử trên Edge với FastAPI và SQLite tạm, từ đăng nhập, gửi đánh giá, tải lại đơn đến xem nhận xét trong phiên chưa đăng nhập. Đã kiểm tra giao diện ở chiều rộng 360 px và 1280 px. Đợt này dùng API và cấu trúc cơ sở dữ liệu hiện có, chưa chạy lại trên PostgreSQL.

## Tích hợp và nghiệm thu tổng thể sau PR #35–#40 & Commit 52–57 (14/12/2026)

- **Đồng bộ mã nguồn (`73f9b76`, Commit 56 `60f6925`, Commit 57 `2f17420`):** Tích hợp đầy đủ PR #35–#40 (lọc hộp tọa độ SQL `area_filters()`, quy thuộc last-click `attributed_impression_id` + 9 KPI + migration `005`, tra địa chỉ Photon/bản đồ Leaflet, nạp 100 món chuẩn ViFoodRec, Docker/PostgreSQL/Superset + đánh giá mù `BlindEvaluation` + migration `006`, đồng bộ UI Customer/Vendor/Admin) đồng thời bảo toàn Commit 52–55 (cờ mô phỏng cho gợi ý & sự kiện tương tác, chuẩn hóa `Content-Type` khi tải ảnh thực đơn, tên `snapshot_name` gần nhất cho top món bán chạy). Commit 56 hạ `vitest` về `^3.2.7` tương thích `vite@5.4.21`/`esbuild@0.21.5` giúp `npm ci` chạy sạch; Commit 57 sửa selector `..quantity-control output` trong `cart.css` loại bỏ cảnh báo CSS minify khi build production.
- **Kết quả nghiệm thu thực tế (tách bạch từng lần chạy, không cộng gộp):**
  - Backend non-PostgreSQL full suite (`pytest -q`): **1.790 passed, 0 failed, 74 skipped (opt-in PG)** trong `322.17s` (exit code `0`); `pip check` PASS; `alembic heads` = `006 (head)`.
  - PostgreSQL 16 trọng tâm (4 module trên DB tạm cô lập: `test_postgresql_migrations.py` 9 ca, `test_postgresql_constraints.py` 9 ca, `test_postgresql_reviews_concurrency.py` 5 ca, `test_postgresql_tracking_concurrency.py` 16 ca): **39 passed, 0 failed** trong `1332.19s` (exit code `0`), xác nhận đủ 16 bảng OLTP gồm `blind_evaluations`, 8 BI views và `alembic check` 0 drift. **35 ca PostgreSQL opt-in còn lại** thuộc 7 module không đổi chưa chạy lại trong đợt TASK 5.3.4 nhưng đã có bằng chứng PASS lịch sử.
  - Full-stack live-auth E2E (`e2e/auth.spec.ts --grep "với backend thật"` trên backend FastAPI + SQLite tạm cô lập): **2 passed** trong `8.9s` (exit code `0`), xác nhận đăng ký/đăng nhập/tải lại/đăng xuất cho `customer`/`vendor` và `POST /api/v1/tracking/events` chỉ gửi cho `customer`.
  - Frontend (Node `22.14.0`, npm `10.9.2`, `vite@5.4.21`, `vitest@3.2.7`): `npm ci`, `npm run typecheck`, `npm run lint` và `npm run build` (0 cảnh báo CSS) đều PASS; **417/417 Vitest passed** (`28/28` file, `77.01s`, exit code `0`); **52/52 Playwright E2E** (19 file API kiểm soát + 2 ca UI `auth.spec.ts`) PASS (`55.9s`, exit code `0`).
- **Hạn chế còn mở (OPEN):**
  - Toàn repo backend còn **18 cảnh báo Ruff lint legacy** và **7 file legacy** chưa đạt `ruff format --check` ở mã cũ (chưa gộp sửa trong đợt nghiệm thu).
  - Trên Windows có `core.autocrlf=true`, `npm run format:check` báo lệch dòng kết thúc CRLF/LF trên 226 file (đã xác nhận **0 lỗi định dạng thực tế** với `prettier --check --end-of-line crlf`).
  - Chưa chạy E2E trình duyệt nối trực tiếp PostgreSQL/BI/Superset thật cho toàn bộ luồng nghiệp vụ và chưa thu thập đủ 150 tình huống đánh giá mù thực tế từ người dùng.

## Đồng bộ giao diện Vị Việt với trang chủ (14/12/2026)

- Áp dụng màu vàng, xanh navy, phông Be Vietnam Pro và kiểu thẻ của trang chủ cho các màn hình React. Trang đăng nhập và đăng ký rút gọn phần giới thiệu trên điện thoại.
- Khách hàng có thể tìm từ thanh đầu trang, chọn vị trí, mở ảnh để xem món, thêm món và xem ảnh trong giỏ. Trang chủ và các trang bên trong dùng chung giỏ nhanh. Đã điều chỉnh bố cục trang quán, chi tiết món, khẩu vị, đánh giá gợi ý, đặt hàng và theo dõi đơn.
- Trang tài khoản hiển thị lối tắt theo vai trò. Các trang chủ quán và quản trị dùng chung kiểu điều hướng, biểu mẫu, bảng và thẻ số liệu. Giữ nguyên API, quyền truy cập và dữ liệu nghiệp vụ.
- Đã kiểm tra trực tiếp giao diện trên trình duyệt từ 360 px đến desktop. 54 ca Playwright đạt trên Edge, dùng SQLite riêng cho đăng ký và đăng nhập, dùng phản hồi API kiểm soát cho các luồng nghiệp vụ. 417 ca Vitest đạt khi chạy tuần tự. TypeScript, bản dựng, ESLint và Prettier trên tệp đã sửa đều đạt.
- Frontend Docker bật theo dõi thay đổi tệp mỗi 750 ms để nhận mã mới từ Windows. Đã thử thay đổi và khôi phục CSS, trình duyệt nhận cả hai lần mà không cần tải lại trang. Có thể đặt `CHOKIDAR_USEPOLLING=false` trong `.env` nếu hệ thống đã nhận sự kiện tệp ổn định.

## Docker, PostgreSQL và Apache Superset (14/12/2026)

- Đã chạy PostgreSQL 16.15, FastAPI, React/Vite trên Node 24 và Apache Superset 6.1.0 bằng Docker Compose. Backend chạy Alembic trước khi mở API. Cả bốn dịch vụ đạt `healthy`. Tác vụ `superset-init` hoàn tất với mã 0. Xem [hướng dẫn chạy và kiểm tra](HUONG_DAN_CAI_DAT.md#docker-và-apache-superset).
- Trên máy phát triển đã chép một lần từ SQLite vào PostgreSQL trống. Đã so sánh từng dòng ở cả 16 bảng, gồm 17 tài khoản, 15 quán, 158 món chuẩn, 116 món bán và 1 đơn mô phỏng. Hai cơ sở dữ liệu hoạt động độc lập. Không đưa dữ liệu cá nhân hoặc mật khẩu vào Git.
- Superset có database metadata riêng và tài khoản chỉ đọc 8 view BI. Dashboard có 6 thành phần và dùng thêm một tập dữ liệu ảo ghép hai view danh mục. Đã kiểm tra trên Edge, cả 6 truy vấn trả về thành công. Chỉ tiêu đơn hàng và doanh thu thực tế đều bằng 0 tại lúc kiểm tra. Chạy lại khởi tạo vẫn giữ một dashboard.
- 73 ca kiểm thử PostgreSQL đạt, gồm 9 ca migration tạm bỏ qua ở đợt đánh giá mù. Kiểm thử tích hợp Compose, `alembic check` và đối soát ETL đạt. Đã kiểm tra tìm món trên giao diện Docker qua proxy tới PostgreSQL. Phạm vi kiểm thử là môi trường phát triển trên máy cục bộ.

## Đánh giá mù gợi ý và Precision@5 (14/12/2026)

- Hoàn thiện luồng khách hàng tại `/evaluation` cho mục 26–27. Hai thuật toán dùng chung bộ lọc, giữ kín thứ hạng và dùng chung câu trả lời cho món trùng. Phiếu không tạo sự kiện gợi ý hoặc tương tác.
- Thêm [báo cáo theo đợt](../src/backend/README.md#đánh-giá-mù-gợi-ý), tách số liệu chạy thử, báo cáo riêng trường hợp thiếu 5 món, nhóm khách mới và nhóm có lịch sử. Chưa thu thập 150 tình huống thực tế hoặc đo tải API 10 người đồng thời.
- SQLite cục bộ đã sao lưu và nâng từ `005` lên `006`. Đối chiếu toàn bộ dòng trong 15 bảng cũ không có thay đổi. Alembic check và đối soát ETL đạt.
- Đã kiểm tra 303 ca backend liên quan, 417 ca frontend và 3 ca Playwright luồng khẩu vị, đánh giá với API giả lập. Đã kiểm tra giao diện 360px và 1280px. Build và lint đạt. Chưa chạy 9 ca migration trên PostgreSQL thật.

## Nhập món chuẩn ViFoodRec (14/12/2026)

- Triển khai `scripts.load_vifoodrec` theo mục C.8. [Báo cáo nguồn](../src/database/vifoodrec/README.md) có hướng dẫn tải CSV theo commit, xác minh SHA-256, chạy thử và nhập qua CLI hoặc Docker.
- Đã chọn 100 mã số từ 4.000 dòng gốc. Mã `VFR_*` cũ được giữ ở `catalog_alias` của danh mục mẫu. Có 11 liên kết giữa hai bộ. 34 món chưa xác minh vùng được giữ ở trạng thái đó. Mức cay chỉ mang tính tham khảo.
- Trên bản sao SQLite, lần nhập đầu thêm 100 món, lần kế tiếp thêm 0, các mã không thay đổi. Bộ mã hóa AI đọc đủ 100 món. Trên SQLite cục bộ đã sao lưu và bổ sung 100 món chuẩn, giữ nguyên 58 món chuẩn nội bộ và 116 món bán. Không đổi liên kết món của quán. Kiểm tra ETL đạt.
- 250 ca kiểm thử backend liên quan đã đạt, gồm kiểm tra xung đột, hoàn tác khi lỗi và giữ nguyên nhãn đã chỉnh sửa. Chưa chạy lại trên PostgreSQL hoặc Docker.

## Tra địa chỉ và chọn điểm giao trên bản đồ (14/12/2026)

- Trang chủ, tìm kiếm và thanh toán dùng chung `PlacePicker`. Khách có thể tìm địa điểm công cộng tại Việt Nam qua Photon, đặt ghim bằng Leaflet trên OpenStreetMap, định vị bằng trình duyệt hoặc nhập tọa độ. Dịch vụ ngoài chỉ được gọi sau thao tác của khách. [Hướng dẫn cấu hình và quyền riêng tư](../src/frontend/README.md#tra-địa-chỉ-và-chọn-điểm-trên-bản-đồ).
- Checkout giữ nội dung đã nhập cho đến khi khách chọn dùng địa chỉ tra được. Chọn điểm mới hoặc sửa địa chỉ yêu cầu xác nhận lại. Chưa có đối chiếu tự động giữa địa chỉ giao chi tiết và tọa độ.
- Đã chạy 417 ca Vitest, kiểm tra lại 47 ca liên quan sau tinh chỉnh và 10 kịch bản Edge với phản hồi kiểm soát. TypeScript, ESLint và build đạt. Thử riêng Photon bằng tên trường và gọi API tìm kiếm FastAPI trên SQLite cục bộ bằng tọa độ trả về. Chưa kiểm thử xuyên suốt với máy chủ ảnh bản đồ thật.

## Đối soát đơn hàng và KPI gợi ý (14/12/2026)

- Revision `005` bổ sung mã lượt hiển thị cho từng dòng đơn. Nhấp hợp lệ cùng khách, phiên và món trong 30 phút được xếp theo thời điểm rồi theo UUID. Python đối chiếu cả cờ và mã với SQL, tối đa ba truy vấn cho phép kiểm tra này.
- Tỷ lệ chuyển đổi chờ đủ 30 phút kể từ lần hiển thị hoặc nhấp cuối của phiên. Mặc định lọc tương tác mô phỏng. Trang quản trị hiển thị cả tỷ lệ hoàn tất trên các đơn đã kết thúc và tỷ lệ chung theo mục E.7. Xem [định nghĩa 9 KPI](../src/database/bi/README.md).
- Kiểm thử theo phạm vi thay đổi đạt 213 ca backend và 7 ca giao diện. Sau khi siết điều kiện lọc lượt hiển thị, chạy lại 151 ca backend liên quan đều đạt. Kiểm tra kiểu, ESLint và Ruff trên mã đã sửa đều đạt. Đã thử nâng và hạ migration trên SQLite tạm, chạy đối soát cả hai chế độ dữ liệu trên SQLite cục bộ.
- Đã kiểm tra sinh SQL PostgreSQL ngoại tuyến. Chưa chạy 9 ca migration trên PostgreSQL thật cho revision `005`. File PBIX vẫn là bản mẫu ngày 05/12. Xem [hướng dẫn cập nhật DAX](../src/database/powerbi/README.md) trước khi đối chiếu phiên bản mới.

## Sửa sau rà soát kiến trúc — đợt 2 (12/12/2026)

- Nối tracking frontend cho customer qua provider dưới AuthProvider: session_start/end, impression, click, add_to_cart và feedback. Thẻ chỉ tính hiển thị khi đạt 50% trong khung nhìn và tab đang hiện; prefetch API không tự tính impression. Click/feedback bảo đảm impression xếp trước; UI chỉ xác nhận phản hồi sau biên nhận server. Danh sách cũ bị ẩn khi đổi tài khoản/vị trí.
- Queue tách tài khoản/phiên, lưu sessionStorage có giới hạn, giữ UUID/payload/thời điểm khi retry, backoff và online flush; tách sự kiện lỗi vĩnh viễn và dừng khi không còn quyền. Journal chỉ giữ ID và metadata sự kiện, không lưu token, email, tên, địa chỉ hoặc tọa độ; đổi xác thực xóa queue cũ và hủy request. Storage lỗi dùng bộ nhớ với session_id nhất quán. Pagehide/keepalive là best effort, không bảo đảm khi tab bị đóng đột ngột. Chi tiết ở `EVENT_CATALOG.md`.
- CartProvider ghi sự kiện theo kết quả reducer đã chấp nhận: thêm/tăng số phần hoặc xác nhận đổi quán. Hủy, giảm/xóa và thao tác lỗi không ghi thêm giỏ. Tham chiếu click chỉ giữ cho đúng món/tài khoản/phiên trong 30 phút, kể cả qua điều hướng/reload.
- Phát hiện bản merge `37abfe5` có lỗi cú pháp và thiếu khai báo/import trong AI làm backend không khởi động. Đã khôi phục phần xử lý nguyên liệu thực tế, lời giải thích trung lập và lọc độ phổ biến từ nhánh nhóm; giữ cờ mô phỏng đợt 1. Hợp nhất hai bộ chuẩn hóa vùng vào `region_normalizer.py`, giữ cả alias không dấu/khoảng trắng và xóa `regions.py` đã trùng trách nhiệm. Kiểm thử cũ về request có món mô phỏng được cập nhật kỳ vọng đúng nguồn.
- Frontend đạt 413 kiểm thử, gồm 17 ca queue/UI mới; typecheck/lint/build đạt. Hai Playwright tracking và 13 hồi quy checkout/đơn/khẩu vị/đánh giá/giỏ/quản trị đạt với API kiểm soát. Backend đạt 228 ca AI/gợi ý/tracking; Ruff đạt cho các file backend sửa. Chưa chứng minh browser → PostgreSQL/BI thật; không đổi migration, `.env`, seed hoặc DB ứng dụng, chưa stage/commit/push.
- Hồi quy toàn bộ backend sau khi sửa hợp nhất: 1.695 ca đạt, 73 ca PostgreSQL bỏ qua với `RUN_POSTGRES_TESTS=0`. Các kiểm thử SQLite dùng DB tạm; không nâng migration hoặc thay dữ liệu của DB đang dùng trong đợt này.
- Đợt tiếp theo kiểm tra quy thuộc ETL/BI dựa trên mã sau merge (đã có migration `004` và một số màn hình thống kê từ nhánh nhóm), tránh triển khai trùng nội dung đã được bổ sung.

## Sửa sau rà soát kiến trúc — đợt 1 (12/12/2026)

- Hoàn thiện ba việc đầu tiên theo thứ tự đã thống nhất: mock API Cloudinary trong kiểm thử thực đơn; chuẩn hóa vùng miền khi AI tính điểm/sinh lý do; lấy cờ mô phỏng từ nguồn DB thay vì ghi cố định false. Giới hạn Vitest ở hai worker để tránh timeout do tranh CPU giữa các bộ UI nặng.
- AI hiểu `Bắc/Trung/Nam`, `Miền Bắc/Trung/Nam`, biến thể không dấu và mã seed `north/central/south`; không sửa nhãn đã lưu và không đoán vùng chưa biết thành miền Bắc. Encoder cũng đọc đúng `CanonicalDish.spice_level` của ORM bên cạnh `spiciness_level` trong seed/scorer.
- Request gợi ý mang cờ mô phỏng nếu tài khoản hoặc một món trả về là mô phỏng; từng impression giữ nguồn tài khoản/món. Nguồn món tính cả món bán, quán và món chuẩn. Sự kiện lấy cờ từ tài khoản, nguồn món hiện tại và request/impression tham chiếu; sự kiện phiên chỉ theo tài khoản. Retry cùng event_id giữ nguyên nguồn đã ghi. Không cho client tự khai báo cờ, không sửa lịch sử cũ hoặc migration.
- Thêm `test_recommendations.py`: so sánh vector theo alias, phân biệt vùng chưa biết, chuẩn hóa alias trùng, trường độ cay ORM/seed, thứ hạng/lý do qua API thật và cờ nguồn ở request/impression. Mở rộng kiểm thử tracking cho từng nguồn cờ, thêm giỏ không có request và retry giữ dữ liệu ban đầu. 65 kiểm thử gợi ý/tracking đạt; frontend đạt 389/389 ca với lệnh mặc định sau khi cấu hình worker, typecheck/build/lint đạt; Ruff/format đạt cho các file backend thay đổi. Benchmark mô phỏng tiếp tục đạt; không thay cho đánh giá người dùng hoặc tải đồng thời.
- Hồi quy toàn bộ backend sau sửa: 1.413 ca đạt, 67 ca PostgreSQL bỏ qua khi `RUN_POSTGRES_TESTS=0`; không chạy PostgreSQL thật trong đợt này. Không thay DB ứng dụng, dữ liệu quán/món hay `.env`; chỉ thêm ba file nguồn/kiểm thử cần thiết, không tạo script thử chạy một lần hoặc ảnh chụp tạm.
- Chưa triển khai tracking frontend, quy thuộc ETL/BI, màn hình còn thiếu hoặc tự commit trong đợt này. Các bước tiếp theo giữ đúng thứ tự rà soát đã thống nhất; thay đổi đợt 1 có thể gom thành một commit sau khi kiểm tra.

Mỗi lượt triển khai chỉ thêm một phần để nhóm kiểm tra và commit riêng. Trình tự dưới đây theo phần F của [thiết kế](THIET_KE_CAU_TRUC.md). Có file khung không đồng nghĩa chức năng đã hoàn tất.

Các nhãn Phase 1.1–1.7 dưới đây là cách chia nhỏ **bước 5 của mục F** để commit riêng từng model, không phải tên mục nguyên bản của tài liệu. Migration dùng bước 6, ERD/từ điển dữ liệu dùng bước 7. Bảng tiến độ phản ánh trạng thái hiện tại; các mục kết quả bên dưới giữ mốc kiểm tra của từng lượt triển khai.

| Phần | Nội dung | Trạng thái trong mã nguồn hiện tại |
| :--- | :--- | :--- |
| Phase 0 | Cấu hình môi trường, Docker, backend/frontend chạy tối thiểu | Đã chuẩn bị; xem hướng dẫn cài đặt và kết quả kiểm tra |
| Phase 1.1 | `users/models.py`: tài khoản và vai trò | Có model, kiểm thử, migration 001 và API auth backend |
| Phase 1.2 | `preferences/models.py`: khẩu vị | Có model/migration và API GET/PUT F.10.7 |
| Phase 1.3 | `restaurants/models.py`: quán và thành viên quản lý | Có model/migration và API hồ sơ, duyệt/tạm ngừng ở F.10.1 |
| Phase 1.4 | `menu/models.py`: món chuẩn, món bán, nguyên liệu | Có bốn model/migration; API thực đơn và catalog ở F.10.2 |
| Phase 1.5 | `orders/models.py`: đơn, món đặt và lịch sử | Có model/migration, service và API đơn COD F.10.5 |
| Phase 1.6 | `reviews/models.py`: đánh giá món | Có model/migration và POST đánh giá món đã mua F.10.6 |
| Phase 1.7 | `tracking/models.py`: yêu cầu gợi ý, hiển thị, sự kiện | Có ba model, kiểm thử, migration 001; API nhận sự kiện ở F.10.8 |
| F.6 | Migration khởi tạo | Đã có revision 001 tạo 15 bảng; kiểm thử SQLite và SQL PostgreSQL offline |
| F.7 | ERD và từ điển dữ liệu | Đã mô tả 15 bảng, từng cột, ràng buộc và 24 FK theo revision 001 |
| F.8 — backend | Đăng ký, đăng nhập, JWT, refresh và guard | Đã có API, 84 kiểm thử auth và tích hợp giao diện |
| F.8 — frontend | AuthContext, useAuth, API client và trang/layout | Đã có auth; giao diện được hoàn thiện theo Material Design 3 |
| F.9 | Kiểm thử auth | Backend 84 ca; frontend 54 ca unit/UI và bốn kịch bản E2E đạt |
| F.10.1 | Hồ sơ quán vendor, duyệt/tạm ngừng admin và quán công khai | Có tám thao tác API, 92 kiểm thử backend; hồ sơ vendor ở F.12.8, duyệt admin chưa có UI |
| F.10.2 | Thực đơn vendor, catalog admin và món công khai | Có 17 thao tác API, 167 kiểm thử backend; UI thực đơn vendor ở F.12.9, catalog admin chưa có UI |
| F.10.3 | Tìm món/quán theo chữ, Haversine và phạm vi giao | Có hai GET công khai, 99 kiểm thử backend; SearchPage ở F.12.2, đã tích hợp bản đồ trên giao diện |
| F.10.4 | Quy tắc chuyển trạng thái và lịch sử đơn | Có state machine/service và 167 kiểm thử, đã nối API F.10.5 |
| F.10.5 | Tạo đơn COD, idempotency và API đơn hàng | Có 11 thao tác API customer/vendor; UI customer ở F.12.5–F.12.6, vendor chưa có UI |
| F.10.6 | Đánh giá món đã mua sau đơn hoàn tất | Có POST customer, 30 kiểm thử backend; ReviewForm ở F.12.7; API đọc theo đơn và công khai theo món thêm 17 kiểm thử, chưa có sửa/xóa |
| F.10.7 | Hồ sơ khẩu vị năm câu hỏi | Có GET/PUT customer, 36 kiểm thử backend; PreferencePage ở F.12.1 |
| F.10.8 | Tiếp nhận sự kiện tương tác | Có API batch, idempotency và kiểm tra impression; UI trang chủ/giỏ đã nối sáu sự kiện, queue retry theo tài khoản/phiên; xem đợt 2 và EVENT_CATALOG |
| F.10.9 | Thống kê quán của vendor | Có `GET /vendor/stats` theo khoảng ngày giờ Việt Nam: đơn theo trạng thái, doanh thu completed, tỷ lệ hoàn tất, top món, đánh giá, chuỗi theo ngày; 17 kiểm thử backend; đã có StatsPage tại `/vendor/stats` |
| F.11.1 | Kiểu dữ liệu và API client công khai frontend | Có tám hàm đọc quán/món/danh mục/tìm kiếm, SearchPage dùng API ở F.12.2 |
| F.11.2 | API client nghiệp vụ khách hàng | Có bảy hàm khẩu vị/đơn COD/đánh giá, UI đã nối ở F.12.1 và F.12.5–F.12.7 |
| F.11.3 | API client chủ quán | Có 15 hàm hồ sơ/thực đơn/xử lý đơn; hồ sơ và thực đơn đã nối UI F.12.8–F.12.9, đơn chưa có UI |
| F.11.4 | API client quản trị | Có 11 hàm duyệt/tạm ngừng quán, món chuẩn/nguyên liệu và 28 kiểm thử mới; chưa có màn hình F.12 |
| F.12.1 | Màn hình khẩu vị customer | Có route /onboarding/taste, đọc/lưu, validation, bỏ qua; 13 ca unit/UI và hai kịch bản trình duyệt mới |
| F.12.2 | Chọn vị trí và tìm món/quán | Có tra địa chỉ Photon, chọn ghim, định vị, nhập tay và xem bản đồ từng quán có tọa độ đã xác minh |
| F.12.3 | Chi tiết quán/thực đơn/món | Có hai route công khai, liên kết từ tìm kiếm, phân trang; thêm món vào giỏ ở F.12.4 |
| F.12.4 | Giỏ hàng một quán | Có /cart, CartContext/useCart, thêm/gộp/sửa/xóa, đổi quán và link checkout |
| F.12.5 | Checkout COD và chống gửi trùng | Có /checkout customer, CheckoutForm/useIdempotency, xác nhận địa chỉ/tọa độ, gửi API và link theo dõi đơn |
| F.12.6 | Lịch sử/chi tiết đơn customer | Có /orders và /orders/:id, phân trang/snapshot/timeline, polling và hủy pending; đánh giá ở F.12.7 |
| F.12.7 | Đánh giá món sau mua | Có ReviewForm trong đơn completed, sao/nhận xét/validation và POST; chưa có API đọc lại/sửa/xóa review |
| F.12.8 | Hồ sơ quán vendor | Có /vendor/profile, tạo/xem/sửa, trạng thái duyệt và nhận đơn |
| F.12.9 | Thực đơn và nguyên liệu vendor | Có /vendor/menu, tạo/sửa món, chọn món chuẩn/nguyên liệu thực tế phân trang và xác nhận ngừng bán |
| F.10 còn lại | Các nghiệp vụ khác | Tiếp tục tách từng module để commit |
| Phase 2 | Nghiệp vụ giao dịch, vendor/admin và giao diện | Có backend nghiệp vụ, frontend API, UI customer, hồ sơ/thực đơn vendor; đơn vendor và admin chưa có UI |
| Phase 3 | AI, tracking và dữ liệu | Đã có API/UI gợi ý và tracking; cần tiếp tục kiểm chứng tích hợp ETL/BI |
| Phase 4 | ETL, BI, Power BI và đánh giá | Revision `005` gồm 4 fact, 4 dimension, 6 cặp đối soát, 14 kiểm tra chất lượng và 9 KPI. Có `/admin/data-quality`, `/admin/users`, `/vendor/stats`. Báo cáo Power BI mẫu 4 trang dùng dữ liệu mô phỏng ở bản `004`, cần cập nhật công thức và kiểm chứng lại trên PostgreSQL. |
| Phase 5 | Tích hợp, kiểm thử và bàn giao | Chưa thực hiện |

Phần đã soạn trước cho các phase sau được lưu cục bộ trong `.runtime/pending-implementation/`, được `.gitignore` bỏ qua. Đây là bản nháp tham khảo, chưa phải thay đổi để commit ở lượt này; mỗi phần phải được kiểm tra lại khi đưa vào dự án.

Thư mục nháp cũng được Docker bỏ qua, chưa có file nào trong đó được Git theo dõi và mã ứng dụng trong `src/` không tham chiếu nó. Do không được commit/push, thư mục này không có trên GitHub hoặc khi clone mới. Xóa thư mục, mất máy hoặc dùng `git clean -fdx` có thể làm mất bản nháp; không coi đó là bản sao lưu dài hạn. Các file đã hoàn thiện phải nằm trong `src/` và được commit riêng, không phụ thuộc vào bản nháp. Bản nháp có thể cũ so với models hiện tại nên không chép đè nguyên trạng hoặc dùng `git add -f` để đưa cả `.runtime/` vào repo.

Không tạo file `.pbix` rỗng thay cho sản phẩm Power BI và không đánh dấu các khảo sát, thử nghiệm người dùng hay kết quả nghiệm thu là hoàn tất khi chưa thực hiện.

## Kết quả kiểm tra Phase 0

- Backend: 5 kiểm thử đạt (health/request ID, định dạng lỗi, CORS, cấu hình URL DB).
- Frontend: `npm run build` và `npm run format:check` đạt.
- Chưa kiểm chứng Docker/PostgreSQL vì môi trường phát triển không có Docker CLI.
- Bộ khung, phần hợp nhất tài liệu, toàn bộ models F.5, migration F.6, tài liệu dữ liệu F.7 và auth backend F.8 đã được commit. Frontend auth được triển khai riêng; tiếp theo là các API nghiệp vụ F.10.

## Phần tài khoản và vai trò

- Thêm `app/users/models.py` với `User` và `UserRole` (`customer`, `vendor`, `admin`).
- Email được chuẩn hóa ở ORM và có ràng buộc duy nhất; vai trò có CHECK constraint ở DB.
- Thêm `is_simulated`, thời điểm tạo và các mặc định ở ORM/DB.
- Alembic đã đăng ký metadata của User; chưa sinh migration hoặc tạo bảng trong DB ứng dụng.
- Kiểm thử ràng buộc dùng SQLite trong bộ nhớ. Chưa kiểm chứng trên PostgreSQL.
- Kết quả: 20 kiểm thử đạt, gồm 15 ca User model và 5 ca kiểm tra nền tảng.
- Phần User model đã được người dùng commit; không tự commit/push hoặc gộp module khác vào commit đó.

## Phần hồ sơ khẩu vị

- Theo đúng đường dẫn `src/backend/app/preferences/models.py` ở mục F.5; thêm package và đăng ký metadata với Alembic.
- Mục C.5 yêu cầu khẩu vị năm câu nhưng chưa định nghĩa các cột. Đối chiếu mục bản đồ route/luồng khách mới của `src/frontend/README.md`, chốt năm nội dung: vùng miền, mức cay, nguyên liệu thích, nguyên liệu cần tránh và mức sẵn sàng thử món mới.
- Các trường tương ứng là `regions`, `spice_level`, `liked_ingredients`, `avoided_ingredients`, `exploration_level`; quy ước mức cay 0–3 và khám phá 0–2 được ghi trong README backend để API/UI dùng thống nhất.
- `user_id` là khóa chính và khóa ngoại tới User: mỗi tài khoản tối đa một hồ sơ; xóa tài khoản sẽ xóa hồ sơ đi kèm. Bỏ qua khai báo được biểu diễn bằng việc chưa có hồ sơ.
- Các danh sách không dùng chung mặc định giữa tài khoản, được chuẩn hóa khi gán và lưu được cập nhật tại chỗ qua MutableList.
- Kết quả: 54 kiểm thử đạt, gồm 34 ca Preference và 20 ca User/nền tảng. Kiểm thử dữ liệu dùng SQLite; chưa kiểm chứng PostgreSQL.
- Chưa tạo migration, API khẩu vị, bộ mã hóa vector hoặc giao diện khẩu vị. Các nội dung đó vẫn ở phần sau theo Markdown.
- Phần Preference model đã được người dùng commit; các module soạn trước trong `.runtime/` tiếp tục được bỏ qua và không đưa vào cùng lượt.

## Phần quán và người quản lý

- Theo đúng mục F.5, bổ sung `Restaurant` và `RestaurantMembership` tại `src/backend/app/restaurants/models.py`; Alembic đã nhận metadata của cả hai.
- Theo mục C.5 và D.15/17/18/22, lưu hồ sơ quán, tọa độ, giờ mở cửa, bán kính giao, trạng thái duyệt, cờ nhận đơn và liên kết người quản lý.
- Chi tiết kiểu cột, trạng thái `pending`/`approved`/`suspended`, bán kính tối đa 50 km, cờ nhận đơn mặc định false, giờ phục vụ qua đêm/cả ngày được ghi trong README backend. Đây là quy ước triển khai bổ sung cho phần Markdown chưa mô tả từng cột.
- Với API `/vendor/restaurant` của bản thiết kế, MVP chọn mỗi tài khoản tối đa một quán; một quán có thể có nhiều tài khoản quản lý. PK/FK ngăn liên kết trùng và tham chiếu thiếu. Xóa tài khoản/quán đang có membership bị chặn, cần xử lý liên kết trước.
- Chưa kiểm tra quyền API hoặc tự gán quyền theo membership; auth/vendor sẽ kiểm tra vai trò và quyền sở hữu ở phần sau.
- Kết quả: 105 kiểm thử đạt, gồm 51 ca phần quán và 54 ca đã có. Kiểm thử dữ liệu dùng SQLite; chưa kiểm chứng PostgreSQL.
- Chưa tạo migration, API CRUD, kiểm tra đang mở cửa hoặc bộ lọc khoảng cách; chưa thêm models thực đơn ở lượt này.
- Phần quán/người quản lý đã được người dùng commit; không gộp thêm models thực đơn vào commit đó.

## Phần món chuẩn, thực đơn và nguyên liệu

- Theo mục F.5, thêm CanonicalDish, MenuItem, Ingredient và MenuItemIngredient tại `src/backend/app/menu/models.py`; Alembic đã nhận metadata.
- Theo mục C.5 và D.16/33/34, tách đặc trưng món chuẩn khỏi tên/giá/khả dụng của từng món bán và nguyên liệu thực tế của quán. Có mã nguồn truy vết và cờ dữ liệu mô phỏng.
- Giá là số nguyên VNĐ trong (0, 10.000.000]; mức cay 0–3; các giới hạn text và mặc định cờ bán/xác nhận nguyên liệu được ghi trong README backend. Đây là chi tiết triển khai bổ sung cho phần Markdown chưa định nghĩa từng cột.
- PK/FK bảo vệ liên kết quán, món chuẩn và nguyên liệu; khóa ghép chống lặp nguyên liệu của một món bán. Không tự sao chép nguyên liệu đặc trưng thành nguyên liệu thực tế.
- Kết quả: 155 kiểm thử đạt, gồm 50 ca thực đơn và 105 ca đã có. Kiểm thử dữ liệu dùng SQLite; chưa kiểm chứng PostgreSQL.
- Chưa tạo migration, seed, API quản lý thực đơn, kiểm tra quyền vendor hoặc thuật toán lọc nguyên liệu; các phần đó vẫn chờ đúng bước trong Markdown.
- Đã kiểm tra bản nháp cục bộ không bị theo dõi bởi Git hoặc tham chiếu từ mã nguồn chạy chính; ghi thêm README cảnh báo bản nháp có thể cũ ngay trong thư mục nháp.
- Phần thực đơn đã được người dùng commit; không gộp models đơn hàng vào commit đó.

## Phần đơn hàng, món đặt và lịch sử trạng thái

- Theo mục F.5, thêm Order, OrderItem và OrderStatusHistory tại `src/backend/app/orders/models.py`; Alembic đã nhận metadata.
- Theo C.5, D.10–13 và E.2, lưu dữ liệu giao dịch, tên/giá tại thời điểm đặt, đủ bảy trạng thái, lịch sử tài khoản thao tác/thời điểm/lý do. Từ chối đơn bắt buộc có lý do.
- Theo E.4/E.5, idempotency key có UNIQUE toàn bảng và cùng session sử dụng UUID v4; lưu thêm SHA-256 của nội dung yêu cầu để hỗ trợ service gửi lặp sau này. Model chưa thực hiện phản hồi HTTP hoặc cửa sổ 24 giờ.
- Tổng tiền dùng BIGINT, snapshot dùng số nguyên VNĐ, mỗi món tối đa một dòng/đơn. FK bảo vệ dữ liệu giao dịch đang có tham chiếu. Các giới hạn và phần kiểm tra nghiệp vụ chưa triển khai được ghi rõ trong README backend.
- Kết quả: 219 kiểm thử đạt, gồm 64 ca dữ liệu đơn hàng và 155 ca đã có. Kiểm thử dùng SQLite; chưa kiểm chứng PostgreSQL. Chưa thay thế các ca giao dịch/API và state machine trong Markdown.
- Chưa có migration, tạo đơn qua API, transaction đặt đơn, kiểm tra quyền, tính tổng/snapshot tự động hoặc state machine.
- Phần đơn hàng đã được người dùng commit; không gộp Review hoặc tracking vào commit đó.

## Phần đánh giá món đã mua

- Theo mục C.5, D.14 và F.5, thêm Review tại `src/backend/app/reviews/models.py`, đăng ký metadata với Alembic.
- Liên kết Review tới Order, MenuItem, User và dùng FK ghép tới đúng cặp OrderItem để không đánh giá một món chỉ tồn tại ở đơn khác.
- UNIQUE ngăn đánh giá trùng một món trong một đơn; điểm nguyên 1–5, nhận xét tùy chọn tối đa 2000 ký tự. Lưu thời điểm UTC và cờ dữ liệu mô phỏng; đây là quy ước dữ liệu chi tiết trong README backend.
- Quan hệ đọc OrderItem giữ liên kết với tên/giá snapshot của lần mua. FK bảo vệ dữ liệu giao dịch đang được đánh giá tham chiếu.
- Kết quả: 252 kiểm thử đạt, gồm 33 ca Review và 219 ca đã có. Kiểm thử dữ liệu dùng SQLite; chưa kiểm chứng PostgreSQL.
- Chưa có migration/API đánh giá hoặc kiểm tra đơn hoàn tất/người gửi sở hữu đơn; service/auth sẽ thực hiện ở mục F.10. Không trộn Review với feedback gợi ý.
- Phần Review đã được người dùng commit; không gộp tracking vào commit đó.

## Phần yêu cầu gợi ý, hiển thị và tương tác

- Theo C.5, D.6/7/20/21, E.5 và F.5, thêm đúng ba model RecommendationRequest, RecommendationImpression và InteractionEvent tại `src/backend/app/tracking/models.py`, đăng ký metadata với Alembic.
- Request có UUID do backend sinh và phiên bản thuật toán; Impression không lặp món/thứ hạng trong Top 5. `displayed_at` mặc định NULL để tách món được trả về khỏi món thực sự được nhìn thấy.
- `event_id` do client cấp là PK; FK ghép bảo vệ chủ sở hữu/session/request và món trong danh sách gợi ý. Cart ngoài gợi ý và sự kiện phiên không bắt buộc request. Feedback nhận 0/1, độc lập Review.
- Chốt sáu mã sự kiện theo nội dung tracking trong Markdown; thống nhất ba tên `rec_*` từng được đề xuất trong README frontend thành `impression`, `click`, `feedback`, và mô tả riêng occurred_at/received_at. Chưa có client hoặc API tracking thực thi.
- Kết quả: 318 kiểm thử đạt, gồm 66 ca tracking và 252 ca đã có. Kiểm thử dữ liệu dùng SQLite; chưa kiểm chứng PostgreSQL.
- Đã khai báo đủ các models liệt kê ở F.5. Chưa tạo migration F.6, API tiếp nhận, kiểm tra thời gian/hiển thị, ETL/quy thuộc/KPI hoặc model đánh giá mù ở phần AI sau.
- Phần models tracking đã được người dùng commit; migration được triển khai ở lượt riêng sau đó.

## Migration khởi tạo F.6

- Tạo `alembic/versions/001_initial_schema.py`, revision gốc `001`, đúng 15 bảng OLTP đã chốt ở F.5. Không nhập models đang phát triển trong file migration, không đưa bảng BI/đánh giá mù chưa triển khai vào schema ban đầu.
- Có PK, FK, UNIQUE, CHECK, index và mặc định phía DB; `downgrade` bỏ theo thứ tự ngược phụ thuộc. Mặc định Boolean dùng `sa.false()` để sinh SQL đúng cho cả PostgreSQL/SQLite.
- Cấu hình Alembic dùng `%(here)s` để không phụ thuộc thư mục chạy lệnh, bật so sánh kiểu/mặc định và bật FK khi migrate SQLite. Sửa lỗi escape URL kết nối hai lần với ký tự `%`.
- Thêm lệnh `migrate-status`, `migrate-check` và hướng dẫn nâng schema local/Docker; chưa chạy migration vào DB ứng dụng của người dùng. Chưa có seed/API/BI.
- Thêm hỗ trợ so sánh mặc định JSON dạng literal trên PostgreSQL để tránh dùng toán tử bằng không được hỗ trợ cho kiểu `json`; các kiểu khác tiếp tục dùng cơ chế Alembic.
- Toàn bộ 341 kiểm thử đạt, gồm 23 ca migration: nâng/hạ/nâng lại khi có dữ liệu, chạy head lặp không xóa dữ liệu, đối chiếu PK/FK/index/UNIQUE/CHECK, phát hiện schema lệch, ghi dữ liệu ORM trên schema do migration tạo, URL/đường dẫn, mặc định JSON và SQL PostgreSQL offline.
- PostgreSQL/Docker thực tế chưa được kiểm chứng vì môi trường không có CLI/server tương ứng. Các thao tác nâng/hạ kiểm thử dùng SQLite tạm; không sử dụng DB cần giữ dữ liệu.
- Migration đã được người dùng commit tại `c3b8c76`; ERD và từ điển dữ liệu F.7 được triển khai ở lượt riêng tiếp theo.

## ERD và từ điển dữ liệu F.7

- Thêm `docs/ERD.md` với ba sơ đồ Mermaid chia theo tài khoản/thực đơn, giao dịch/đánh giá và tracking; bao phủ đủ 15 bảng. Ghi rõ PK/FK/UNIQUE ghép, lực lượng quan hệ và danh mục 24 FK cùng ON DELETE.
- Thêm `docs/TU_DIEN_DU_LIEU.md` mô tả mọi cột, kiểu hướng PostgreSQL, NULL, mặc định DB, khóa, CHECK, UNIQUE và index của revision `001`.
- Phân biệt ràng buộc DB với chuẩn hóa/validator ORM và nghiệp vụ chưa triển khai; đặc biệt quyền đánh giá, tính tổng/cùng quán, state machine, UUID v4 và hiển thị thực tế trước khi tính KPI.
- Liên kết tài liệu từ README nhóm/backend/database. Không thay đổi schema, không đưa bảng BI/đánh giá mù hoặc API auth vào phần này.
- Đối chiếu tự động đủ 15 bảng, 103 cột (kiểu/NULL/mặc định), các tên constraint/index và 24 FK; kiểm tra cấu trúc ba sơ đồ Mermaid cùng 57 liên kết cục bộ. Đối chiếu danh sách bảng/cột/FK với revision `001`; không chạy lại kiểm thử nghiệp vụ vì chỉ thay đổi tài liệu. PostgreSQL thực tế vẫn chưa được kiểm chứng.
- Tài liệu F.7 đã được người dùng commit tại `bade3f3`; auth F.8 được triển khai ở lượt riêng tiếp theo.

## Auth backend F.8 và kiểm thử F.9

- Tạo đủ `app/auth/__init__.py`, `schemas.py`, `utils.py`, `service.py`, `dependencies.py`, `router.py`; mount dưới `/api/v1/auth`. Đăng ký trả UserOut 201, đăng nhập/refresh trả cặp JWT và UserOut, GET `/me` xác thực access token.
- Đăng ký chỉ nhận customer/vendor, mặc định customer; không cho tự đăng ký admin hoặc truyền trường thừa. Email trim/lower và UNIQUE chống tạo trùng kể cả trường hợp chạy đồng thời; rollback khi lỗi DB.
- Băm mật khẩu bằng Passlib PBKDF2-SHA256, 600.000 vòng và salt ngẫu nhiên, giữ nguyên mật khẩu Unicode/khoảng trắng. Requirements không còn cần extra bcrypt. Không trả password/hash hoặc input nhạy cảm trong lỗi validation.
- JWT HS256 có issuer/audience, thời điểm cấp/hết hạn, subject, jti và loại access/refresh. Chặn SECRET_KEY mẫu/ngắn khi sử dụng JWT, thêm cấu hình hạn refresh; health/docs vẫn hoạt động khi chưa cấu hình khóa.
- `get_current_user` đọc User từ DB; `require_role(*roles)` và `require_vendor_owner` kiểm tra vai trò hiện tại/membership đúng quán. Chưa công bố API nghiệp vụ vendor/admin; guard được thử qua route của ứng dụng kiểm thử.
- Refresh là JWT không lưu trạng thái; cấp mới không thu hồi token cũ, chưa có denylist/thu hồi thiết bị/logout phía máy chủ. Chưa có xác minh email, khôi phục mật khẩu hoặc giới hạn tần suất đăng nhập. Những giới hạn này được ghi trong API contract.
- Thêm `docs/API_CONTRACT.md`, cập nhật hướng dẫn SECRET_KEY và tài liệu liên quan. Không đổi schema hoặc sửa revision `001`; chưa đưa frontend auth vào cùng phần.
- Toàn bộ 425 kiểm thử đạt, gồm 84 ca auth và 341 ca đã có. Auth được thử trên SQLite tạm do migration thật tạo, gồm API, validation, token sai/hết hạn/thiếu claim, refresh, vai trò, quyền sở hữu quán và lỗi DB; Ruff đạt trên các file Python của phần thay đổi.
- Auth backend đã được người dùng commit tại `dd97505`. Ở mốc backend chưa thử frontend; kết quả tích hợp được bổ sung trong phần frontend riêng bên dưới. PostgreSQL/Docker thực tế chưa được kiểm chứng.

## Frontend auth F.8 và kiểm thử tích hợp

- Tạo `api/client.ts`, `api/auth.ts`, `contexts/AuthContext.tsx`, `hooks/useAuth.ts`, types auth, trang login/register và đủ bốn component layout theo Markdown. Có trang giới thiệu, thông tin tài khoản, 403/404; `/vendor` và `/admin` hiện chỉ có thông tin tài khoản với guard, chưa phải dashboard nghiệp vụ.
- Đăng ký customer/vendor, xác nhận mật khẩu và chuyển về login; đăng nhập chuyển theo vai trò hoặc đích nội bộ được cho phép. Không tự cấp admin. Form có nhãn/autocomplete, lỗi, trạng thái chờ và khóa gửi lặp.
- localStorage chỉ lưu hai token; User/role lấy lại qua `/me`. API client timeout 15 giây, refresh một lần khi 401, dùng chung refresh cho request đồng thời, xóa phiên khi refresh bị từ chối; lỗi mạng/5xx giữ phiên để thử lại. Đồng bộ storage giữa các tab; logout/đổi tài khoản chặn phản hồi cũ khôi phục phiên.
- Giao diện co giãn, điều hướng bàn phím, liên kết bỏ qua điều hướng và thông báo khi storage bị chặn. Không thêm khẩu vị, menu, giỏ hàng hoặc dashboard vào cùng phần auth.
- Thêm Vitest/Testing Library/jsdom và Playwright cùng lockfile, cấu hình/script kiểm thử. 43 ca unit/UI đạt (token, refresh, race, storage, validation, vai trò); ba kịch bản Playwright/Edge đạt với backend thật trên SQLite tạm tạo bằng migration `001` (customer/vendor, tải lại, chặn admin, logout và bố cục 1280px/390px). Đã xem ảnh desktop/mobile và sửa khoảng trắng tiêu đề mobile.
- Build/typecheck nguồn + tests/config, lint và format check đạt. Không đổi schema hoặc mã backend; 425 kiểm thử backend đạt tại commit trước. Chưa chạy PostgreSQL/Docker, chưa đánh giá trải nghiệm người dùng thật. npm audit còn bốn cảnh báo từ Vite 5/React Router 6 đã có; chưa nâng major trong phần này.
- Frontend auth ban đầu đã được người dùng commit tại `6c112c2`. Người dùng yêu cầu thiết kế lại login/register theo Material Design 3 trước khi thực hiện F.10.

## Hoàn thiện giao diện auth theo Material Design 3

- Giữ React/TypeScript và API auth hiện có. Tách khung auth khỏi điều hướng nghiệp vụ, bố cục desktop hai phần, mobile rút gọn thương hiệu; dùng design tokens màu MD3, card 28px, nút pill và minh họa SVG tối giản.
- Be Vietnam Pro và Material Symbols Rounded phục vụ cục bộ, kèm giấy phép; không thêm MUI hoặc đăng nhập Google. Có AuthField/AuthButton/AuthDialog dùng chung, loading/lỗi khôi phục phiên đồng bộ thiết kế.
- Nhãn luôn hiển thị, hiện/ẩn từng mật khẩu, validation tiếng Việt dưới trường, focus lỗi đầu tiên, giữ dữ liệu sau lỗi, chặn gửi lặp, autofill/Enter, vùng chạm 48px, transition 180ms và reduced motion. Đã thử Escape/khôi phục focus của dialog bằng trình duyệt.
- Ghi nhớ đăng nhập có hành vi thực: bật lưu localStorage, tắt lưu sessionStorage; refresh bảo toàn lựa chọn, logout xóa cả hai, lỗi ghi storage không để token tài khoản cũ tồn tại ngoài ý muốn.
- Checkbox đồng ý điều khoản/bảo mật chặn đăng ký khi chưa chọn; các liên kết mở nội dung cho bản thử nghiệm. Backend chưa lưu chấp thuận; quên mật khẩu chỉ mở hướng dẫn vì chưa có API reset. Không mô phỏng đăng nhập thành công.
- 54 kiểm thử unit/UI và bốn kịch bản Playwright/Edge đạt với backend thật trên SQLite tạm; kiểm tra login/register ở 360/390/768/1280px, trạng thái lỗi, bàn phím, checkbox ghi nhớ và reduced motion. Build/typecheck, lint, format check đạt; không đổi mã backend/schema.
- Giao diện auth đã được người dùng commit tại `981571d`; các phần F.10 được triển khai riêng bên dưới.

## Hồ sơ và duyệt quán F.10.1

- Tiếp tục phần F sau khi hoàn thiện giao diện auth. Theo yêu cầu người dùng, không triển khai reset mật khẩu hoặc lưu chấp thuận điều khoản trong lượt này.
- Thêm schema/service/router của `restaurants/`, và module `vendor/`, `admin/` cho hồ sơ/duyệt quán; đăng ký trong production app. Hai GET công khai chỉ trả approved và có phân trang; vendor POST/GET/PUT chỉ tác động quán lấy từ membership; admin GET/approve/suspend yêu cầu đúng vai trò.
- Tạo Restaurant và membership cùng transaction, chặn liên kết trùng và rollback khi ghi lỗi. Quán mới pending/không nhận đơn; pending/suspended không bật nhận đơn được. Suspend luôn tắt nhận đơn, approve không tự bật lại. Không cho client tự đặt trạng thái, chủ sở hữu hoặc cờ mô phỏng.
- Giờ chuẩn `HH:MM`, tính theo `Asia/Ho_Chi_Minh`, hỗ trợ qua đêm và hai mốc bằng nhau = 24 giờ. Response phân biệt `is_open`, `accepting_orders`, `can_receive_orders`; chưa thay thế lọc khoảng cách/khả dụng món khi đặt đơn.
- 517 kiểm thử backend đạt, gồm 92 ca mới và 425 ca đã có; Ruff/format đạt. Có kiểm thử vòng đời qua API thật trên SQLite tạm, phân quyền/cô lập quán, validation, giờ địa phương, lỗi commit, rollback membership và mô phỏng tranh chấp tạo quán. PostgreSQL thực tế/khóa hàng chưa kiểm chứng.
- Không sửa model/migration, không thêm menu/search/orders/reviews API hoặc frontend quản lý quán vào cùng phần. API contract, tài liệu dữ liệu và README đã cập nhật; phần tiếp theo là API thực đơn/nguyên liệu.
- Phần hồ sơ/duyệt quán đã được người dùng commit tại `822b98f`. Các bản nháp service/router chưa tích hợp vẫn được giữ trong `.runtime/` và không được mã chính tham chiếu.

## Thực đơn, món chuẩn và nguyên liệu F.10.2

- Tiếp tục mục F.10 theo thiết kế, tách riêng phần menu để người dùng commit. Thêm schema/service/router `menu/`; mở rộng vendor/admin và đăng ký router trong production app, tổng cộng 17 thao tác mới.
- Công khai đọc món đang bán của quán approved và catalog tra cứu. Menu quán trả mảng theo thiết kế; catalog và danh sách vendor/admin trả page. Quán approved đóng cửa/tắt nhận đơn vẫn cho xem thực đơn, chưa đánh giá điều kiện đặt đơn.
- Vendor chỉ quản lý món thuộc quán từ membership, gồm danh sách/chi tiết/tạo/PUT/ngừng bán. Món ngoài quyền và món không tồn tại cùng trả 404; không nhận ID quán/người dùng/cờ mô phỏng từ client. Pending/suspended có thể chuẩn bị menu nhưng chưa được đọc công khai.
- Tạo món mặc định chưa bán/chưa xác nhận nguyên liệu. Giá/ID là số nguyên nghiêm ngặt, cờ đúng Boolean, danh sách tối đa 100 ID không lặp; xác nhận cần ít nhất một nguyên liệu thực tế. Ghi món và thay liên kết trong cùng transaction, tái sử dụng liên kết còn giữ để tránh xung đột PK.
- DELETE vendor ngừng bán bằng cờ, giữ món/liên kết/snapshot giao dịch và các tham chiếu lịch sử, cho phép bật lại qua PUT. Admin CRUD món chuẩn/nguyên liệu; chuẩn hóa tên/danh sách và trả 409 khi trùng tên/source_id hoặc xóa catalog còn dùng.
- Toàn bộ 684 kiểm thử backend đạt, gồm 167 ca mới và 517 ca đã có; Ruff/format đạt. Kiểm thử API thật với SQLite tạm do migration tạo, phân quyền tất cả endpoint quản lý, cô lập quán, validation, visibility, phân trang, catalog UNIQUE/FK, thay nguyên liệu, snapshot sau ngừng bán và rollback cả món/liên kết khi lỗi ghi. OpenAPI bao phủ đủ 17 thao tác mới.
- Không đổi model/migration/frontend/dependencies; API contract, từ điển dữ liệu, hướng dẫn cài đặt và README đã cập nhật. PostgreSQL thực tế/khóa hàng cạnh tranh chưa được kiểm chứng. Frontend 54 unit/UI và bốn E2E là kết quả lượt auth trước, không chạy lại ở phần backend này.
- Phần thực đơn/catalog đã được người dùng commit tại `54c3811`; tìm kiếm được triển khai ở lượt riêng bên dưới. Hai nội dung reset mật khẩu/lưu chấp thuận backend tiếp tục hoãn theo yêu cầu người dùng.

## Tìm kiếm món và quán F.10.3

- Theo C.5, D.4–5 và F.10, thêm `app/search/__init__.py`, `schemas.py`, `service.py`, `router.py`, đăng ký hai GET `/api/v1/search/dishes` và `/api/v1/search/restaurants` trong production app. Chỉ triển khai backend, tách riêng để người dùng commit.
- Vị trí lat/lng bắt buộc và hữu hạn; radius mặc định 5 km/tối đa 50. Chỉ trả quán approved và món đang bán, khoảng cách Haversine phải nằm trong cả radius khách lẫn phạm vi giao của quán. Quán đóng cửa/tắt nhận đơn vẫn hiện trạng thái theo API hồ sơ; bộ lọc AI/khẩu vị chưa áp vào search.
- Cụ thể hóa quy tắc tìm chữ: bỏ dấu/casefold/đ→d, mọi token phải khớp tên món bán/món chuẩn/quán, hoặc tên/địa chỉ khi tìm quán. q rỗng duyệt gần vị trí; ký tự %, _ và nháy là literal. Không tìm trong thông tin nội bộ hoặc tự geocode địa chỉ.
- SQL lọc hộp tọa độ, Python kiểm tra khoảng cách và chữ; xử lý vùng cực/kinh tuyến 180°. Lọc và sắp theo khoảng cách chưa làm tròn rồi ID trước total/phân trang, không cắt ngầm ứng viên. Nguyên liệu nạp theo lô chỉ cho trang trả về, tránh N+1. Cách triển khai phù hợp dữ liệu MVP; chưa có chỉ mục không gian/tìm kiếm cho tập lớn.
- Response tái sử dụng public DTO, thêm distance_km; món kèm restaurant với trạng thái giờ/nhận đơn, không lộ source_id/cờ mô phỏng/membership. Không ghi DB hoặc lưu vị trí khách, không đổi model/migration/frontend/dependencies.
- Toàn bộ 783 kiểm thử backend đạt, gồm 99 ca search mới và 684 ca đã có; Ruff/format đạt. Bao phủ API thật trên SQLite tạm do migration tạo, tiếng Việt NFC/NFD/đ, literal %/_, tọa độ và query sai, radius kép/sát biên, cực/kinh tuyến 180°, phân trang sau lọc/thứ tự ổn định, metadata công khai, không ghi DB và truy vấn tránh N+1. OpenAPI có đúng hai GET công khai cùng schema query; 57 liên kết tài liệu cục bộ hợp lệ. Chưa kiểm chứng PostgreSQL thực tế hoặc tải lớn. Không chạy lại frontend; kết quả 54 unit/UI và bốn E2E vẫn là mốc auth trước.
- Phần tìm kiếm đã được người dùng commit tại `1fdf0ac`; nghiệp vụ đơn hàng triển khai riêng bên dưới.

## Chuyển trạng thái và lịch sử đơn F.10.4

- Tách nội dung `orders/state_machine.py` theo E.2/F.10 thành một phần commit riêng, kèm `orders/service.py` thực hiện quyền sở hữu và transaction. Chưa công bố endpoint đơn hàng.
- Đúng sáu chuyển trạng thái của thiết kế; chỉ khách sở hữu đơn mới hủy pending, vendor đúng quán mới xác nhận/từ chối và xử lý đến hoàn tất. Admin không có quyền thay thế. Đơn ngoài quyền và không tồn tại cùng 404; chuyển sai/lặp trả lỗi 409. Lý do từ chối bắt buộc, trim 1–500 ký tự; các thao tác khác không nhận lý do.
- Đọc lại vai trò/membership/trạng thái từ DB, khóa hàng Order khi DB hỗ trợ; UPDATE có điều kiện trạng thái cũ và ghi lịch sử trong cùng transaction. Lỗi ghi lịch sử/commit rollback cả hai. Không sửa snapshot/tổng tiền/địa chỉ; chưa xử lý tạo đơn, idempotency, API hoặc frontend trong phần này.
- 167 kiểm thử mới gồm toàn bộ tổ hợp trạng thái/vai trò, luồng hoàn tất/hủy/từ chối, quyền sở hữu, thành viên chung quán, dữ liệu cached cũ, lý do, rollback và mô phỏng cạnh tranh cập nhật. Kiểm thử DB dùng SQLite tạm tạo bằng migration; chưa kiểm chứng PostgreSQL/khóa hàng cạnh tranh thực tế.
- Toàn bộ 950 kiểm thử backend đạt (783 ca trước + 167 ca mới); Ruff/format và diff check đạt. Không chạy lại frontend vì không thay đổi giao diện.
- Phần chuyển trạng thái đã được người dùng commit tại `56f7cda`; API đơn hàng được triển khai ở lượt riêng bên dưới.

## Đơn COD, idempotency và API F.10.5

- Thêm schemas/router và mở rộng service orders; mount 11 thao tác customer/vendor theo E.1, thêm chi tiết vendor để xem địa chỉ/lịch sử. Dùng state machine E.2 đã commit; kiểm tra scope từ token/membership, không cho admin vượt quyền.
- Tạo đơn kiểm tra quán approved/giờ mở/nhận đơn/phạm vi giao, món cùng quán/đang bán và expected_price. Snapshot lấy từ DB, tổng tính phía server; ghi Order/OrderItem/lịch sử pending cùng transaction, rollback khi lỗi. Không đổi schema/dependencies, chỉ bỏ import thừa trong model.
- Key UUID v4 UNIQUE; hash payload chuẩn hóa thứ tự dòng/địa chỉ, gồm session và tọa độ. Cùng khách/nội dung dưới 24 giờ trả lại đơn 200; khác nội dung/chủ sở hữu hoặc key quá hạn trả 409. Không xóa hoặc tái sử dụng key. Có khóa hàng khi DB hỗ trợ và xử lý UNIQUE sau rollback.
- Danh sách đơn trả mảng theo thiết kế, offset/limit, mới nhất trước. Chi tiết gồm snapshot/lịch sử, không trả key/hash/session/cờ mô phỏng; đơn ngoài quyền và không tồn tại cùng 404. Gọi lặp chuyển trạng thái trả 409.
- Chưa có UI/review, PostgreSQL thực tế hoặc kiểm thử tải/cạnh tranh thực tế; các ca race dùng mô phỏng trên SQLite. Chưa stage/commit/push; phần tiếp theo là API đánh giá món đã mua.
- Toàn bộ 1036 kiểm thử backend đạt, gồm 86 ca API đơn hàng mới và 950 ca đã có. Ruff/format đạt; bao phủ vòng đời COD, snapshot, scope, tất cả guard, validation/phân trang, key 24 giờ/payload khác/chủ sở hữu khác, tranh chấp UNIQUE mô phỏng, rollback dòng món/lịch sử/commit và OpenAPI 11 thao tác. Không chạy lại frontend vì không đổi giao diện.

## Đánh giá món đã mua F.10.6

- Phần đơn COD đã được người dùng commit tại `de24e11`. Lượt này thêm `reviews/schemas.py`, `service.py`, `router.py` và mount POST `/api/v1/orders/{order_id}/review` theo E.1/D.14, tách riêng để commit.
- Customer phải sở hữu đơn completed và món phải thuộc OrderItem của đúng đơn. Rating nguyên 1–5, nhận xét tùy chọn tối đa 2000 ký tự sau trim. Một cặp đơn/món chỉ đánh giá một lần; UNIQUE/FK ghép ở migration 001 vẫn bảo vệ tầng DB. Không trộn review với feedback gợi ý.
- Response dùng snapshot_name/snapshot_price của lần mua, giữ đúng dù thực đơn đã đổi; không trả user_id/is_simulated. Lỗi ghi rollback, tranh chấp trùng được chuyển thành 409. Chưa có frontend ReviewForm hoặc API đọc/sửa/xóa đánh giá.
- 30 ca kiểm thử API mới đạt: quyền vai trò/chủ đơn, trạng thái, món đã mua, trùng, hai đơn cùng món, validation, snapshot, lỗi DB/rollback, tranh chấp UNIQUE và OpenAPI. Chưa kiểm chứng PostgreSQL thực tế; chưa stage/commit/push.
- Toàn bộ 1066 kiểm thử backend đạt (1036 trước + 30 mới); Ruff/format và diff check đạt. Không chạy lại frontend vì không sửa giao diện.

## Hồ sơ khẩu vị F.10.7

- Phần đánh giá đã được người dùng commit tại `1ef5c6b`. Lượt này thêm `preferences/schemas.py`, `service.py`, `router.py`, mount GET/PUT `/api/v1/preferences/` theo E.1/C.5, tách riêng để commit.
- Customer chỉ đọc/sửa hồ sơ của mình. Bỏ qua năm câu hỏi không tạo bản ghi; GET chưa có trả 404. PUT yêu cầu đủ năm câu, thay toàn bộ hồ sơ; danh sách trim/loại trùng, nguyên liệu chuyển chữ thường và hai mức dùng số nguyên nghiêm ngặt. Không nhận user_id/cờ mô phỏng từ client.
- Lưu cùng transaction, rollback khi lỗi; khóa hàng khi DB hỗ trợ và xử lý tranh chấp lần tạo đầu. PK user_id bảo vệ một hồ sơ/tài khoản. Chưa có frontend PreferencePage, lọc gợi ý hoặc lịch sử đồng ý điều khoản; không đổi schema/migration.
- 36 ca kiểm thử API mới đạt: quyền vai trò, cô lập tài khoản, tạo/ghi đè, validation đủ năm câu, chuẩn hóa, lỗi DB/rollback, tranh chấp PK và OpenAPI. Chưa stage/commit/push; chưa kiểm chứng PostgreSQL thực tế.
- Toàn bộ 1102 kiểm thử backend đạt (1066 trước + 36 mới); Ruff/format và diff check đạt. Frontend không thay đổi trong phần này.

## Ghi nhận sự kiện tương tác F.10.8

- Sau commit hồ sơ khẩu vị `b8aa5ff`, bổ sung `tracking/schemas.py`, `service.py`, `router.py` và mount POST `/api/v1/tracking/events` theo E.1/C.5; phần này để nhóm commit riêng.
- Customer gửi batch 1–100 sự kiện với `event_id` UUID v4. Server gắn người dùng từ token, kiểm tra request thuộc đúng người/phiên và món thuộc danh sách gợi ý. `impression` đầu tiên mới ghi `displayed_at`; click/feedback yêu cầu hiển thị trước. Sự kiện mới chỉ nhận trong khoảng 24 giờ trước đến 5 phút sau; gửi lại cùng ID/nội dung được tính trùng, ID khác nội dung trả 409.
- Ghi cả batch trong một transaction, rollback sự kiện và `displayed_at` khi lỗi. Có 31 ca kiểm thử API ban đầu bao phủ quyền, ngữ cảnh sáu mã, thứ tự, idempotency, cửa sổ thời gian, rollback và OpenAPI. Không đổi schema/migration hoặc giao diện; API gợi ý backend hiện đã có, giao diện gợi ý/tracking chưa tích hợp.
- Toàn bộ 1133 kiểm thử backend đạt trên SQLite tạm; Ruff/format và diff check đạt. Chưa kiểm chứng PostgreSQL thực tế; chưa stage/commit/push.

## Thống kê quán của vendor F.10.9

- Thêm `app/vendor/stats.py`, schema `VendorStats` và `GET /api/v1/vendor/stats` thuộc module `vendor/` (thiết kế C.5: "thống kê quán mình"). Quán lấy từ membership; customer/admin 403, vendor chưa có quán 404.
- `from_date`/`to_date` theo ngày giờ Việt Nam, mặc định 30 ngày, tối đa 92 ngày; sai khoảng trả 400 `INVALID_DATE_RANGE`. Doanh thu chỉ tính đơn completed; tỷ lệ hoàn tất chỉ tính trên đơn đã kết thúc; top 5 món theo số lượng snapshot của đơn completed; điểm đánh giá trung bình; chuỗi ngày đủ mọi ngày.
- Số liệu gồm dữ liệu mô phỏng và trả riêng `simulated_orders`; là số liệu vận hành OLTP, không thay thế KPI ETL/BI. Không đổi schema/revision.
- `tests/test_vendor_stats.py`: 17 ca (phân quyền, cô lập quán, thành viên chung quán, biên ngày giờ Việt Nam, đơn hủy không vào top món/doanh thu, khoảng rỗng, khoảng tối đa, sai định dạng) đạt trên SQLite tạm; chưa chạy trên PostgreSQL thật. Frontend StatsPage/dashboard số liệu vendor có thể nối API này ở bước sau.

## Đọc lại đánh giá F.10.6 bổ sung

- Thêm `GET /api/v1/orders/{order_id}/reviews` cho người mua đọc lại review của đơn mình (đơn người khác/không tồn tại cùng 404) và `GET /api/v1/menu-items/{item_id}/reviews` công khai, phân trang, mới nhất trước, có `total`/`average_rating` toàn món, ẩn danh người viết.
- Danh sách công khai dùng cùng quy tắc hiển thị với chi tiết món: món ngừng bán hoặc quán chưa approved trả 404. Không đổi schema/revision; chưa có API sửa/xóa review.
- `tests/test_reviews_read_api.py`: 17 ca (phân quyền, cô lập người mua, đơn không có review, snapshot, ẩn danh, thứ tự, phân trang, món ẩn, tham số sai) đạt trên SQLite tạm cùng 208 ca review/menu hiện có; chưa chạy PostgreSQL thật. ReviewForm F.12.7 chưa nối API đọc; frontend cần gọi để hiển thị review cũ sau reload.

## Kiểu dữ liệu và API công khai frontend F.11.1

- Tiếp tục bước 11 của mục F sau khi API tracking đã được commit. Thêm kiểu quán, món chuẩn, món bán, nguyên liệu, kết quả tìm kiếm và phân trang đúng schema backend hiện tại.
- Thêm tám hàm GET ở `api/restaurants.ts`, `menu.ts`, `search.ts`, dùng API client chung. Query mã hóa an toàn, giữ tọa độ/offset 0; hỗ trợ AbortSignal và giữ lỗi API. Endpoint công khai không gửi token và không yêu cầu phiên.
- Thực đơn trả mảng, tìm kiếm/danh mục trả Page; không thêm endpoint chưa có. Các client nghiệp vụ riêng như đơn hàng, vendor/admin sẽ tiếp tục ở từng phần của bước 11; màn hình khách hàng thuộc bước 12.
- Toàn bộ 69 kiểm thử frontend đạt (54 trước + 15 mới); TypeScript, ESLint, Prettier, production build và diff check đạt. Không thay backend; chưa stage/commit/push.

## API nghiệp vụ khách hàng frontend F.11.2

- Sau khi phần API công khai được commit, tiếp tục bước 11 với types/schema và bảy hàm API khẩu vị, tạo/đọc/hủy đơn COD và đánh giá món đã mua. Giữ đúng phương thức/đường dẫn và response backend, gồm danh sách đơn dạng mảng, snapshot và reason nullable trong lịch sử.
- Request dùng token/refresh của ApiClient chung. Payload đặt đơn do caller cung cấp, giữ nguyên key/session/giá kỳ vọng khi gửi lại; không tự tính tổng hoặc tạo key mới. Các hàm đọc hỗ trợ AbortSignal. Lỗi backend được giữ nguyên để màn hình xử lý.
- 21 ca mới kiểm tra đủ bảy request, thiếu phiên, retry sau refresh, cùng payload/key khi gửi lại, lỗi nghiệp vụ và hủy request. Toàn bộ 90 kiểm thử frontend đạt (69 trước + 21 mới); TypeScript, lint, format, production build và diff check đạt.
- Chưa có giao diện PreferencePage/checkout/đơn/ReviewForm; tiếp tục types/API vendor-admin ở phần riêng của bước 11. Không đổi backend/dependencies; chưa stage/commit/push.

## API chủ quán frontend F.11.3

- Sau commit API khách hàng, tiếp tục bước 11 với `api/vendor.ts`: 15 hàm đọc/tạo/sửa hồ sơ, quản lý thực đơn và xử lý đơn theo backend đã có. Bổ sung types quản lý quán/món, tách POST có mặc định với PUT yêu cầu đủ trường; dùng lại OrderDetail.
- API dùng phiên/token/refresh chung; backend lấy quán từ membership. Danh sách món trả Page, danh sách đơn trả mảng. Hàm đọc nhận AbortSignal; lỗi backend được giữ nguyên. DELETE món ngừng bán, giữ dữ liệu lịch sử và trả void với 204; từ chối đơn gửi reason.
- Toàn bộ 124 kiểm thử frontend đạt (90 trước + 34 mới); TypeScript, lint, format, production build và diff check đạt. Kiểm thử mới bao phủ 15 request, thiếu phiên, lỗi scope/vai trò/trạng thái, 204 và hủy tải với fetch thay thế.
- Chưa có giao diện vendor hoặc API client admin; sẽ tiếp tục từng phần để commit riêng. Không đổi backend/dependencies; chưa stage/commit/push.

## API quản trị frontend F.11.4

- Tiếp tục bước 11 sau commit vendor, thêm `api/admin.ts` với 11 hàm quản trị quán và catalog theo backend đang có. Thêm AdminRestaurantQuery, types detail/input của món chuẩn/nguyên liệu, tái sử dụng types quán và phân trang.
- Query hỗ trợ lọc trạng thái và bỏ trường chưa chọn; GET có AbortSignal. POST dùng mặc định khi bỏ trường tùy chọn, PUT món chuẩn yêu cầu đủ đặc trưng và source_id nullable. Hai DELETE trả void với 204; lỗi catalog đang sử dụng 409 được giữ lại. PATCH duyệt/tạm ngừng dùng response máy chủ, không tự bật nhận đơn.
- 28 ca mới kiểm tra request/token/thiếu phiên, bộ lọc/phân trang, 204, lỗi quyền/không tồn tại/catalog đang dùng, hủy tải và refresh giữ payload PUT. Toàn bộ 152 kiểm thử frontend đạt (124 trước + 28 mới); TypeScript, lint, format, production build và diff check đạt.
- Chưa có giao diện admin; các trang nghiệp vụ tiếp tục theo bước 12. API gợi ý/tracking frontend phụ thuộc phần tương ứng ở bước 15–16. Không đổi backend/dependencies; chưa stage/commit/push.

## Màn hình khẩu vị khách hàng F.12.1

- Bắt đầu bước 12 với PreferencePage tại `/onboarding/taste`, liên kết từ tài khoản customer và guard vai trò. Không đổi đích sau đăng nhập thông thường; bổ sung route vào danh sách quay lại an toàn sau login. Chưa tự kiểm tra onboarding lần đầu.
- Đọc hồ sơ thật từ API; chỉ NOT_FOUND 404 được coi chưa khai báo. Lỗi tải có retry, không mở form ghi đè. Form năm câu giữ nhãn vùng có sẵn, validation giới hạn API, đồng ý lưu ở client, focus lỗi, trạng thái gửi/khóa gửi lặp và lỗi theo trường. Chỉ hiện lưu thành công sau response PUT; bỏ qua không ghi/xóa dữ liệu.
- Bố cục hai cột desktop, một cột mobile, màu/font đồng bộ auth, vùng chạm 48px và giảm chuyển động. Không lưu câu trả lời ở storage, không đổi schema/backend hoặc triển khai lịch sử đồng ý.
- 165 kiểm thử frontend đạt (152 trước + 13 mới); hai kịch bản Playwright mới đạt với Edge/API kiểm soát trong test. Đã kiểm tra ảnh và không tràn ngang ở 360/390/768/1280px, focus và gửi bằng bàn phím, lưu lỗi/giữ dữ liệu/thử lại/tải lại. Chưa kiểm tra khẩu vị trên trình duyệt với backend/PostgreSQL thật. TypeScript/lint/format/build/diff check đạt; chưa stage/commit/push.

## Chọn vị trí và tìm kiếm F.12.2

- Tiếp tục bước 12 sau commit khẩu vị, thêm route /search công khai và liên kết từ Navbar. SearchPage gọi hai API search thật, hiển thị món/quán, từ khóa, bán kính, khoảng cách/giá/khả dụng/nguyên liệu và phân trang 12 mục.
- Thêm LocationContext/useLocation và LocationPicker. Chỉ định vị khi bấm nút, fallback nhập tọa độ khi không có quyền/hỗ trợ hoặc quá thời gian; nhãn địa điểm không tự geocode. Dữ liệu vị trí chỉ ở bộ nhớ AppShell, không ghi storage/tracking. Xóa vị trí ẩn kết quả, định vị trả muộn không ghi đè nhập tay.
- Hủy và bỏ phản hồi tìm kiếm cũ; đổi vị trí/bộ lọc/chế độ về trang đầu. Có chưa chọn vị trí, tải, rỗng, lỗi/retry; không tự nới bán kính hoặc cá nhân hóa. Chưa có MapView/geocoding, nhập địa chỉ để suy ra tọa độ hoặc trang chi tiết/thực đơn/đặt món.
- 188 kiểm thử frontend đạt (165 trước + 23 mới). Bốn kịch bản Playwright khẩu vị/tìm kiếm đạt, gồm hai mới với API kiểm soát. Đã xem ảnh desktop/mobile; không tràn ngang ở 360/390/768/1280px. Chưa chạy UI search với backend/PostgreSQL thật; TypeScript/lint/format/build/diff check đạt. Chưa stage/commit/push.

## Chi tiết quán, thực đơn và món F.12.3

- Sau commit tìm kiếm, thêm RestaurantPage và DishDetailPage tại `/restaurants/:id`, `/menu-items/:id`, nối link tên món/quán trong SearchPage. Dùng ba API GET công khai đã có, không cần đăng nhập/vị trí để đọc.
- Component DishCard/RestaurantInfo/IngredientInfo và PublicResourceState dùng chung. Hiển thị giờ Việt Nam/cả ngày/qua đêm, trạng thái nhận đơn máy chủ, giá, đặc trưng món chuẩn và nguyên liệu thực tế riêng biệt. Không tự suy độ an toàn hoặc khả năng giao đến khách.
- Thực đơn 12 món/trang với limit13 để dò còn trang sau, offset tăng12; không tạo tổng giả. Hồ sơ và thực đơn có lỗi/retry riêng; trạng thái 404/rỗng rõ ràng. ID sai không gọi API, đổi trang hủy và bỏ phản hồi cũ qua usePublicData.
- 206 kiểm thử frontend đạt (188 trước + 18 mới). Hai kịch bản Playwright catalog mới và hai search đạt với Edge/API kiểm soát; đã xem ảnh desktop/mobile, không tràn ngang ở 360/390/768/1280px. TypeScript/lint/format/build/diff check đạt. Chưa kiểm tra luồng mới với backend/PostgreSQL thật trong trình duyệt; giỏ hàng/checkout thuộc phần sau, chưa stage/commit/push.

## Giỏ hàng một quán F.12.4

- Sau commit quán/món, thêm CartProvider/useCart bao quanh router, CartPage công khai tại /cart, link Navbar và AddToCart trong trang món. CartProduct/CartLine lưu giá quan sát khi thêm, không giả snapshot giao dịch từ backend.
- Giỏ một quán, cùng món gộp số lượng, 1–99 phần/món, tối đa 100 món khác nhau; sửa/xóa/tạm tính và trạng thái rỗng. Giá mới khác dòng cũ yêu cầu xóa/thêm lại, không tự sửa giỏ. Chặn thêm khi món/quán chưa nhận đơn hoặc role vendor/admin.
- Khác quán có dialog xác nhận thay toàn bộ hoặc hủy; Escape/focus hoạt động. Giỏ giữ trong bộ nhớ qua route auth, guest login giữ giỏ; logout/đổi tài khoản xóa, trạng thái khôi phục phiên tạm thời không xóa. Reload/đóng trang mất giỏ và có thông báo rõ; chưa có CartDrawer/checkout hoặc POST đơn hàng.
- 229 kiểm thử frontend đạt (206 trước + 23 mới); hai Playwright cart mới và hai catalog đạt với Edge/API đọc kiểm soát. Đã xem ảnh mobile/desktop, không tràn ngang ở 360/390/768/1280px; TypeScript/lint/format/build/diff check đạt. Không đổi backend/dependencies, chưa stage/commit/push.

## Checkout COD F.12.5

- Sau commit giỏ hàng, thêm route customer /checkout, CheckoutForm và useIdempotency; CartPage có link đặt hàng và login hỗ trợ quay lại checkout. Gửi POST API thật với địa chỉ/tọa độ/expected_price; khóa gửi lặp, chỉ ghi nhận/xóa giỏ tương ứng khi máy chủ trả thành công.
- Payload/key/session của yêu cầu chờ được giữ nguyên qua retry, điều hướng và reload bằng cache bộ nhớ/sessionStorage theo customer; localStorage chỉ giữ key. Có cảnh báo khi storage bị chặn. Địa chỉ/tọa độ chờ chỉ lưu trong phiên tab, không thêm schema/backend.
- Lỗi chưa rõ kết quả giữ payload, không tự đổi key; lỗi nghiệp vụ chắc chắn không tạo đơn mở form giữ dữ liệu. Giá đổi yêu cầu xem giá mới, đồng ý cập nhật rồi chủ động gửi lại. Key conflict/expired yêu cầu xem đơn gần đây, không tự tạo lại; người dùng có thể xác nhận bỏ yêu cầu sau khi kiểm tra, có cảnh báo khả năng tạo thêm đơn.
- Receipt dùng mã/trạng thái/snapshot/tổng server, không giả thành công. Danh sách 20 đơn gần đây phục vụ đối chiếu, chưa có trang lịch sử/theo dõi đầy đủ. Chưa có geocoding/đối chiếu địa chỉ với tọa độ.
- 247 kiểm thử frontend đạt (229 trước + 18 mới), hai Playwright checkout mới và hai cart đạt với Edge/API kiểm soát. Đã xem ảnh desktop/mobile và không tràn ngang 360/390/768/1280px; TypeScript/lint/format/build/diff check đạt. Chưa chạy UI checkout với backend/PostgreSQL thật; chưa stage/commit/push.

## Lịch sử và chi tiết đơn customer F.12.6

- Sau commit checkout, thêm OrderListPage/OrderDetailPage, route customer /orders và /orders/:id, link từ tài khoản/Navbar/receipt và recovery checkout. Chặn vai trò, hỗ trợ quay lại route đơn an toàn sau login; đổi tài khoản/ID tải dữ liệu mới và bỏ phản hồi cũ.
- Danh sách 10 đơn/trang, limit11/offset tăng10, không tạo tổng giả. Chi tiết dùng snapshot/history backend, giờ Việt Nam, lý do từ chối và địa chỉ giao; không suy tên người thao tác từ DTO thiếu trường.
- useCustomerOrder polling15 giây cho trạng thái chưa kết thúc khi tab hiện, đọc khi trở lại tab; dừng trạng thái cuối/unmount, có cập nhật thủ công. Lỗi refresh giữ dữ liệu cũ có cảnh báo/khóa hủy; 401/403/404 ẩn dữ liệu cũ.
- Hủy pending có dialog/Escape/focus, khóa PATCH lặp, chỉ dùng response server. Lỗi/409 hủy GET lại, không tự PATCH; GET đang chờ không ghi đè kết quả hủy. Chưa có ReviewForm, không thêm nút đánh giá chưa hoạt động.
- 271 kiểm thử frontend đạt (247 trước + 24 mới), hai Playwright orders mới và hai checkout đạt với Edge/API kiểm soát. Đã xem ảnh và không tràn ngang ở 360/390/768/1280px; TypeScript/lint/format/build/diff check đạt. Chưa kiểm tra UI đơn với backend/PostgreSQL thật; không đổi backend/dependencies, chưa stage/commit/push.

## Đánh giá món đã mua F.12.7

- Sau commit lịch sử/chi tiết đơn, thêm ReviewForm tại components/order và gắn riêng mỗi OrderItem khi đơn completed. Dùng API POST review hiện có, điểm1–5/nhận xét2000 ký tự, không đổi backend/schema.
- Chọn sao bằng radio native, nhãn/focus/bàn phím, counter, validation theo trường, ref chống gửi lặp và disabled khi đang gửi/lỗi tải trạng thái. Lỗi mạng/422 giữ câu trả lời; 403/404/ORDER_NOT_COMPLETED khóa gửi tiếp, yêu cầu tải lại để kiểm tra quyền/trạng thái.
- Chỉ thông báo lưu khi response review hợp lệ đúng order/món. 409 REVIEW_ALREADY_EXISTS chuyển trạng thái trung lập, không giả sao/nhận xét cũ. Chưa có GET/sửa/xóa review; reload có thể hiện form lại cho tới khi POST báo trùng. Không lưu câu trả lời vào storage/tracking.
- 297 kiểm thử frontend đạt (271 trước + 26 mới), hai Playwright reviews mới và hai orders đạt với Edge/API kiểm soát. Đã xem ảnh mobile/desktop, không tràn ngang 360/390/768/1280px, xác nhận radio keyboard và nhiều form độc lập. TypeScript/lint/format/build/diff check đạt; chưa kiểm tra UI review với backend/PostgreSQL thật; chưa stage/commit/push.

## Hồ sơ quán vendor F.12.8

- Sau commit đánh giá món, thêm vendor/ProfilePage tại /vendor/profile, link từ tài khoản vendor và returnTo login. Quán suy từ membership API, không cho chọn ID; giữ /vendor làm tài khoản hiện có.
- GET/POST/PUT theo schema đã có, validation tọa độ/giờ/bán kính/tên/địa chỉ, xử lý giờ cả ngày/qua đêm, lỗi theo trường và ref ngăn gửi lặp. Chỉ 404 NOT_FOUND mở tạo mới. Pending/suspended không bật nhận đơn; approved bật chủ động. Kiểm tra trạng thái giữ chỉnh sửa khác, 409 chưa duyệt khóa cờ nhận đơn đến khi kiểm tra lại.
- Tạo mất phản hồi/response sai hoặc đã linked yêu cầu GET kiểm tra trước khi POST tiếp, không giả lưu thành công. PUT lỗi giữ draft; đổi tài khoản không dùng hồ sơ cũ. Không đổi schema/backend hoặc thêm geocoding; thực đơn/đơn vendor và admin làm riêng.
- 321 kiểm thử frontend đạt (297 trước + 24 mới), hai Playwright vendorProfile đạt với Edge/API kiểm soát, ảnh không tràn ngang 360/390/768/1280px. TypeScript/lint/format/build/diff check đạt. Chưa chạy UI profile với backend/PostgreSQL thật. Bộ E2E auth cũ gọi kèm không đạt do ECONNREFUSED backend 127.0.0.1:8000; đã dừng và không ghi nhận auth được kiểm chứng mới. Chưa stage/commit/push.

## Thực đơn và nguyên liệu vendor F.12.9

- Sau commit hồ sơ quán, thêm MenuManagePage tại /vendor/menu và MenuItemPage tại /vendor/menu/new, /vendor/menu/:id/edit, liên kết từ tài khoản vendor và hỗ trợ returnTo login. Route có RoleGuard; quán được backend suy ra từ membership, không gửi restaurant_id từ form.
- Danh sách 12 món/trang dùng total/offset/limit API, gồm cả món ngừng bán. Tạo/sửa gửi đủ sáu trường, giá nguyên VNĐ, một món chuẩn, tối đa 100 ID nguyên liệu khác nhau; xác nhận nguyên liệu cần danh sách không rỗng. CatalogPicker tải danh mục 10 mục/trang, giữ lựa chọn khi chuyển trang, không sao chép JSON nguyên liệu món chuẩn vào thành phần thực tế.
- Loading/lỗi/retry, validation theo trường, focus, khóa gửi lặp, giữ chỉnh sửa khi lỗi. Chỉ hiện lưu sau response máy chủ hợp lệ đúng quán/món. POST mất phản hồi/5xx/response sai khóa gửi tiếp và dẫn về danh sách đối chiếu; API chưa có idempotency tạo món, không tự POST lại. PUT lỗi giữ draft; đổi tài khoản bỏ dữ liệu/phản hồi cũ.
- Ngừng bán dùng dialog xác nhận, Escape/hủy và phục hồi focus. DELETE 204 giữ record/lịch sử; sau thao tác đọc lại danh sách, kể cả khi mất phản hồi, không tự DELETE lại. Có thể bật lại bằng form sửa. Pending/suspended vẫn chuẩn bị thực đơn, việc công khai và nhận đơn do backend kiểm tra.
- 349 kiểm thử frontend đạt (321 trước + 28 mới); hai Playwright vendorMenu mới và hai vendorProfile đạt với Edge/API kiểm soát. Đã xem ảnh mobile/desktop, không tràn ngang ở 360/390/768/1280px. TypeScript/lint/format/build/diff check đạt; chưa kiểm tra UI thực đơn với backend/PostgreSQL thật. Không đổi backend/schema/dependencies, chưa có IngredientPage riêng, đơn vendor hoặc giao diện admin. Chưa stage/commit/push.

## Danh sách và chi tiết đơn vendor F.12.10

- Tiếp tục bước 12, thêm OrderManagePage và OrderDetailPage tại /vendor/orders, /vendor/orders/:id. Có liên kết từ tài khoản vendor, RoleGuard và returnTo đăng nhập. Backend xác định phạm vi quán qua membership.
- Danh sách 10 đơn/trang, gọi limit11 để dò trang kế tiếp, không tạo tổng giả. Chi tiết hiển thị tên/giá snapshot, tổng máy chủ, địa chỉ/tọa độ giao và lịch sử trạng thái. Có tải/rỗng/lỗi/retry và làm mới thủ công; ID sai không gọi API, phản hồi sai ID không hiển thị, đổi tài khoản tải lại dữ liệu.
- Phần này chỉ đọc đơn; thao tác xác nhận/từ chối/chuẩn bị/giao/hoàn tất sẽ triển khai riêng. Tái sử dụng CSS và component đơn hàng hiện có. Chưa kiểm tra trình duyệt hoặc backend/PostgreSQL thật trong lượt này.

## Chuyển trạng thái đơn vendor F.12.11

- Thêm VendorOrderActions trong chi tiết đơn: pending nhận/từ chối, confirmed chuẩn bị, preparing giao, delivering hoàn tất; đơn kết thúc không có thao tác. Mỗi lần có bước xác nhận, từ chối yêu cầu lý do trim 1–500 ký tự. Hoàn tất nhắc xác nhận giao hàng và thanh toán COD.
- Khóa gửi lặp và làm mới trong khi PATCH. Chỉ ghi nhận thao tác sau response đúng đơn/quán/trạng thái đích; sau cả thành công hoặc lỗi đều GET lại để đối chiếu. Không tự gửi lại PATCH, không cập nhật trạng thái lạc quan. GET lỗi ẩn các thao tác đến khi tải lại thành công; đổi tài khoản/trang bỏ phản hồi muộn.
- Sửa liên kết quay lại ở lỗi đơn vendor về đúng /vendor/orders. Tái sử dụng API và quy tắc backend hiện có; chưa kiểm chứng UI trên trình duyệt/backend thật trong lượt này.

## Kiểm chứng trình duyệt đơn vendor F.12.12

- Sau commit thao tác xử lý đơn, bổ sung ba kịch bản Playwright trong e2e/vendorOrders.spec.ts: mở danh sách/chi tiết và chuyển đủ bốn bước; từ chối cần lý do và hiển thị lịch sử; PATCH mất phản hồi rồi GET lỗi khóa thao tác cho đến khi tải lại thành công.
- Kiểm tra Bearer token, hủy xác nhận không gửi, PATCH đúng thứ tự/đúng lý do trim, snapshot giữ nguyên, không tự PATCH lại, link lỗi quay về danh sách vendor, focus lý do và trạng thái cuối không có thao tác ghi.
- Ba kịch bản đạt trên Edge với API kiểm soát. Đã xem ảnh desktop và mobile, kiểm tra không tràn ngang ở 360/390/768/1280px. TypeScript/lint/format/diff check đạt. Không thay mã ứng dụng; mốc 360 unit/UI ở F.12.11 được giữ, không chạy lại unit/build trong lượt chỉ thêm E2E này. Chưa kiểm chứng backend/PostgreSQL thật.

## Danh sách quán admin F.12.13

- Thêm RestaurantManagePage tại /admin/restaurants, liên kết từ tài khoản admin, RoleGuard và returnTo login. GET admin phân trang 12 mục theo total/offset/limit; lọc tất cả/pending/approved/suspended và đổi bộ lọc về trang đầu. Có tải/rỗng/lỗi/retry, giữ đường quay lại khi trang cuối rỗng; đổi tài khoản bỏ dữ liệu cũ.
- Hiển thị tên/địa chỉ, trạng thái duyệt và khả năng nhận đơn từ máy chủ. Mỗi thẻ có details/summary mở hồ sơ: giờ Việt Nam (cả ngày/qua đêm), bán kính, tọa độ, cờ nhận đơn và dữ liệu mô phỏng. Không suy khả năng nhận đơn chỉ từ trạng thái approved. Duyệt/tạm ngừng và catalog admin sẽ triển khai riêng.
- 366 kiểm thử frontend đạt (360 trước + 6 mới), một Playwright adminRestaurants đạt trên Edge/API kiểm soát, không tràn ngang 360/390/768/1280px. TypeScript/lint/build đạt; chưa kiểm chứng backend/PostgreSQL thật. Không đổi API/schema/dependencies; chưa stage/commit/push.

## Duyệt và tạm ngừng quán admin F.12.14

- Bổ sung nút duyệt cho pending/suspended, tạm ngừng cho pending/approved trong danh sách admin. Có xác nhận tác động trước PATCH, quay lại không gửi. Duyệt không tự bật nhận đơn; tạm ngừng tắt nhận đơn và giữ các đơn cũ theo backend.
- Khóa gửi lặp/bộ lọc/phân trang/làm mới trong khi ghi. Chỉ báo thành công khi response đúng ID và trạng thái đích. Sau thành công hoặc lỗi đều đọc lại danh sách theo bộ lọc hiện tại, không tự lặp PATCH; GET lỗi không hiển thị các nút ghi. Bỏ phản hồi muộn khi đổi tài khoản/rời trang.
- 368 unit/UI đạt, hai Playwright adminRestaurants đạt với Edge/API kiểm soát (một ca mới), TypeScript/lint/build đạt. Chưa kiểm chứng backend/PostgreSQL thật. Chưa stage/commit/push.
- Theo yêu cầu người dùng, cần báo rõ khi hoàn tất toàn bộ giao diện. Hiện chưa hoàn tất: CRUD món chuẩn/nguyên liệu và các màn hình khác trong Markdown cần tiếp tục đối chiếu; dashboard/thống kê/gợi ý/đánh giá còn phụ thuộc các bước API/dữ liệu sau.

## Danh mục nguyên liệu admin F.12.15

- Thêm /admin/ingredients, IngredientCatalogPage, liên kết tài khoản admin và returnTo login. Danh sách 12 mục/trang dùng total của API, thêm/sửa tên trim/chữ thường 1–100 ký tự, chỉ gửi name; không cho client đặt cờ mô phỏng.
- Xóa có xác nhận, backend giữ nguyên liệu còn được tham chiếu và trả 409. Sau DELETE đọc lại danh sách cả khi lỗi; không tự gửi lại. POST mất phản hồi/5xx/response không hợp lệ khóa gửi, giữ tên và cho tải lại danh mục đối chiếu trước khi chủ động mở form mới. PUT lỗi giữ dữ liệu chỉnh sửa. Đổi tài khoản/rời trang bỏ phản hồi cũ; khóa mutation lặp.
- 368 kiểm thử hồi quy đạt; hai Playwright adminIngredients mới đạt với Edge/API kiểm soát, gồm CRUD/409/chuẩn hóa/validation và POST mất phản hồi. Không tràn ngang 360/390/768/1280px; đã xem ảnh mobile. TypeScript/lint/build đạt; chưa kiểm chứng backend/PostgreSQL thật. Chưa stage/commit/push.
- Giao diện chưa hoàn tất toàn bộ; tiếp theo quản lý món chuẩn rồi đối chiếu các màn hình còn lại theo thiết kế.

## Danh mục món chuẩn admin F.12.16

- Thêm DishCatalogPage tại /admin/dishes, liên kết từ tài khoản admin và returnTo login. Danh sách 12 mục/trang, thêm/sửa tên, vùng miền, cách chế biến, mức cay 0–3, nguyên liệu tham khảo, nhãn và source_id tùy chọn. PUT gửi đầy đủ bảy trường, source_id trống gửi null, không gửi is_simulated.
- Validation theo giới hạn backend: tên180, vùng/cách chế biến40, nguồn120, danh sách tối đa100 dòng và mỗi mục100 ký tự. Nguyên liệu tham khảo chuyển chữ thường; thành phần thực tế của quán vẫn riêng biệt. Xóa có xác nhận, lỗi 409 giữ mục đang được tham chiếu. POST chưa rõ kết quả khóa gửi/cho đối chiếu; lỗi sửa giữ dữ liệu.
- 375 kiểm thử frontend đạt (368 trước + 7 validation mới), một Playwright adminDishes đạt với Edge/API kiểm soát: tạo/sửa đủ payload và xóa còn được dùng. Không tràn ngang 360/1280px, TypeScript/lint/build đạt. Chưa kiểm chứng backend/PostgreSQL thật; chưa stage/commit/push.
- Chưa đánh dấu toàn bộ giao diện hoàn tất. Cần rà soát các màn hình/component còn thiếu trong Markdown, đặc biệt dashboard/thống kê, bản đồ, gợi ý và đánh giá phụ thuộc API/dữ liệu các bước sau.

## Rà soát giao diện và xử lý lỗi render F.12.17

- Thêm common/ErrorBoundary và RouteErrorBoundary. Boundary nội dung nằm trong AppShell, bên dưới các provider, giữ navigation và trạng thái bên ngoài khi trang lỗi render. Boundary ngoài App bảo vệ lỗi ở auth/provider/layout. Có mở lại nội dung theo thao tác người dùng và về trang chủ; không hiển thị exception/stack trong UI, không tự gửi lại API ghi. Lỗi event handler/async vẫn do từng luồng xử lý.
- Nhắc kiểm tra kết quả nếu vừa gửi đơn/lưu và cảnh báo mất chỉnh sửa form chưa lưu. Boundary ngoài có thể làm mất trạng thái bộ nhớ trong cây bị tháo; không cam kết giữ giỏ nếu provider cũng lỗi. Route mới reset boundary theo location.key.

### Đối chiếu giao diện còn lại sau F.12.17

| Nhóm trong Markdown | Hiện trạng và phần cần tiếp tục |
| :--- | :--- |
| Auth, khẩu vị, tìm kiếm, quán/món, giỏ/checkout, đơn/review customer | Có luồng chính; HomePage hiện là landing, chưa phải trang Top 5 gợi ý |
| Hồ sơ/thực đơn/nguyên liệu/đơn vendor | Có luồng chính; nguyên liệu thực tế tích hợp form món, chưa có IngredientPage độc lập |
| Admin duyệt quán, món chuẩn và nguyên liệu | Có CRUD/duyệt; RestaurantManagePage đảm nhiệm chức năng RestaurantApprovalPage |
| Dashboard vendor/admin và StatsPage | Chưa có; trang /vendor và /admin hiện là tài khoản/liên kết tác vụ, không phải dashboard số liệu; cần API thống kê |
| UserManagePage | Chưa có UI/API quản lý người dùng admin |
| DataQualityPage | Chưa có UI/API chất lượng dữ liệu; phụ thuộc bước dữ liệu/ETL |
| MapView, AddressFallback | Có LocationPicker và nhập tọa độ thủ công; chưa có bản đồ/geocoding/chỉ đường |
| CartDrawer, CartItem | Có CartPage và QuantityControl; chưa có ngăn kéo giỏ, chưa tách CartItem |
| Component menu/order/common | Một số danh sách/thẻ/error/confirm được triển khai inline hoặc dưới tên khác; cần cân nhắc tách dùng chung, không đánh dấu có đủ file nguyên bản |
| Recommendation*, useTracking, EvaluationPage, BlindEvalForm | Chưa có; thuộc F.15–F.17, cần API gợi ý/đánh giá và dữ liệu |
| NotFoundPage | Nội dung 404 hiện inline trong router, chưa có file riêng |

**Chưa hoàn tất toàn bộ giao diện.** Phần có thể tiếp tục độc lập là CartDrawer và hoàn thiện/tách component chung; các dashboard, quản lý user/chất lượng dữ liệu, gợi ý/đánh giá cần nối các bước backend tương ứng. Không dựng số liệu giả để coi màn hình hoàn tất. Tiếp tục báo người dùng khi toàn bộ phạm vi giao diện được hoàn thành và kiểm chứng.

## Giỏ hàng dạng ngăn kéo F.12.18

- Thêm components/cart/CartDrawer.tsx và drawer.css, mở qua nút Xem giỏ nhanh ở Navbar cho khách/customer, giữ link trang giỏ hiện có. Dùng cùng CartContext, QuantityControl, giá quan sát và quy tắc một quán; sửa số lượng/xóa cập nhật đồng bộ, có giỏ rỗng và link sang /cart để đặt hàng.
- Dialog native giữ focus trong modal, Escape/đóng trả focus, khóa cuộn nền và phục hồi khi đóng. Điều hướng hoặc đổi tài khoản đóng ngăn kéo; không lưu thêm storage hoặc tự gửi đơn. Thông báo giỏ trong bộ nhớ và giá cần được kiểm tra lại vẫn hiện rõ.
- 378 kiểm thử hồi quy đạt; ba Playwright cart đạt với Edge/API kiểm soát, gồm một ca ngăn kéo mới. Đã xem ảnh mobile, không tràn ngang trong ngăn kéo ở 360/390/768/1280px; TypeScript/lint/build đạt. Chưa kiểm chứng backend thật; chưa stage/commit/push.
- CartDrawer trong bảng rà soát F.12.17 đã hoàn thành; CartItem chưa tách riêng. Toàn bộ giao diện vẫn chưa hoàn tất, các mục bản đồ/dashboard/API phụ thuộc còn như bảng rà soát.

## CartItem dùng chung F.12.19

- Tách components/cart/CartItem.tsx theo thiết kế, dùng cho CartPage và CartDrawer. Component nhận dòng giỏ/callback, dùng QuantityControl chung, định dạng cùng giá quan sát/tổng dòng và cùng nhãn nút xóa. Chế độ compact dùng heading h3 trong ngăn kéo, trang giỏ dùng h2; link trong ngăn kéo đóng modal trước khi chuyển trang.
- Giữ CartContext và các quy tắc giỏ một quán hiện có. Ba Playwright cart đạt với Edge/API kiểm soát; typecheck/lint/build đạt. Không thay API hoặc thêm dependencies. Chưa stage/commit/push; toàn bộ giao diện vẫn chưa hoàn tất, các mục phụ thuộc API và bản đồ còn như bảng F.12.17.

## Tổng quan vận hành chủ quán F.12.20

- Thêm vendor/DashboardPage.tsx tại /vendor/dashboard, link từ tài khoản vendor và returnTo login. Dùng GET hồ sơ private và RoleGuard, đổi tài khoản tải lại; kiểm tra response, loading/lỗi/làm mới. Chỉ 404 NOT_FOUND mở hướng dẫn tạo hồ sơ; lỗi mạng không bị hiểu là chưa có quán.
- Hiển thị trạng thái duyệt, khả năng nhận đơn do máy chủ trả, tên/địa chỉ/giờ Việt Nam (cả ngày/qua đêm)/bán kính. Hướng dẫn pending/suspended/tắt nhận đơn/ngoài giờ; liên kết hồ sơ, thực đơn, đơn hàng luôn có để xử lý đơn cũ khi tạm ngừng. Không tự bật nhận đơn hoặc gửi mutation.
- Đây là dashboard vận hành, chưa có thống kê doanh thu/KPI hoặc StatsPage vì chưa có API tương ứng. /vendor vẫn là trang tài khoản. Giao diện toàn bộ chưa hoàn tất; bảng thiếu F.12.17 được cập nhật bởi mốc này cho phần dashboard vendor vận hành.
- 378 unit/UI hồi quy và hai Playwright vendorDashboard mới đạt với Edge/API kiểm soát, không tràn ngang 360/390/768/1280px, đã xem ảnh mobile. TypeScript/lint/build đạt; chưa kiểm chứng backend/PostgreSQL thật. Chưa stage/commit/push.

## Tổng quan quản trị F.12.21

- Thêm admin/DashboardPage.tsx tại /admin/dashboard, RoleGuard/returnTo và link từ tài khoản admin. Bốn ô tổng quán, quán pending, món chuẩn, nguyên liệu đọc total từ API tương ứng với limit1; không lấy items.length làm tổng. Số liệu bao gồm mô phỏng nếu có và tải độc lập, không cam kết cùng một thời điểm giao dịch.
- Mỗi ô có tải/lỗi/retry và liên kết quản lý hoạt động cả khi số liệu lỗi. Total sai kiểu/âm không được biến thành 0. Đổi tài khoản hủy/bỏ dữ liệu cũ; không có mutation. Link xét duyệt mở danh sách và hướng dẫn chọn bộ lọc pending.
- 378 kiểm thử hồi quy, hai Playwright adminDashboard mới đạt với Edge/API kiểm soát; không tràn ngang 360/390/768/1280px. TypeScript/lint/build đạt; chưa kiểm chứng backend/PostgreSQL thật. Chưa stage/commit/push.
- Tổng quan quán/danh mục admin đã có; chưa có KPI doanh thu/người dùng/chất lượng dữ liệu. Toàn bộ giao diện chưa hoàn tất, các phần API phụ thuộc và bản đồ trong rà soát F.12.17 còn phải triển khai.

## Đợt hoàn thiện component chung F.12.22

- Theo yêu cầu người dùng, gom ba việc liên quan thành một đợt commit: OrderCard dùng chung cho danh sách đơn customer/vendor (giữ snapshot, tổng máy chủ, giờ Việt Nam và đường chi tiết theo vai trò); NotFoundPage tách khỏi router; AddressFallback tách form nhập tọa độ khỏi LocationPicker, giữ validation/focus và reset dữ liệu khi xóa vị trí. AddressFallback chưa phải geocoding hay bản đồ.
- Tám Playwright đạt với Edge/API kiểm soát: hai search, hai orders, ba vendorOrders và một commonNavigation mới. Ca mới xác nhận 404 về trang chủ và xóa vị trí làm trống tên/tọa độ. TypeScript/lint/build/diff check đạt. Không thay dependencies hoặc nghiệp vụ backend.
- Unit test chưa chạy được trong lượt này: Windows Application Control chặn node_modules/@rolldown/binding-win32-x64-msvc/rolldown-binding.win32-x64-msvc.node; Vitest fallback WASI không có. Đã xác nhận bằng require native binding trực tiếp. Mốc 378 unit/UI là kết quả lượt trước, không ghi là kiểm chứng lại cho đợt này. Cần chạy lại Vitest trên môi trường được phép nạp binding trước khi coi kiểm chứng đầy đủ.
- Chưa stage/commit/push. Toàn bộ giao diện chưa hoàn tất; bản đồ/geocoding, thống kê và các màn hình phụ thuộc API còn như bảng rà soát. Tiếp tục gom nhiều việc liên quan cho mỗi commit theo yêu cầu mới.

## Bản đồ vị trí quán và chỉ đường F.12.23

- Gom MapView, tiện ích URL bản đồ/chỉ đường và tích hợp RestaurantInfo dùng chung ở trang quán/món. Bản đồ OpenStreetMap iframe chỉ tải khi bấm xem; có ẩn, tọa độ văn bản, attribution và link mở ngoài khi không hiển thị. Liên kết Google Maps chỉ gửi tọa độ đích công khai, không gửi vị trí khách hay token. Tọa độ sai không tạo URL.
- Không cần API key/dependency mới. Tài liệu đã đối chiếu: https://wiki.openstreetmap.org/wiki/Export (HTML iframe) và https://developers.google.com/maps/documentation/urls/get-started (Maps URLs). Đây là bản đồ một quán; chưa có geocoding, chọn điểm trên bản đồ hay bản đồ nhiều kết quả tìm kiếm. Nội dung bên trong iframe do nhà cung cấp quản lý; không thể xác nhận tile đã tải chỉ bằng sự kiện iframe.
- Ba Playwright maps/catalog đạt với API kiểm soát, gồm chặn request OSM để xác nhận fallback và thực đơn vẫn hoạt động, không tải trước khi bấm và URL đích đúng. Không tràn ngang 360/1280px; typecheck/lint/build đạt. Chưa kiểm chứng tile/provider trực tiếp hoặc backend thật.
- Thêm sáu ca unit URL nhưng Vitest vẫn không khởi động do native binding Rolldown bị chặn như F.12.22; chưa ghi các ca này đạt. Không thay dependencies để vượt chính sách hệ thống. Chưa stage/commit/push; toàn bộ giao diện chưa hoàn tất.

## Bản đồ trong kết quả tìm kiếm F.12.24

- Gom chọn quán trên kết quả tìm kiếm, bản đồ/chỉ đường và trạng thái nhận đơn thành một đợt. SearchResultMap dùng MapView chung; các món cùng quán gộp theo ID, chỉ liệt kê quán thuộc trang hiện tại. Đổi quán đóng bản đồ; đổi trang, loại kết quả, truy vấn hoặc vị trí bỏ lựa chọn cũ. Bản đồ ngoài chỉ tải sau thao tác bấm xem.
- Nhãn khả năng nhận đơn tôn trọng can_receive_orders từ máy chủ ngay cả khi is_open và accepting_orders đều true. Không tự suy ra quán được phép nhận đơn.
- Sáu Playwright search/maps/catalog đạt với Edge/API kiểm soát (ba search được chạy lại sau khi sửa thao tác mở form tọa độ trong test). Bao phủ gộp quán, đổi lựa chọn/trang/vị trí, kết quả rỗng, liên kết chỉ đường và responsive 360/390/768/1280px; đã xem ảnh mobile. TypeScript/lint/build đạt. Chưa kiểm chứng backend hoặc nhà cung cấp bản đồ trực tiếp.
- Vitest chưa được kiểm chứng lại do giới hạn native binding đã ghi ở F.12.22. Đây vẫn là bản đồ một quán được chọn, chưa phải bản đồ tổng quan nhiều marker, geocoding hay chọn điểm. Toàn bộ giao diện chưa hoàn tất. Chưa stage/commit/push.

## Ảnh món tại quán — bổ sung theo yêu cầu người dùng

- Thêm image_url nullable cho MenuItem bằng migration 002, không sửa migration 001. API vendor nhận URL HTTPS tối đa 2.048 ký tự; public/detail/search cùng trả ảnh. PUT thiếu trường giữ ảnh cũ, null/rỗng xóa ảnh. Backend không tải ảnh từ URL.
- Chủ quán nhập/xem trước/xóa ảnh trong biểu mẫu món; dùng DishImage chung trong danh sách vendor, tìm kiếm, thực đơn và chi tiết khách. Có lazy loading, kích thước ổn định, alt theo tên món, không gửi referrer; ảnh thiếu/lỗi có nội dung thay thế. Chưa có tải file từ máy hay bộ ảnh món mẫu.
- 199 kiểm thử menu/migration và 99 kiểm thử search backend đạt; năm Playwright catalog/ảnh/vendorMenu đạt với API và ảnh kiểm soát. Xác nhận validation, lưu/xóa ảnh, giữ ảnh với client cũ, ảnh lỗi và bố cục 360/1280px; đã xem ảnh mobile. TypeScript/lint/frontend build và Ruff các file backend thay đổi đạt. Vitest chưa chạy lại do hạn chế native binding đã ghi ở F.12.22; ảnh kiểm thử chỉ là fixture, chưa chứng minh một nhà cung cấp ảnh thực tế.
- Đã nâng SQLite local lên revision 002, alembic check không phát hiện lệch schema và khởi động lại backend. Tài khoản/dữ liệu hiện có được giữ; tài khoản admin local không đưa vào mã nguồn. Chưa commit/push. Toàn bộ giao diện dự án vẫn chưa hoàn tất.

## Bộ dữ liệu demo local theo yêu cầu người dùng

- Thêm scripts/seed.py và demo_data.py: 20 quán, 20 món chuẩn tự biên soạn, 200 món bán, 20 vendor và 36 nguyên liệu mới khi DB chưa có các tên tương ứng. Bản ghi mới gắn is_simulated; không nhận là dữ liệu ViFoodRec hoặc dữ liệu địa điểm thật. Không tạo admin/đơn/review/sự kiện giả.
- Mỗi quán có 10 món, giá biến thiên hợp lệ, đầy đủ liên kết nguyên liệu, quán approved/nhận đơn/mở cả ngày cho demo. Vị trí mô phỏng quanh 21.0100, 105.8255; tìm kiếm bán kính 5 km. Không nạp ảnh chưa có nguồn; vendor thêm ảnh bằng luồng đã triển khai.
- Nạp bằng một transaction, nhận diện vendor qua email và món chuẩn qua source_id demo; chạy lại chỉ thêm phần thiếu, giữ giá/ảnh/mật khẩu/trạng thái đã sửa. Tài khoản demo trùng tài khoản thật làm rollback. Mật khẩu sinh ngẫu nhiên và chỉ in cho tài khoản mới; không đưa vào tài liệu/Git. Không chạy seed đồng thời.
- Hai test seed đạt: số lượng/liên kết, chạy lại không tạo trùng, giữ chỉnh sửa/admin và rollback khi xung đột. Ruff đạt. Đã sao lưu SQLite local trước khi nạp, chạy seed thật hai lần (lần hai tạo 0). API thật qua Vite trả 200 món và 21 quán trong phạm vi (20 quán mới + một quán có sẵn). Đã thử trình duyệt Edge với API thật: tìm kiếm hiển thị 12 món/trang, mở quán demo có 10 món, mobile 360px không tràn ngang. Không thay frontend trong lượt này.
- Bộ demo chưa hoàn tất kế hoạch 100 món ViFoodRec, 30 người dùng, 100 đơn, ETL/BI hay nghiệm thu PostgreSQL. Toàn bộ dự án/giao diện vẫn còn hạng mục. Chưa stage/commit/push.

## Khảo sát thủ công quán thực tế quanh Thủy Lợi

- Theo yêu cầu chuyển từ dữ liệu demo sang khảo sát nguồn công khai, thu thập thủ công 15 quán/59 mục thực đơn, 48 mục có giá. Có website quán, trang beFood và hai bài giới thiệu; ghi URL và mức truy cập theo từng quán, không chép review/rating hoặc ảnh nguồn. Hai quán quốc tế cần duyệt phạm vi món Việt; một quán có địa chỉ mâu thuẫn chưa chốt.
- Lưu manual_restaurants_thuy_loi.json và bảng nguồn trong README seed, cập nhật NGUON_DU_LIEU. Năm quán đọc được nội dung trang trực tiếp, mười quán dựa chỉ mục tìm kiếm. Công cụ web không mở được Maps và công cụ trình duyệt không kết nối được; link Maps chỉ là link tra cứu do tạo từ tên/địa chỉ, chưa xác minh Place ID hay tọa độ.
- Kiểm tra JSON hợp lệ, 15 ID/tên riêng biệt, 59 món, giá là số nguyên dương hoặc null, mọi quán chưa xác nhận tham gia/không nhận đơn. Không gán tọa độ/giờ/ảnh/nguyên liệu thiếu. Đây là danh sách tham khảo chưa nạp DB/hiển thị trong app; dữ liệu demo cũ vẫn giữ nguyên. Không coi dữ liệu web là xác nhận của chủ quán hoặc kết quả đánh giá AI/BI. Chưa stage/commit/push.

## Thay bộ cũ bằng tài khoản chủ quán và thực đơn local theo khảo sát

- Theo yêu cầu xóa dữ liệu demo cũ, đã sao lưu SQLite rồi xóa 20 vendor namespace demo.vendor, 20 quán [Demo], 200 món, 20 món chuẩn cũ, 36 nguyên liệu không còn dùng và một đơn người dùng đặt tại quán demo (kèm dòng đơn/lịch sử). Giữ nguyên tài khoản khách, vendor người dùng tự đăng ký, quán Bún chả Hà Nội và admin, kể cả admin có cờ mô phỏng. Không xóa toàn bộ DB hoặc tắt FK.
- Thêm scripts/seed_hanoi.py: chọn 14 hồ sơ có địa chỉ trong khảo sát, bỏ hồ sơ địa chỉ mâu thuẫn. Tên và địa chỉ giữ đúng cặp theo nguồn; tạo 14 vendor với mật khẩu riêng, 58 món chuẩn nội bộ và 116 món bán (bản gốc + phần lớn tự tạo). Giữ nguồn tham khảo tách khỏi dữ liệu thử; không nhận là quán đối tác hoặc Google Maps đã xác minh trực tiếp. Không gán nguyên liệu đoán; món chưa xác nhận nguyên liệu. Giá thiếu dùng 60.000 VNĐ và phần lớn thêm 15.000 VNĐ đều là số thử nghiệm.
- Tọa độ mô phỏng quanh 21.0100, 105.8255, giờ cả ngày và bán kính 5 km chỉ phục vụ thử local. Quán/món mới vẫn is_simulated=true. Public DTO thêm data_notice; giao diện tìm kiếm/thực đơn/chi tiết hiện thông báo. Không tạo chỉ đường cho tọa độ thử nghiệm. Đơn mới kế thừa cờ mô phỏng của tài khoản/quán/món. Không có migration hoặc dependencies mới.
- Purge/thêm nằm trong cùng transaction và FK vẫn bật. ID mới vượt mức trước xóa để JWT/giỏ cũ không trỏ nhầm sang bản ghi mới. Namespace tài khoản trùng dữ liệu thật làm rollback. CLI scripts.seed mặc định chuyển sang bộ mới, chạy lại không tạo trùng hoặc đặt lại dữ liệu đã sửa; helper seed_demo cũ chỉ phục vụ hồi quy. Credential và backup nằm trong .runtime/local, không đưa mật khẩu vào Git.
- Hai test thay dữ liệu/rollback đạt; bộ hồi quy restaurants/search/menu/orders 429 ca đạt, ba ca kiểm tra nguồn mô phỏng đơn và thông báo public đạt sau khi chỉnh fixture. Bảy Playwright maps/search/catalog đạt với API kiểm soát. TypeScript/lint/build/Ruff đạt. Vitest vẫn chưa kiểm chứng lại do hạn chế native binding đã ghi trước đó.
- Kiểm tra API thật: đăng nhập được cả 14 vendor, mỗi người có đúng quán/thực đơn riêng, tổng 116 món có thông báo local. Chạy seed lại tạo 0 bản ghi. Đã thử giao diện thật, 116 món trong 5 km, bố cục 360/1280px không tràn và không có chỉ đường từ tọa độ giả; ảnh lưu local. Bộ cũ đã được thay trong ứng dụng; khảo sát gốc vẫn lưu để đối chiếu. Chưa stage/commit/push.

## Ảnh minh họa món cho bộ local

- Theo yêu cầu không cần ảnh thực tế từ quán, dùng imagegen tạo 8 ảnh minh họa nhóm món, chuyển PNG sang JPEG giữ kích thước/nội dung, tổng khoảng 3,16 MB. Ảnh final lưu trong frontend/public/images/dishes, metadata nguồn AI đi kèm; không phụ thuộc hotlink hay tải lại từ nhà cung cấp khi chạy web.
- Mở rộng image_url để nhận đúng 8 đường dẫn đóng gói, giữ HTTPS và chặn đường dẫn tùy ý. DishImage chung hiển thị nhãn/alt ảnh minh họa AI, giữ lazy loading và fallback; trang vendor giữ/lưu được ảnh local và thay được HTTPS. Seed mới gán ảnh theo tên nhóm món; script assign_menu_images chỉ bổ sung ảnh thiếu cho namespace local, giữ ảnh hiện có.
- Đã sao lưu SQLite rồi bổ sung ảnh cho 116 món hiện có; không tạo/xóa món/tài khoản hoặc thay giá. Không có migration/dependency mới. Đây chỉ là hình minh họa, không xác nhận món/khẩu phần/nguyên liệu của quán.
- 185 kiểm thử backend menu/ảnh/seed đạt; hai ca API round-trip HTTPS/local chạy sau bổ sung parameter đều đạt. Sáu Playwright catalog/dishImages/vendorMenu đạt, thêm một Playwright giữ ảnh local khi sửa món đạt; cả 8 JPEG được trình duyệt decode thành công. TypeScript/lint/build/Ruff đạt. Vitest chưa chạy lại do hạn chế native binding đã ghi trước đó. Chưa stage/commit/push.

## Thử ảnh chụp món từ nguồn web

> Lịch sử thử nghiệm: ảnh web và script dưới đây đã được gỡ theo yêu cầu tiếp theo; trạng thái hiện tại xem mục Cloudinary ở cuối tài liệu.

- Theo yêu cầu thử ảnh thật thay ảnh AI, tìm qua công cụ tìm kiếm web và mở trang nguồn Wikimedia Commons, không nhận là đã mở Google Images trực tiếp. Chọn Bun cha.jpg, tác giả tuhang (Olive82), CC BY-SA 4.0: https://commons.wikimedia.org/wiki/File:Bun_cha.jpg. Tải file gốc 54.276 byte, SHA-1 khớp nguồn, không chỉnh file ảnh; lưu trong frontend/public/images/dishes/bun-reference-tuhang.jpg kèm metadata/giấy phép reference-photos.json.
- UI hiển thị Ảnh tham khảo, credit tác giả và link giấy phép thay nhãn AI. Mở rộng danh sách đường dẫn ảnh local thêm đúng file này. Script try_reference_photos sao lưu DB rồi chỉ thay ảnh AI mặc định của bún chả local; giữ ảnh do người dùng chọn, bún riêu và dữ liệu ngoài bộ. Đã áp dụng cho 8 món bún chả; nhóm khác giữ ảnh hiện có. Seed mới cũng chọn ảnh chụp cho bún chả.
- Mười test backend về validation/ảnh/giữ dữ liệu/API round-trip đạt; TypeScript/lint/build/Ruff đạt. Lần chạy Playwright đầu thất bại vì frontend đã dừng (connection refused), đã bật lại frontend/backend và chạy lại: sáu ca dishImages/vendorMenu đạt, gồm decode ảnh thật, credit/license và bố cục 360/1280px khi chặn truy cập Wikimedia. Đã mở trang món thật /menu-items/239 với API local, ảnh decode đúng 720×481, xem ảnh chụp mobile và xác nhận credit hiện rõ. Không thêm dependency hoặc migration; chưa stage/commit/push.

## Dọn bản nháp cục bộ

- Theo yêu cầu người dùng, chỉ dọn bản nháp khi bản chính tương ứng đã được tích hợp, kiểm thử, commit và không có thay đổi chưa commit.
- Đã xóa bảy bản `models.py` cũ trong `.runtime/pending-implementation/src/backend/app/users/`, `preferences/`, `restaurants/`, `menu/`, `orders/`, `reviews/`, `tracking/`. Bản chính của chúng vẫn nằm trong `src/` và lịch sử Git.
- Trước khi dọn tracking đã bảo toàn nguyên lớp BlindEvaluation chưa tích hợp sang bản nháp `src/backend/app/ai/evaluation_models.py` trong `.runtime/pending-implementation/`. Các bản nháp schema/service/router chưa tích hợp và công cụ Python/uv đang dùng để kiểm tra vẫn được giữ lại; API tracking chính đã nằm trong `src/backend/app/tracking/`.
- DB rỗng dùng để sinh migration ở `.runtime/migration-generation/` đã được dọn sau khi sinh xong. Các bản nháp migration cũ chưa được dùng hoặc chép đè vào migration hiện tại.
- Không xóa toàn bộ `.runtime/` trong lúc công cụ ở đó vẫn phục vụ kiểm thử; không thêm bản nháp vào commit.
- Đã dọn sáu file backend auth nháp sau khi bản chính được commit tại `dd97505` và không còn thay đổi chưa commit. Frontend auth mới tích hợp chưa commit nên bản nháp frontend tiếp tục được giữ; mã chạy chính không phụ thuộc chúng.

## Giữ ảnh AI và tải ảnh món lên Cloudinary

- Theo yêu cầu mới, đã sao lưu SQLite, khôi phục ảnh AI cho 8 món bún chả dùng ảnh web, xóa ảnh Wikimedia/metadata/script thử và mã credit tương ứng. DB local không còn URL ảnh tham khảo đó. Giữ nguyên 8 ảnh AI đóng gói, metadata nguồn AI, nhãn minh họa và seed gán ảnh AI.
- Thêm Cloudinary/Pillow vào requirements và ba biến backend trong `.env.example`. Backend cung cấp GET `/vendor/menu-images/config`, POST `/vendor/menu-images` nhận bytes file với JWT vendor/membership; quán được lấy từ token, không nhận ID quán tùy ý. Kiểm tra JPEG/PNG/WebP theo nội dung thật, tối đa 5 MB/20 triệu điểm ảnh/một khung; SDK ký upload phía server, public_id ngẫu nhiên theo quán, không ghi đè hoặc trả khóa ra frontend.
- Biểu mẫu thêm/sửa món có chọn file tiếng Việt, xem trước, tải lên/bỏ lựa chọn, trạng thái lỗi/loading và chống gửi lặp. Chặn cả nút lưu và Enter khi ảnh đang chờ tải; upload lỗi giữ URL cũ và dữ liệu biểu mẫu. Chỉ gán URL sau thành công và chỉ lưu DB khi chủ quán lưu món. API client hỗ trợ body file/timeout upload, giữ JWT/refresh. Chưa cấu hình vẫn có thể giữ ảnh hoặc nhập HTTPS.
- 200 ca backend liên quan đạt (16 upload và 184 hồi quy menu/ảnh); 8 Playwright ảnh/thực đơn đạt, gồm raw bytes/header xác thực, lỗi giữ ảnh, không gửi lặp, lưu URL và bố cục 360px. Đã kiểm tra ảnh chụp giao diện mobile; typecheck/lint/build/Ruff đạt. Kiểm thử Cloudinary dùng provider được kiểm soát, chưa thay cho upload thật bằng tài khoản người dùng.
- Đã khởi động lại backend local và gọi endpoint cấu hình thật: 200, `configured=false` tại thời điểm kiểm tra. Người dùng sẽ tự điền `.env`; chưa xác minh upload lên cloud thật. Không ghi đè `.env`, không thêm migration, chưa stage/commit/push. Ảnh upload nhưng hủy lưu/thay thế có thể còn dư; hiện quản lý qua Cloudinary Media Library, chưa có API xóa ảnh dư.
- Cập nhật sau khi người dùng điền `.env`: đã đọc đủ cấu hình và khởi động lại đúng backend đang giữ cổng 8000 với quyền mạng. GET cấu hình thật trả `configured=true`; POST ảnh JPEG qua API vendor thật trả 201. Tải URL CDN và giải mã ảnh thành công ở kích thước 1448×1086. Đã xóa đúng ảnh thử vừa upload qua Cloudinary (`result=ok`), không sửa dữ liệu món, không để lại script/ảnh tạm hoặc đưa khóa ra log/Git. Cấu hình Cloudinary trên máy local đã được kiểm chứng; kiểm thử tự động vẫn dùng provider kiểm soát.

## Dọn file tạm sau tích hợp ảnh món

- Đã xóa 16 file cục bộ hết dùng: script kiểm tra/chuyển dữ liệu chạy một lần, ảnh chụp giao diện demo/khảo sát/ảnh web/Cloudinary, danh sách đường dẫn PNG nguồn đã chuyển sang JPEG và hai DB preview auth. Dọn ba thư mục preview/sinh migration đã rỗng; giải phóng khoảng 1,94 MiB. Bỏ lệnh chụp ảnh cố định trong test Cloudinary để các lần chạy sau không tạo thêm ảnh vào `.runtime/local`; Playwright vẫn tự lưu ảnh khi test lỗi theo cấu hình chung.
- Giữ mã nguồn và kiểm thử đang dùng, 8 ảnh AI cùng metadata, file tài khoản/biên nhận tạo quán, bản sao lưu SQLite, log của server đang chạy và công cụ Python/uv. Các bản nháp chưa tích hợp có nội dung riêng nên tiếp tục được bảo toàn, không chép vào source hoặc commit. Helper demo cũ hiện còn được test thay thế dữ liệu cũ sử dụng, không xóa khi chưa thay fixture tương ứng.
- Không thay `.env`, DB ứng dụng hoặc hành vi nghiệp vụ; chưa stage/commit/push.


## Tổng kết đợt hoàn thiện Infrastructure – Backend và Docker

Mục này tổng hợp kết quả triển khai 24 commit Infrastructure cá nhân (trên nhánh `Dinh-Van-Manh`) trước khi đồng bộ và mở Pull Request tích hợp vào `nhom14-65httt`. Hoàn thành đợt Infrastructure không đồng nghĩa toàn bộ dự án đã hoàn tất. Các mốc F.5–F.12, bảng tiến độ ban đầu và nhật ký của thành viên khác phía trên được giữ nguyên.

### Tóm tắt triển khai theo nhóm

- **A. Cấu hình PostgreSQL:** PostgreSQL 16 trên Docker Compose; ràng buộc cổng publish vào `127.0.0.1:${POSTGRES_PORT:-5432}:5432`; bắt buộc cấu hình `POSTGRES_PASSWORD` (bỏ fallback `changeme`); đồng bộ nội suy `POSTGRES_DB`/`POSTGRES_USER`/`POSTGRES_PASSWORD` giữa `db` và `backend`; phân biệt kết nối local (`localhost:<POSTGRES_PORT>`) với mạng nội bộ Docker (`db:5432`, buộc `DATABASE_URL=""`); bảo toàn persistent volume `pgdata`.
- **B. Backend Docker image:** tối ưu layer cài đặt runtime dependencies trong `src/backend/Dockerfile` (chỉ `COPY requirements.txt` trước `pip install`); sửa lỗi `IndexError: 3` khi đọc cấu hình trong `/app/app/config.py` và bảo toàn tương thích local/Docker cho `.env` và `DATA_DIR`; bổ sung regression tests cấu hình; mở rộng `.dockerignore`; chạy container bằng non-root `appuser` (`UID/GID 10001`, `PYTHONDONTWRITEBYTECODE=1`); bổ sung smoke test cho image độc lập (`scripts/smoke_backend_image.sh`).
- **C. Tích hợp Docker Compose:** bổ sung Docker healthcheck cho `backend` (`GET /health` bằng `urllib.request`); cấu hình `frontend` chờ `backend` `service_healthy`; khắc phục `src/frontend/package-lock.json` (bổ sung 27 gói optional `esbuild@0.28.2` cho `npm ci` trong `node:20-alpine` mà không đổi phiên bản dependency hiện có); bổ sung smoke test tích hợp toàn stack (`scripts/smoke_compose.sh`).
- **D. Database readiness và connection timeout:** giữ `GET /health` độc lập cho liveness; bổ sung `check_database_readiness()` (`SELECT 1`) và `GET /ready` (`200` / `503`, không yêu cầu JWT, không lộ credentials/raw exception); bổ sung unit/API tests (`test_readiness.py`) và PostgreSQL integration tests (`test_postgresql_readiness.py`); tích hợp kiểm tra `/ready` vào `scripts/smoke_compose.sh`; bổ sung `POSTGRES_CONNECT_TIMEOUT` (mặc định `3` giây, hợp lệ `2`–`30` giây) cho `postgresql`/`postgresql+psycopg2` và bảo toàn tương thích SQLite (`test_database_timeout.py`).
- **E. Developer tooling (`Makefile`):** bổ sung `test-infra`, `test-readiness`, `test-postgres`, `smoke-backend`, `smoke-compose`; hỗ trợ override `PYTHON`, `BASH`, `IMAGE`; chuẩn hóa `$(PYTHON) -m pip|pytest|ruff` cho các target local; hoàn thiện `.PHONY` (`build-frontend`); bổ sung kiểm tra tham số bắt buộc (`msg` ở `migrate-new`, `input` ở `load-vifoodrec`) và guard kiểm tra tồn tại module thực tế cho `seed`, `load-vifoodrec`, `etl`.
- **F. Tài liệu:** đồng bộ `.env.example`, [hướng dẫn cài đặt](HUONG_DAN_CAI_DAT.md#chạy-bằng-docker) và [README backend](../src/backend/README.md#liveness-readiness-và-kiểm-thử-infrastructure) theo implementation thực tế, gồm hướng dẫn GNU Make và lệnh thay thế khi không có Make.

### Truy vết commit Infrastructure (24 commit)

| Hạng mục | Commit hash | Nội dung triển khai | Trạng thái implementation |
| :--- | :--- | :--- | :--- |
| A. Cấu hình PostgreSQL | `a4554ed`, `548b0b6`, `5a32ea6`, `e9a270b` | Ràng buộc cổng PostgreSQL vào `127.0.0.1`; bắt buộc `POSTGRES_PASSWORD`; bổ sung kiểm thử kết nối PostgreSQL opt-in; đồng bộ cấu hình PostgreSQL giữa `db` và `backend` | Đã triển khai |
| B. Backend Docker image | `88c207a`, `b7bd7ea`, `274bf22`, `2504229`, `d7aacc1`, `e5dfb01` | Tối ưu layer `requirements.txt`; sửa lỗi đọc `.env`/`DATA_DIR` trong Docker; regression tests `test_config.py`; tối ưu `.dockerignore`; non-root `appuser` (`10001:10001`); `scripts/smoke_backend_image.sh` | Đã triển khai |
| C. Tích hợp Docker Compose | `520a11b`, `837fd6b`, `ac098fb`, `60f1359` | Backend Docker healthcheck; hotfix `package-lock.json` cho frontend `npm ci`; `frontend` chờ `backend` `service_healthy`; `scripts/smoke_compose.sh` | Đã triển khai |
| D. Readiness và timeout | `011812c`, `b5d4908`, `a5fc086`, `872e11e`, `2f8711b` | `check_database_readiness()` & `GET /ready`; unit/API tests `test_readiness.py`; integration tests `test_postgresql_readiness.py`; tích hợp `/ready` vào `smoke_compose.sh`; cấu hình `POSTGRES_CONNECT_TIMEOUT` & `test_database_timeout.py` | Đã triển khai |
| E. Developer tooling | `005ac7c`, `cd74042`, `3948655` | Bổ sung `test-infra`/`test-readiness`/`test-postgres`, `smoke-backend`/`smoke-compose`, biến `PYTHON`/`BASH`/`IMAGE`, chuẩn hóa `.PHONY`, validate tham số và guard module chưa tích hợp | Đã triển khai |
| F. Tài liệu | `0aa4009`, `a3ff874` | Cập nhật `.env.example`, `HUONG_DAN_CAI_DAT.md` và `src/backend/README.md` về PostgreSQL, readiness, timeout, Makefile và smoke tests | Đã triển khai |

### Bằng chứng kiểm thử

| Nhóm kiểm thử | Nguồn / File | Trạng thái xác minh | Ghi chú bằng chứng |
| :--- | :--- | :--- | :--- |
| Configuration tests | `tests/test_config.py` | Đã xác minh trực tiếp | Chạy bằng `.venv` đạt cùng `test_database_timeout.py` (tổng 42 passed, 0 failed); Ruff check/format đạt |
| Backend health tests | `tests/test_health.py` | Chưa xác minh độc lập trong Agent | `FastAPI TestClient`/`anyio` bị chặn socket trong Windows sandbox Agent; developer xác nhận hoàn thành trước khi commit, chưa có log đính kèm |
| Database readiness tests | `tests/test_readiness.py` | Xác minh một phần trong Agent | 11/17 ca (10 unit test + OpenAPI) đạt 11 passed và Ruff đạt trong Agent; 6 ca dùng `TestClient` bị chặn bởi sandbox (developer xác nhận hoàn thành) |
| Database timeout tests | `tests/test_database_timeout.py` | Đã xác minh trực tiếp | Đạt trong lượt chạy 42 passed cùng `test_config.py`; Ruff check/format đạt (không chạm DB thật) |
| PostgreSQL connection integration tests | `tests/test_postgresql_connection.py` | Chỉ xác minh skip mode & Ruff trong Agent | Skip mode: 8 skipped; opt-in trong sandbox bị `Permission denied` cổng 5432 (1 passed dialect, 7 failed kết nối); runtime với PostgreSQL thật do developer chạy ngoài sandbox, chưa có log đính kèm |
| PostgreSQL readiness integration tests | `tests/test_postgresql_readiness.py` | Chỉ xác minh skip mode & Ruff trong Agent | Skip mode: 4 skipped; Ruff check/format đạt; runtime `RUN_POSTGRES_TESTS=1` chưa chạy trong Agent (cần chạy ngoài sandbox) |
| Backend Docker image smoke test | `scripts/smoke_backend_image.sh` | Chỉ xác minh tĩnh trong Agent | Thuần LF, Python nhúng hợp lệ (`ast.parse`); `bash -n` (`STATUS_DLL_INIT_FAILED`) và Docker Engine pipe bị chặn trong sandbox (developer xác nhận hoàn thành) |
| Docker Compose integration smoke test | `scripts/smoke_compose.sh` | Chỉ xác minh tĩnh & unit harness trong Agent | Thuần LF, Python/JS nhúng hợp lệ, 7/7 ca mô phỏng `check_backend_http_readiness()` đạt; runtime Compose và `bash -n` bị chặn trong sandbox (developer xác nhận hoàn thành) |
| Makefile target verification | `Makefile` | Chỉ xác minh tĩnh trong Agent | Kiểm tra tĩnh đạt 22/22 target `.PHONY`, TAB, `## help`, cân bằng cú pháp; `make.exe` bị chặn trong sandbox (`Illegal System DLL Relocation`) |
| Documentation consistency | `.env.example`, `HUONG_DAN_CAI_DAT.md`, `src/backend/README.md` | Đã xác minh trực tiếp | Đối chiếu biến `config.py`, target `Makefile`, đường dẫn file, 33/33 liên kết/anchor và cân bằng code fence đều đạt |

### Lệnh tái lập nghiệm thu

Các lệnh sau dùng để thành viên khác tái lập kiểm thử (chạy từ thư mục `nhom14-65httt/` trong Git Bash; đây là hướng dẫn tái lập, không phải tuyên bố Agent đã thực thi trong lượt cập nhật tài liệu này):

```bash
make SHELL=bash help
make SHELL=bash test-infra
make SHELL=bash test-postgres
make SHELL=bash smoke-backend
make SHELL=bash smoke-compose
```

Điều kiện tiên quyết: GNU Make và Bash khả dụng; đã kích hoạt virtual environment `src/backend/.venv` (hoặc truyền `PYTHON=...`) cho `test-infra`/`test-postgres`; PostgreSQL local đang chạy và `.env` hợp lệ cho `test-postgres`; image `nhom14-65httt-backend:latest` đã tồn tại cho `smoke-backend`; stack Docker Compose đang chạy cho `smoke-compose`. Lưu ý **image freshness**: `smoke-backend` chỉ kiểm chứng bản image hiện có, cần chạy `docker compose build backend` nếu mã nguồn mới thay đổi. Xem chi tiết và lệnh thay thế khi không có GNU Make tại [hướng dẫn cài đặt](HUONG_DAN_CAI_DAT.md#sử-dụng-gnu-make-và-kiểm-thử-smoke-docker) và [README backend](../src/backend/README.md#liveness-readiness-và-kiểm-thử-infrastructure).

### Giới hạn kỹ thuật và hạng mục cần kiểm chứng tiếp

- `GET /health` chỉ kiểm tra FastAPI liveness; `GET /ready` chỉ xác nhận kết nối `SELECT 1`, không chứng minh schema đã migrate hoặc toàn bộ API nghiệp vụ hoạt động.
- `POSTGRES_CONNECT_TIMEOUT` chỉ giới hạn quá trình thiết lập kết nối `psycopg2`, không phải hard deadline cho toàn bộ HTTP request, chưa áp dụng `statement_timeout` toàn cục và không thay đổi `pool_timeout`.
- Các kiểm thử kết nối/readiness hiện tại là truy vấn đọc tuần tự, không đánh đồng với kiểm thử tranh chấp đồng thời (concurrency), khóa hàng hay rollback giao dịch ghi.
- `smoke_backend_image.sh` chỉ kiểm thử image độc lập (`--network none`), không thay thế `smoke_compose.sh`; cấu hình Docker Compose hiện tại phục vụ môi trường development, chưa phải production-ready deployment.
- Qua đối chiếu source tree hiện tại, ba module `scripts.seed`, `scripts.load_vifoodrec` và `app.etl.run_etl` chưa tồn tại (đã có guard trong `Makefile`). Hoàn thiện Infrastructure không đồng nghĩa AI, ETL, BI, Power BI hay dashboard đã hoàn thành.
- **Cần kiểm chứng tiếp theo:** chưa có bằng chứng chạy `alembic upgrade head`/`check` trên PostgreSQL 16 thật và chưa chạy lại toàn bộ regression suite (>1100 test) sau đợt thay đổi này.

### Checklist nghiệm thu Infrastructure

*(Tách trạng thái implementation khỏi runtime verification và bước tích hợp PR):*

- [x] Cấu hình PostgreSQL an toàn, đồng bộ `db`/`backend` (implementation hoàn tất; runtime xác nhận ngoài sandbox).
- [x] Backend Docker image tối ưu layer, `.dockerignore`, sửa cấu hình Docker và chạy non-root `appuser` (implementation hoàn tất).
- [x] Docker Compose orchestration: backend healthcheck, `frontend` chờ `backend` healthy, hotfix `package-lock.json` (implementation hoàn tất).
- [x] Endpoints `GET /health` (liveness) và `GET /ready` (database readiness) (implementation hoàn tất).
- [x] Cấu hình `POSTGRES_CONNECT_TIMEOUT` kèm tương thích SQLite (implementation và unit tests hoàn tất).
- [x] Automated Infrastructure tests (`test_config`, `test_readiness`, `test_database_timeout`, `test_postgresql_connection`, `test_postgresql_readiness`) (implementation hoàn tất; phần `TestClient`/PostgreSQL thật cần xác nhận ngoài sandbox).
- [x] Docker smoke tests (`scripts/smoke_backend_image.sh`, `scripts/smoke_compose.sh`) (implementation hoàn tất; runtime cần xác nhận trên Docker Desktop).
- [x] Makefile developer tooling và safety guards (implementation hoàn tất; chạy thực tế `make` cần xác nhận ngoài sandbox).
- [x] Tài liệu cài đặt, cấu hình và kiểm thử (`.env.example`, `HUONG_DAN_CAI_DAT.md`, `src/backend/README.md`, `TIEN_DO_TRIEN_KHAI.md`) (đã đồng bộ và xác minh tĩnh).
- [ ] Đồng bộ nhánh cá nhân với `origin/nhom14-65httt` mới nhất trước khi mở Pull Request.
- [ ] Mở Pull Request, review và merge vào nhánh tích hợp `nhom14-65httt`.

### Định hướng giai đoạn tiếp theo

Các hạng mục sau cần được audit trên source tree hiện tại để xác định đúng phần còn thiếu (không xây dựng lại các module đã tồn tại):

- Rà soát Backend Core và các SQLAlchemy models hiện có.
- Kiểm chứng Alembic migration `001` (`upgrade head`, `current`, `check`) trên PostgreSQL 16 thật.
- Đối chiếu schema PostgreSQL thực tế với [ERD](ERD.md) và [từ điển dữ liệu](TU_DIEN_DU_LIEU.md).
- Rà soát transaction, foreign keys, constraints và indexes cho các luồng nghiệp vụ trọng yếu.
- Kiểm thử tích hợp nghiệp vụ Auth, Authorization và Orders (bao gồm cạnh tranh/khóa hàng trên PostgreSQL).
- Phối hợp tích hợp AI, seed/ViFoodRec và ETL/BI với các thành viên phụ trách.


## Tổng kết đợt hoàn thiện Backend Core & Database – Commit 26–34

Mục này tổng hợp kết quả đợt hoàn thiện Backend Core & Database (Commit 26–34 trên nhánh `Dinh-Van-Manh`, sau khi PR #16 của giai đoạn Infrastructure đã được merge vào `nhom14-65httt`). Các mốc lịch sử Infrastructure và F.5–F.12 phía trên được giữ nguyên phản ánh trạng thái tại từng thời điểm ghi nhận.

### Truy vết commit Backend Core & Database (Commit 26–34)

| Commit | Hash | Nội dung triển khai |
| :--- | :--- | :--- |
| Commit 26 | `6d552b1` | `fix(nhom14-65httt): ap dung connect timeout va dong engine trong alembic env` |
| Commit 27 | `afcbc5a` | `feat(nhom14-65httt): xay dung fixture co lap database kiem thu postgres` |
| Commit 28 | `92bbfd5` | `feat(nhom14-65httt): bo sung kiem thu alembic migration tren postgres thuc te` |
| Commit 29 | `7766e0d` | `feat(nhom14-65httt): bo sung kiem thu rang buoc du lieu tren postgres thuc te` |
| Commit 30 | `4c2d347` | `feat(nhom14-65httt): bo sung kiem thu idempotency va dat hang dong thoi tren postgres` |
| Commit 31 | `fb1d136` | `feat(nhom14-65httt): bo sung kiem thu chuyen trang thai don hang dong thoi tren postgres` |
| Commit 32 | `49cd29a` | `feat(nhom14-65httt): bo sung kiem thu danh gia va khau vi dong thoi tren postgres` |
| Commit 33 | `9284217` | `feat(nhom14-65httt): bo sung kiem thu tracking transaction va concurrency tren postgres` |
| Commit 34 | *(pending)* | `docs(nhom14-65httt): tong hop nghiem thu backend core va kiem thu postgres` |

### Bằng chứng kiểm thử lịch sử (Commit 26–33)

*(Các kết quả dưới đây là lịch sử nghiệm thu từng commit do Agent và developer xác nhận, tách biệt với các kiểm tra dry-run/collection/consistency thực hiện tại Commit 34 — không tính gộp các lần chạy lặp thành test mới):*

| Commit | Phạm vi | Kết quả xác minh lịch sử | Nguồn bằng chứng |
| :--- | :--- | :--- | :--- |
| Commit 26 | `alembic/env.py` + `tests/test_migrations.py` | 30 passed (connect timeout + explicit `engine.dispose()`) | Agent trực tiếp chạy trong sandbox |
| Commit 27 | `postgres_test_support.py`, `test_postgres_test_support.py`, `test_postgresql_fixture.py` | 80 safety unit tests passed (Agent); 30 existing migration tests regression (không tính test mới); 2 PostgreSQL 16 fixture runtime tests passed (sau sửa Docker bridge identity guard) | Agent (unit/Ruff) + Developer xác nhận runtime |
| Commit 28 | `conftest.py` (`postgres_migrated_db`), `test_postgresql_migrations.py` | 8 PostgreSQL 16 migration runtime tests passed (`upgrade`, reflection 15 bảng, `alembic check`, drift, ORM types, repeated upgrade, `downgrade`/`upgrade` round-trip, isolation) | Developer xác nhận runtime |
| Commit 29 | `test_postgresql_constraints.py` | 9 PostgreSQL 16 constraint runtime tests passed (tập hợp đại diện PK/UNIQUE, single & 3 composite FK, CHECK trọng yếu, NOT NULL, RESTRICT, 2 CASCADE, rollback) | Developer xác nhận runtime |
| Commit 30 | `test_postgresql_order_idempotency.py` | Lần đầu 4 passed / 1 failed do test harness `NullPool` đổi physical connection/PID; sau khi sửa sang explicit `Connection` + `Session(bind=conn)`, 5 PostgreSQL 16 order idempotency/concurrency tests passed | Developer xác nhận runtime sau bản sửa |
| Commit 31 | `test_postgresql_order_transitions.py` | 8 PostgreSQL 16 order state transition concurrency tests passed (cancel/confirm, confirm/reject, duplicate confirm, compatible transitions, stale ORM refresh, atomic rollback) | Developer xác nhận runtime |
| Commit 32 | `test_postgresql_reviews_concurrency.py` (5) & `test_postgresql_preferences_concurrency.py` (4) | `9 passed, 1 warning in 205.41s`, exit code `0` (PASS ngay lần đầu) | Agent trực tiếp chạy qua official command approval |
| Commit 33 | `test_postgresql_tracking_concurrency.py` (10) | `10 passed, 1 warning in 244.15s`, exit code `0` (PASS ngay lần đầu) | Agent trực tiếp chạy qua official command approval |

### Phạm vi nghiệm thu Backend Core & Database

- **Alembic & DB isolation:** đồng bộ `build_connect_args` và `engine.dispose()` trong `alembic/env.py`; fixture `postgres_test_db` và `postgres_migrated_db` với safety guard local/Docker Compose, OID ownership tracking và cleanup an toàn.
- **Migration & Schema consistency:** kiểm chứng `upgrade head`, reflection 15 bảng OLTP, `alembic check` (gồm `migration_support.compare_server_default` cho JSON defaults), phát hiện drift cố ý, ORM types (`BIGINT`, `UUID`, `TIMESTAMPTZ`, `JSON`), repeated upgrade và `downgrade base` → `upgrade head`.
- **Constraint enforcement:** kiểm chứng đại diện PK/UNIQUE (`23505`), single FK & đủ 3 composite FK (`23503`), CHECK trọng yếu (`23514`), NOT NULL (`23502`), `ON DELETE RESTRICT`, đủ 2 `ON DELETE CASCADE` và rollback/phục hồi kết nối.
- **Transaction & Concurrency (tầng service):** Order idempotency & concurrent creation (gồm `23505` recovery & atomic rollback), Order state transitions (`FOR UPDATE`, `populate_existing=True` refresh, atomic rollback), Reviews concurrency (duplicate, multi-item, review vs completion, rollback), Preferences concurrency (first-time creation, full replacement, cross-user isolation, rollback), Tracking concurrency (identical-batch `23505` recovery, conflict, cross-customer isolation, partial-overlap rollback, impression/click contention, `displayed_at` consistency, atomic batch & `displayed_at` rollback).

### Trạng thái Audit Findings (TASK 2.1)

| Finding | Nội dung | Trạng thái | Ghi chú |
| :--- | :--- | :--- | :--- |
| `F-01` | Thiếu kiểm chứng Alembic migration trên PostgreSQL thật | **RESOLVED** | Đã xử lý trong phạm vi 8 migration tests + 9 constraint tests (Commit 28–29) |
| `F-02` | `alembic/env.py` chưa dùng `build_connect_args` và chưa `engine.dispose()` | **RESOLVED** | Đã xử lý tại Commit 26 (`6d552b1`) |
| `F-03` | Thiếu kiểm chứng transaction & concurrency trên PostgreSQL thật | **RESOLVED (phạm vi chính)** | Đã kiểm chứng Orders, Reviews, Preferences, Tracking tại Commit 30–33; còn residual limitations bên dưới (không tuyên bố toàn hệ thống deadlock-free) |
| `F-04` | `API_CONTRACT.md` thiếu đặc tả `GET /ready` | **RESOLVED** | Đã bổ sung `/health` và `/ready` vào [API contract](API_CONTRACT.md#liveness-và-readiness-không-dùng-prefix-apiv1) tại Commit 34 |
| `F-05` | Tiềm ẩn index dư thừa (`ix_order_items_order_id`, `ix_recommendation_impressions_request_id`, `ix_reviews_order_id`) | **DEFERRED** | Chưa xóa khi chưa có query plan / performance evidence |
| `F-06` | `auth/service.py` xử lý rollback cho `SQLAlchemyError` tổng quát khi đăng ký | **DEFERRED TO AUTH PHASE** | Review transaction lifecycle trong giai đoạn Auth; chưa kết luận production defect |
| `F-07` | Chưa có global `statement_timeout` production và chuẩn hóa migration template | **TECHNICAL DEBT / DEFERRED** | Không thay đổi cấu hình production trong đợt này |

### Tracking lock-order inversion (đã xử lý)

- Phát hiện ban đầu từ Commit 33: các dòng `RecommendationImpression` từng được khóa theo thứ tự event trong batch, có thể gây lock-order inversion khi hai batch gửi cùng impression theo thứ tự ngược nhau.
- Đã sửa bằng cách khóa tập impression hợp lệ theo `(request_id, menu_item_id)` ổn định, đồng thời giữ nguyên thứ tự xử lý event. Kiểm thử API xác nhận truy vấn khóa có thứ tự ổn định và click đứng trước impression vẫn bị từ chối, rollback nguyên batch.
- Chưa có PostgreSQL runtime reproducer xác nhận `SQLSTATE 40P01` trước khi sửa; kiểm thử mới trên SQLite không thay thế bằng chứng deadlock-free tổng quát. Cần chạy regression PostgreSQL trước khi kết luận về hành vi cạnh tranh thực tế.

### Giới hạn còn tồn tại

- Chưa chạy full PostgreSQL regression cho toàn bộ >1.100 backend tests (HTTP `TestClient` tests hiện vẫn dùng SQLite tạm); chưa kiểm thử full browser E2E trên PostgreSQL thật.
- Chưa chứng minh toàn hệ thống hoàn toàn thread-safe hoặc deadlock-free; chưa có performance/load test evidence.
- Một số nhánh fallback `IntegrityError` bị ngăn bởi `FOR UPDATE` trên PostgreSQL (như duplicate-insert recovery của `create_review`/`save_preference` hoặc `ORDER_STATE_CHANGED` của `transition_order`) chưa được kích hoạt tự nhiên ở runtime PostgreSQL.
- `StarletteDeprecationWarning` (`httpx` / `starlette.testclient`) là cảnh báo dependency có sẵn ngoài phạm vi Backend Core.
- Bằng chứng dọn DB tạm dựa trên fixture teardown không lỗi (`DROP DATABASE` qua OID), không tương đương cuộc kiểm tra độc lập `pg_database` ngoài fixture; chưa có lượt rebuild Docker image mới trong Commit 34.

### Bước tiếp theo

- Mở Pull Request tích hợp nhánh `Dinh-Van-Manh` (Commit 26–34) vào `nhom14-65httt`.
- Chuyển sang giai đoạn review/hardening **Auth & Authorization** (bao gồm `F-06`) và xử lý các hạng mục technical debt còn lại (`F-05`, `F-07`) theo task riêng.


## Tổng kết đợt hoàn thiện Auth & Authorization – Commit 35–39

Mục này tổng hợp kết quả đợt review và hardening **Auth & Authorization** (Commit 35–39 trên nhánh `Dinh-Van-Manh`, sau khi PR #16 Infrastructure và PR #17 Backend Core & Database đã được merge vào `nhom14-65httt`, và sau read-only audit TASK 3.1 tại baseline `c089035`). Các mốc lịch sử phía trên cùng nội dung cập nhật của nhóm (bao gồm bản sửa `Tracking lock-order inversion`) được giữ nguyên. Đợt Commit 35–39 đã được tích hợp vào `nhom14-65httt` qua [PR #26](https://github.com/DucEvil/project-htkdtm/pull/26) (merge commit `b37f68472c5ee2de69e49b2867c6a448cce3a65e`).

### Truy vết commit Auth & Authorization (Commit 35–39)

| Commit | Hash | Nội dung triển khai |
| :--- | :--- | :--- |
| Commit 35 | `4e6589a` | `fix(nhom14-65httt): chuan hoa rollback transaction khi dang ky tai khoan` |
| Commit 36 | `1e571ad` | `feat(nhom14-65httt): bo sung kiem thu dang ky dong thoi tren postgres` |
| Commit 37 | `e648ed6` | `fix(nhom14-65httt): tang cuong kiem tra claim jti cua jwt` |
| Commit 38 | `6bad7ad` | `fix(nhom14-65httt): cap nhat trang thai nguoi dung khi xac thuc va lam moi token` |
| Commit 39 | `b6604c9` *(merged qua PR #26 `b37f684`)* | `docs(nhom14-65httt): tong hop nghiem thu auth va tich hop kiem thu postgres` |

### Bằng chứng kiểm thử lịch sử (Commit 35–38) và xác minh Commit 39

*(Các kết quả Commit 35–38 là bằng chứng nghiệm thu lịch sử tại thời điểm từng commit, tách biệt với các kiểm tra tĩnh/help/dry-run/collection/skip-mode thực hiện tại Commit 39 — không tính gộp collection/skip thành runtime PASS):*

| Commit | Phạm vi | Kết quả xác minh | Môi trường / Nguồn bằng chứng |
| :--- | :--- | :--- | :--- |
| Commit 35 | `app/auth/service.py`, `tests/test_auth.py` | 9 regression cases mới; 93 Auth cases + 15 User Model cases = `108 passed, 1 warning in 22.75s`, exit code `0` | SQLite tạm + synthetic PostgreSQL error metadata (lịch sử Commit 35) |
| Commit 36 | `tests/test_postgresql_auth_registration.py` | 4 real PostgreSQL 16 registration cases = `4 passed, 1 warning in 77.92s`, exit code `0` (`SQLSTATE 23505`, `23514`, `22001`, fixture teardown không lỗi) | PostgreSQL 16 thật, Agent trực tiếp chạy qua official command approval (lịch sử Commit 36) |
| Commit 37 | `app/auth/utils.py`, `tests/test_auth.py` | Red-phase pure-Python xác nhận `jti` rỗng/khoảng trắng được chấp nhận trước fix; sau fix thêm 10 JWT cases, `103 passed, 1 warning in 24.56s`, exit code `0` (access & refresh paths, giữ stateless refresh) | SQLite tạm, Agent trực tiếp chạy qua official command approval (lịch sử Commit 37) |
| Commit 38 | `app/auth/dependencies.py`, `app/auth/service.py`, `tests/test_auth.py` | Thêm 5 stale identity map cases (2 SQLite Sessions độc lập, kiểm chứng cached stale state thực tế); `108 passed, 1 warning in 39.36s`, exit code `0` (1 lượt full regression, không stalled task) | SQLite tạm, Agent trực tiếp chạy qua official command approval (lịch sử Commit 38) |
| Commit 39 | `Makefile`, `API_CONTRACT.md`, `HUONG_DAN_CAI_DAT.md`, `TIEN_DO_TRIEN_KHAI.md`, `src/backend/README.md` | Actual `make help` (30 targets, exit `0`), 9 PostgreSQL dry-runs + 2 `PYTHON=python3.12` dry-runs (exit `0`), collection 11 PostgreSQL modules (`67 tests collected`) & Auth/User Model (`123 tests collected`: 108 + 15), skip-mode (`67 skipped, 1 warning in 0.27s`, exit `0`) | Xác minh tĩnh/Makefile/collection/skip-mode tại Commit 39 (không chạy PostgreSQL runtime hay full regression) |

### Tổng hợp số lượng test cases liên quan Auth

Theo đối chiếu collection hiện tại trên nhánh `Dinh-Van-Manh`:

- `tests/test_auth.py`: **108 cases** (84 original Auth + 9 Registration regression Commit 35 + 10 JWT `jti` regression Commit 37 + 5 Freshness regression Commit 38; latest runtime evidence tại Commit 38).
- `tests/test_user_model.py`: **15 cases** (historical runtime evidence tại Commit 35).
- `tests/test_postgresql_auth_registration.py`: **4 cases** (historical PostgreSQL 16 runtime evidence tại Commit 36).
- **Tổng các nhóm liên quan Auth:** **127 test cases** *(không diễn giải là 127 tests chạy cùng một lần gọi; mỗi nhóm có bằng chứng thực thi riêng theo bảng trên)*.

### Trạng thái Audit Findings (TASK 3.1)

| Finding | Liên kết | Nội dung | Trạng thái | Ghi chú |
| :--- | :--- | :--- | :--- | :--- |
| `AUTH-01` | `F-06` | Registration transaction lifecycle & rollback cho `SQLAlchemyError` | **RESOLVED (trong phạm vi đã kiểm thử)** | Chuẩn hóa rollback, phân loại PostgreSQL `23505`/`uq_users_email`, xác minh bằng cả unit/simulated (Commit 35) và lỗi PostgreSQL thật (Commit 36) |
| `AUTH-02` | — | Thiếu kiểm thử đăng ký đồng thời trên PostgreSQL 16 thật | **RESOLVED** | 4 focused PostgreSQL 16 integration cases (`tests/test_postgresql_auth_registration.py`, Commit 36) và tích hợp `make test-postgres-auth` / `test-postgres-all` (Commit 39) |
| `AUTH-03` | — | Generic HTTP 500 JSON error envelope toàn backend | **DEFERRED** | Thuộc phạm vi exception handler dùng chung toàn backend, không xử lý riêng trong Auth phase |
| `AUTH-04` | — | JWT claim `jti` chấp nhận chuỗi rỗng hoặc chỉ gồm khoảng trắng | **RESOLVED** | Bổ sung kiểm tra `isinstance(token_id, str)` và `token_id.strip()` trong `decode_token()` (Commit 37), giữ tương thích non-UUID `jti` |
| `AUTH-05` | — | ORM `User` identity map freshness trong xác thực và làm mới token | **RESOLVED (hai User lookup paths)** | Bổ sung `populate_existing=True` cho `get_current_user()` và `service.refresh()` (Commit 38); chưa bao phủ mọi service/model khác |
| `AUTH-06` | — | Stateless refresh token (token cũ còn hiệu lực đến hết hạn) | **ARCHITECTURAL LIMITATION** | Giữ nguyên theo API contract; chưa có server-side revocation, denylist hay replay protection |
| `AUTH-07` | — | Browser token storage (`localStorage`/`sessionStorage`) | **ARCHITECTURAL LIMITATION** | Giữ nguyên theo kiến trúc hiện tại; chưa có cơ chế HttpOnly cookie |

### Technical debt bổ sung và đối chiếu hạng mục trước

- **Tiềm ẩn stale identity map ngoài phạm vi Commit 38 (chưa có runtime reproducer trên normal HTTP request, chưa xếp loại confirmed vulnerability):**
  - `require_vendor_owner()` (`app/auth/dependencies.py`) dùng `db.get(RestaurantMembership, user.id)` chưa có `populate_existing=True`.
  - `login()` (`app/auth/service.py`) dùng `db.scalar(select(User).where(...))` chưa gắn `execution_options(populate_existing=True)`.
  - Đề xuất viết focused reproducer trước khi sửa ở đợt sau nếu cần.
- **Technical debt Backend Core được giữ nguyên:** `F-05` (potential redundant indexes), `F-07` (global `statement_timeout` production & chuẩn hóa migration template).
- **Tracking lock-order inversion:** bản sửa production khóa tập `RecommendationImpression` theo `(request_id, menu_item_id)` ổn định đã có trên nền code nhóm; tuy nhiên chưa có PostgreSQL deadlock reproducer (`SQLSTATE 40P01`) hoặc regression runtime PostgreSQL sau bản sửa nên chưa tuyên bố deadlock-free tổng quát.

### Giới hạn còn tồn tại

- Chưa chạy full backend regression hay full browser E2E trên PostgreSQL 16 thật.
- Chưa có kiểm chứng mất kết nối mạng đột ngột (network outage) hoặc kết quả `COMMIT` mơ hồ (ambiguous COMMIT outcome).
- `populate_existing=True` không vượt qua snapshot của transaction isolation và không loại bỏ hoàn toàn authorization check-then-use race.
- Bằng chứng dọn DB tạm dựa trên fixture teardown không lỗi (`DROP DATABASE` qua OID), không tương đương cuộc kiểm tra độc lập `pg_database`.
- `StarletteDeprecationWarning` (`httpx` / `starlette.testclient`) là cảnh báo dependency có sẵn ngoài phạm vi; không có thay đổi production dependencies hay schema/migration trong toàn bộ giai đoạn Auth (Commit 35–39).

### Giai đoạn tiếp theo

- Tạo Pull Request tích hợp nhánh `Dinh-Van-Manh` (Commit 35–39) vào `nhom14-65httt`, review và merge.
- Đồng bộ lại `Dinh-Van-Manh` theo `nhom14-65httt` mới nhất.
- Chuyển sang giai đoạn kiểm toán **Business API & Integration**.

## Hoàn thiện Star Schema, ETL và trang số liệu (05/12/2026)

- Migration `004_bi_star_schema.py` thêm `fact_review` và các dimension `dim_date`, `dim_user` (không có email/họ tên), `dim_restaurant`, `dim_dish`. `fact_order_item` có thêm `line_total`, `order_date_key` (giờ Việt Nam), `is_valid_order`, `is_completed`, `is_rec_attributed`; `fact_rec_impression` có thêm `request_date_key`. `fact_session` được viết lại không dùng `FULL OUTER JOIN` và có thêm `has_add_to_cart`, `has_attributed_order`, `order_count`. Revision `003` được sửa phép so sánh boolean (`= 1` → `= TRUE`) để tạo được view trên PostgreSQL.
- `src/database/bi/` có `reconciliation.sql`, `data_quality_checks.sql`, `kpi_queries.sql`; `run_etl` đọc các file này, in kết quả đối soát/chất lượng/KPI và trả mã thoát 1 khi có lỗi. Quy thuộc Python và cờ của view được kiểm tra chéo (`attribution_consistency`).
- API admin `GET /admin/users`, `GET /admin/data-quality`; frontend `/vendor/stats`, `/admin/users`, `/admin/data-quality`.
- Kiểm thử: `tests/test_etl.py` (18 ca, chạy trên DB migration thật), `tests/test_admin_insights.py` (11 ca), frontend `tests/insightsPages.test.tsx` (6 ca). `run_etl` trên `viviet.db`: ETL PASS.
- ~~Còn lại: dựng `.pbix`, chạy `004` trên PostgreSQL 16.~~ Đã làm ngày 05/12/2026:
  - PostgreSQL 16 (Docker) ở revision `004`;
  - `scripts/seed_bi_sample.py` sinh 30 khách và 100 đơn mô phỏng;
  - `run_etl --include-simulated`: ETL PASS;
  - `Vi_Viet_Dashboard.pbix` 4 trang, KPI khớp `run_etl`.
- Còn lại: chỉnh lại trang 3 khi món có nhãn vùng miền và độ cay đã xác minh; áp dụng slicer *Chế độ dữ liệu* vào file.

## Tổng kết giai đoạn Business API & Integration – Commit 40–50

Mục này tổng hợp kết quả đợt review và hardening **Business API & Integration** (Commit 40–50 trên nhánh `Dinh-Van-Manh`, xuất phát từ baseline tích hợp `b44069f4e6aa3d541dc1d6aaebe548791aa3c8fe` sau khi PR #26 Auth & Authorization `b37f684` và PR #27–31 đã merge vào `nhom14-65httt`). Đợt Commit 40–51 hiện chưa được merge vào `nhom14-65httt`.

### Truy vết commit Business API & Integration (Commit 40–50)

| Commit | Hash | Nội dung | Thành quả chính |
| :--- | :--- | :--- | :--- |
| Commit 40 | `ec7f99b` | Migration compatibility rev `004` | Cập nhật `test_postgresql_migrations.py` khớp head `004`, 15 bảng OLTP, 8 BI views và ẩn danh `dim_user` |
| Commit 41 | `d55dfac` | AI region normalization (`BIZ-01`) | Thêm `app/ai/region_normalizer.py`, đồng bộ từ vựng vùng miền Việt/Anh cho `FeatureEncoder` và `Explainer` |
| Commit 42 | `777711d` | Top-K consistency (`BIZ-03`) | Đồng bộ `MAX_TOP_K = 5` giữa request/response gợi ý và ràng buộc `rank 1..5` của `recommendation_impressions` |
| Commit 43 | `d5b0dbf` | Distance scoring (`BIZ-09`) | Chấm điểm khoảng cách theo `radius_km` thực tế của request qua `compute_distance_score` cho cả `content_v1` và `explore_v1` |
| Commit 44 | `7033db1` | Ingredient filtering (`BIZ-10`) | Lọc nguyên liệu cần tránh fail-closed dựa trên `MenuItemIngredient` + `ingredients_verified=True`, không dùng canonical fallback |
| Commit 45 | `f7edb23` | Popularity scoring (`BIZ-11`) | Tính `order_count` từ đơn `COMPLETED` không mô phỏng và `view_count` từ `CLICK`/`ADD_TO_CART` thật; chỉ truy vấn khi cold-start; lý do zero-history trung tính |
| Commit 46 | `e5556e4` | Review simulated provenance (`BIZ-06`) | `create_review()` kế thừa `bool(order.is_simulated or user.is_simulated)` không cần query thêm, không hồi tố dữ liệu cũ |
| Commit 47 | `079e6fc` | Admin literal search (`BIZ-07`) | `list_users()` chuẩn hóa `strip().lower()`, bỏ `LIKE` khi rỗng/khoảng trắng, dùng `contains(..., autoescape=True)` |
| Commit 48 | `1a1ec2f` | BI error handling (`BIZ-05` phần 1) | Phân loại hẹp `BI_UNAVAILABLE` (HTTP `503` + `Cache-Control: no-store`), rollback tường minh, bảo toàn lỗi chính nếu rollback thất bại |
| Commit 49 | `61bc83d` | Bulk attribution (`BIZ-05` phần 2) | Thêm `bulk_attribution_flags()` (`bisect_right` trên OLTP projection) thay vòng lặp N+1 trong `attribution_consistency()` |
| Commit 50 | `4c52e6b` | PostgreSQL lock-order regression | Bổ sung 5 PostgreSQL 16 tests cho thứ tự khóa `(request_id, menu_item_id)` gồm reverse-order contention và direct NOWAIT `55P03` probes |

### Ma trận xử lý findings (10 nhóm finding trong phạm vi backend đã lập kế hoạch)

*(10 nhóm dưới đây thuộc phạm vi backend Commit 40–50, không phải toàn bộ findings của dự án.)*

| Finding | Nội dung gốc | Commit | Trạng thái | Giới hạn ghi nhận |
| :--- | :--- | :--- | :--- | :--- |
| `BIZ-01` | Lệch từ vựng vùng miền Việt/Anh trong AI encoder/explainer | Commit 41 | **RESOLVED** | Kiểm chứng bằng unit/SQLite runtime |
| `BIZ-02` / `BI-01` | Kiểm thử migration PostgreSQL cũ lệch revision `004` & 8 BI views | Commit 40 | **RESOLVED** | Chưa chạy lại sau Commit 40 |
| `BIZ-03` | `top_k` tối đa 10 vượt ràng buộc `rank BETWEEN 1 AND 5` của tracking | Commit 42 | **RESOLVED** | Kiểm chứng trên SQLite tạm |
| `BIZ-05` | Data Quality thiếu error handling/rollback và N+1 `attribution_consistency` | Commit 48–49 | **RESOLVED** | SQLSTATE PostgreSQL kiểm chứng bằng synthetic metadata; chưa đo latency trên PG thật |
| `BIZ-06` | `create_review()` hardcode `is_simulated=False` | Commit 46 | **RESOLVED** | Chỉ áp dụng review mới, không hồi tố dữ liệu cũ; chưa rerun PG BI KPI |
| `BIZ-07` | Admin user search chưa escape `%`/`_` và tạo `LIKE '%%'` khi blank | Commit 47 | **RESOLVED** | SQLite runtime + PG dialect compilation; `lower()` phụ thuộc collation DB |
| `BIZ-09` | Distance scoring chia cứng `DEFAULT_RADIUS_KM = 5.0` | Commit 43 | **RESOLVED** | Kiểm chứng trên SQLite tạm |
| `BIZ-10` | Lọc nguyên liệu cần tránh dùng canonical fallback / bỏ qua `ingredients_verified` | Commit 44 | **RESOLVED** | Chính sách fail-closed trên cờ quán khai báo, không phải chứng nhận an toàn dị ứng |
| `BIZ-11` | Popularity gộp đơn chưa hoàn tất/mô phỏng và query thừa khi personalized | Commit 45 | **RESOLVED** | Kiểm chứng trên SQLite tạm |
| Tracking lock-order gap | Thiếu kiểm thử PostgreSQL 16 cho thứ tự khóa ổn định `(request_id, menu_item_id)` | Commit 50 | **RESOLVED** | Chứng minh trong các kịch bản kiểm thử; không tuyên bố deadlock-free tuyệt đối hay đã tái hiện `40P01` |

### Bằng chứng kiểm thử lịch sử (Commit 40–50) và ảnh chụp Final Audit (TASK 4.13)

*(Các kết quả dưới đây là bằng chứng runtime lịch sử tại từng commit — tất cả có exit code `0` — tách biệt với kết quả collection-only của TASK 4.13. Không cộng dồn các lần chạy lặp hoặc các suite chồng nhau như `35 + 70 + 111`.)*

- **6 nhóm kiểm thử trọng tâm riêng biệt (tổng 397 historical runtime cases, chạy ở các commit riêng biệt, không phải 1 lần gọi duy nhất):**
  - Commit 40 (`test_postgresql_migrations.py` + nhóm schema PG 16): **20 passed**, `810.37s`.
  - Commit 45 (`test_ai_recommendation.py` + 1 existing tracking smoke test ghi riêng): **163 AI cases** (+ 1 smoke test = `164 passed`), `11.30s`.
  - Commit 46 (`test_reviews_api.py`, `test_reviews_read_api.py`, `test_review_model.py`): **88 passed**, `26.70s`.
  - Commit 47 (`test_admin_insights.py`, tập con trước Commit 48): `35 passed`, `20.14s`.
  - Commit 48 (`test_admin_insights.py`): **70 passed**, `20.17s`.
  - Commit 49 (`test_etl.py` + `test_admin_insights.py`): **41 ETL cases** + 70 Admin cases = `111 passed`, `31.25s`.
  - Commit 50 (`test_postgresql_tracking_concurrency.py`, PostgreSQL 16 thật): **15 passed**, `400.13s`.
- **Đo số câu `SELECT` thực tế cho `attribution_consistency()` (Commit 49, SQLite tạm):**
  - Tập 65 `OrderItem` (60 dòng hợp lệ, 5 dòng hủy/từ chối): giảm từ **62 `SELECT`** xuống **3 `SELECT`** (**giảm 95.2% số câu truy vấn**), số `violations` giữ nguyên (`0`).
  - Tập rỗng hoặc chỉ có đơn hủy/từ chối: **2 `SELECT`** (không truy vấn `interaction_events`).
  - Bộ nhớ `O(N + M)`. Số liệu này đo riêng cho `attribution_consistency()` trên SQLite, không đồng nhất với mức giảm thời gian phản hồi HTTP và chưa đo trên PostgreSQL production/EXPLAIN ANALYZE.
- **Ảnh chụp TASK 4.13 Read-only Final Audit tại HEAD `4c52e6b` (không chạy runtime tests, 0 file chỉnh sửa):**
  - Phạm vi tích lũy `b44069f..4c52e6b`: **21 files changed**, `+4520 / -223`.
  - Kiểm tra tĩnh: `pip check` PASS; `ruff check` và `ruff format --check` trên toàn bộ **20 file `.py`** thay đổi đều PASS.
  - Collection-only (`--collect-only`, không phải runtime PASS): **362** focused non-PG cases, **73** PostgreSQL cases trên 11 modules, **1736** full backend tests.

### Danh mục kiểm thử PostgreSQL 16 (11 modules, 73 cases theo collection tại `4c52e6b`)

*(Diễn tiến: Commit 39 có 67 cases → Commit 40 thêm 1 schema case thành 68 → Commit 50 thêm 5 Tracking cases → TASK 4.13 xác nhận 73 cases collected; không tuyên bố toàn bộ 73 cases vừa chạy cùng lúc tại HEAD `4c52e6b`.)*

| Nhóm kiểm thử | Số cases (collected) | Ghi chú |
| :--- | ---: | :--- |
| Infrastructure (`connection`, `readiness`) | 12 | Đọc trên cấu hình DB ứng dụng |
| Schema (`fixture`, `migrations`, `constraints`) | 20 | Managed temporary DB (Backend Core) |
| Orders (`order_idempotency`, `order_transitions`) | 13 | Managed temporary DB (Backend Core) |
| Reviews (`reviews_concurrency`) | 5 | Managed temporary DB (Backend Core) |
| Preferences (`preferences_concurrency`) | 4 | Managed temporary DB (Backend Core) |
| Tracking (`tracking_concurrency`) | 15 | Managed temporary DB (Backend Core, +5 cases Commit 50) |
| Auth Registration (`auth_registration`) | 4 | Managed temporary DB (Auth) |
| **Tổng Backend Core (8 modules)** | **57** | `make test-postgres-core` |
| **Tổng toàn bộ 11 modules PostgreSQL** | **73** | `make test-postgres-all` |

### Findings còn mở và giới hạn ngoài phạm vi PR backend

*(Lưu ý: báo cáo gốc TASK 4.1 không mở lại trực tiếp trong TASK 4.13; rà soát dựa trên danh sách findings trong prompt và mã nguồn hiện hành. Các mục dưới đây không phải blocker cho scoped backend PR Commit 40–51 nhưng cần xử lý trước nghiệm thu toàn hệ thống ở Phase 5.)*

- **`BIZ-04` / `FE-01` (OPEN – ưu tiên cao cho nghiệm thu toàn hệ thống):** Frontend đã gọi `POST /api/v1/recommendations/` nhưng chưa gửi đầy đủ sự kiện `impression`, `click`, `add_to_cart`, `feedback` về `/api/v1/tracking/events`, khiến `displayed_at`, CTR, attribution và feedback không cập nhật từ phiên người dùng thật.
- **`FE-02`** còn mở tại thời điểm TASK 4.13. Đã hoàn thành tích hợp cả hai API đọc đánh giá vào ngày 15/12/2026.
- **`FE-03` đến `FE-06` (CHƯA ĐÁNH GIÁ ĐẦY ĐỦ trong TASK 4.13):** Chưa tự đánh dấu `RESOLVED`; cần kiểm tra riêng khi nghiệm thu frontend.
- **`BIZ-08` (OPEN – thấp):** `app/vendor/router.py` chuẩn hóa `Content-Type` upload ảnh chưa `.strip()` khoảng trắng trước dấu `;`.
- **`BIZ-12` (OPEN – thấp):** `app/vendor/stats.py` chọn tên món top bằng `func.max(OrderItem.snapshot_name)` thay vì snapshot mới nhất khi quán đổi tên món.
- **`BI-02`, `BI-03`, `BI-04` (CẦN ĐỐI CHIẾU THÊM):** Cần xác minh thêm phạm vi lọc ngày/quán và quan hệ slicer trên Power BI (`BI-02`), đối chiếu chính sách số liệu vận hành OLTP ở `/vendor/stats` với BI KPI (`BI-03`, không tự coi khác biệt chính sách có chủ đích là lỗi), và các giới hạn kiểu dữ liệu/khoảng ngày (`BI-04`, ví dụ `fact_session.is_simulated` kiểu `0/1` vs `BOOLEAN` ở các view khác).
- **Khác (deferred):** Truyền cờ `is_simulated` cho `RecommendationRequest`/`RecommendationImpression`/`InteractionEvent` chưa xử lý toàn diện; các giới hạn kiến trúc Auth/Infra (`AUTH-03`, `AUTH-06`, `AUTH-07`, `F-05`, `F-07`) giữ nguyên.

