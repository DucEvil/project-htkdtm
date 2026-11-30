# Quy trình trích xuất và chuẩn hóa dữ liệu từ ViFoodRec – Vị Việt

> **Người phụ trách:** Nguyễn Mạnh Đức (2351106511) – Nhóm 14, 65HTTT  
> **Thư mục:** `src/database/vifoodrec/`  
> **Dự án:** Vị Việt – Website đặt món trực tuyến tích hợp trí tuệ nhân tạo gợi ý ẩm thực Việt Nam  
> **Học phần:** Hệ thống kinh doanh thông minh (TS. Đỗ Oanh Cường)

---

## 1. Mục tiêu và nguồn tham chiếu

Thư mục này quản lý quy trình kỹ thuật, các nguyên tắc làm sạch và bảng ánh xạ truy xuất nguồn gốc (provenance mapping) từ dataset **ViFoodRec** sang danh mục món chuẩn (`CanonicalDish`) của hệ thống Vị Việt.

- **Nguồn gốc dataset:** [GitHub - QuocAn55/A-New-Dataset-and-Empirical-Evaluation-for-Vietnamese-Food-Recommendation-System](https://github.com/QuocAn55/A-New-Dataset-and-Empirical-Evaluation-for-Vietnamese-Food-Recommendation-System)
- **Công bố khoa học:** PACLIC 2024 ([ACL Anthology](https://aclanthology.org/2024.paclic-1.4/))
- **Cam kết commit nguồn:** `126caa3a8b58708a09b2b2e119ff4923b6f06d82` (11/11/2026)
- **Tệp đầu vào chính:** `Data/Clean Dataset/foods.csv`

---

## 2. Quy trình làm sạch và chuẩn hóa dữ liệu (ETL & Cleansing)

Dữ liệu nguyên bản từ ViFoodRec chứa nhiều biến thể tên gọi theo phương ngữ và chưa có các nhãn đặc trưng có cấu trúc phục vụ lọc nghiệp vụ/khẩu vị. Nhóm thực hiện quy trình 4 bước chuẩn hóa:

```
┌─────────────────────────┐
│ ViFoodRec: foods.csv    │ (Món ăn thô & mô tả tự do)
└────────────┬────────────┘
             │
             ▼ 1. Lọc trùng & Hợp nhất biến thể tên gọi
┌─────────────────────────┐
│ Danh mục 100 món chuẩn  │ (Phân bổ: 35 Bắc, 30 Trung, 35 Nam)
└────────────┬────────────┘
             │
             ▼ 2. Bổ sung nhãn đặc trưng có cấu trúc
┌─────────────────────────┐
│ Gán nhãn nghiệp vụ      │ (Vùng miền, mức cay 0-3, bữa ăn, dị nguyên)
└────────────┬────────────┘
             │
             ▼ 3. Lưu vết nguồn gốc (Provenance Mapping)
┌─────────────────────────┐
│ mapping.json            │ (Ánh xạ 1-1 giữa ViFoodRec ID và CanonicalDish ID)
└────────────┬────────────┘
             │
             ▼ 4. Xuất bản seed
┌─────────────────────────┐
│ canonical_dishes.json   │ (Dùng nạp vào CSDL PostgreSQL qua migration/seed)
└─────────────────────────┘
```

### 2.1. Hợp nhất biến thể tên món
- Các món có tên gọi khác nhau theo địa phương nhưng cùng bản chất được quy về một định danh chuẩn `CanonicalDish`.
- *Ví dụ:* "Phở Bò Hà Nội", "Phở Tái Bò" quy về `Phở bò tái` (`CANON_001`).

### 2.2. Bổ sung nhãn đặc trưng có cấu trúc
ViFoodRec nguyên bản chỉ có văn bản mô tả và nguyên liệu dạng text thô. Hệ thống Vị Việt bổ sung các nhãn trường bắt buộc:
- `region`: `north` (Miền Bắc), `central` (Miền Trung), `south` (Miền Nam).
- `spiciness_level`: Thang đo số nguyên từ `0` (Không cay) đến `3` (Rất cay).
- `dietary`: `all`, `vegetarian`, `vegan`, `gluten_free`.
- `meal_times`: Khung bữa ăn phù hợp (`breakfast`, `lunch`, `dinner`, `snack`).
- `allergens`: Danh mục dị nguyên chứa trong món (`peanut`, `seafood`, `beef`, `pork`, `egg`, `dairy`, `gluten`) phục vụ bộ lọc an toàn của AI.

---

## 3. Ranh giới sử dụng và Tính độc lập học thuật

> [!IMPORTANT]
> **Quy định ranh giới dữ liệu ViFoodRec:**
> 1. **Chỉ sử dụng đặc trưng món ăn:** ViFoodRec chỉ đóng vai trò cung cấp tri thức đặc trưng ẩm thực cho bảng `CanonicalDish`.
> 2. **Không dùng ratings giả lập đơn hàng:** Dữ liệu đánh giá người dùng (ratings.csv) trong ViFoodRec **tuyệt đối không được chuyển thành tài khoản hay đơn hàng thực tế** trên hệ thống Vị Việt.
> 3. **Phân biệt món bán thực tế (`MenuItem`):** Món bán tại quán là thực thể độc lập (`MenuItem`), có giá bán thực tế, thuộc về quán cụ thể (`Restaurant`) và chỉ kế thừa đặc trưng phân loại từ món chuẩn (`CanonicalDish`).

---

## 4. Cấu trúc tệp `mapping.json`

Tệp `mapping.json` lưu trữ danh mục đối soát gồm:
- `canonical_dish_id`: Mã định danh trong hệ thống Vị Việt (`CANON_001` - `CANON_100`).
- `canonical_dish_name`: Tên món chuẩn hóa tiếng Việt.
- `vifoodrec_id`: Mã định danh món trong dataset ViFoodRec.
- `vifoodrec_original_name`: Tên gốc ghi nhận trong file csv ViFoodRec.
- `region`: Phân vùng ẩm thực chuẩn.
- `enriched_labels`: Danh sách nhãn nghiệp vụ bổ sung (mức cay, dị nguyên, bữa ăn).
