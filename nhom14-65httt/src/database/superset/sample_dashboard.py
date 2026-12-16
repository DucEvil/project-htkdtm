"""Dashboard riêng cho 100 đơn mô phỏng đã đối soát với bộ Power BI."""

import json

from dashboard import metric, populate

SLUG = "vi-viet-bi"
TITLE = "Vị Việt · Hiệu quả bán hàng và gợi ý · 100 đơn mô phỏng"
ORDERS = "sample_sales"
RECS = "sample_funnel"
SESSIONS = "fact_session"
REVIEWS = "fact_review"
REJECTIONS = "sample_rejections"

VIRTUAL_DATASETS = {
    ORDERS: """
        SELECT f.*, r.restaurant_name AS "Quán",
          CASE f.status WHEN 'pending' THEN 'Chờ xác nhận'
                        WHEN 'confirmed' THEN 'Đã xác nhận'
                        WHEN 'preparing' THEN 'Đang chuẩn bị'
                        WHEN 'delivering' THEN 'Đang giao'
                        WHEN 'completed' THEN 'Hoàn tất'
                        WHEN 'cancelled' THEN 'Đã hủy'
                        WHEN 'rejected' THEN 'Từ chối' END AS "Trạng thái"
        FROM public.fact_order_item f JOIN public.dim_restaurant r USING (restaurant_id)
        WHERE f.is_simulated
    """,
    RECS: """
        SELECT i.fact_id, i.displayed_at, i.was_clicked, i.was_added_to_cart, i.algorithm_version,
               d.region AS "Vùng miền",
               CASE d.spice_level WHEN 0 THEN 'Không cay' WHEN 1 THEN 'Ít cay'
                                  WHEN 2 THEN 'Cay vừa' WHEN 3 THEN 'Rất cay' END AS "Độ cay",
               a.order_id
        FROM public.fact_rec_impression i
        JOIN public.dim_dish d ON d.menu_item_id = i.menu_item_id
        LEFT JOIN public.fact_order_item a ON a.attributed_impression_id = i.fact_id
            AND a.is_simulated AND a.is_rec_attributed = 1
        WHERE i.displayed_at IS NOT NULL AND i.is_simulated
    """,
}

TIME_COLUMNS = {
    ORDERS: "created_at",
    RECS: "displayed_at",
    REVIEWS: "created_at",
    SESSIONS: "session_started_at",
    REJECTIONS: "created_at",
}
REVENUE = "COALESCE(SUM(line_total) FILTER (WHERE is_completed = 1), 0)"
COMPLETED = "COUNT(DISTINCT order_id) FILTER (WHERE is_completed = 1)"
ENDED = "COUNT(DISTINCT order_id) FILTER (WHERE status IN ('completed','rejected','cancelled'))"
ELIGIBLE = "COUNT(DISTINCT order_id) FILTER (WHERE is_completion_eligible = 1)"
ATTRIBUTED = "SUM(CASE WHEN is_completed = 1 AND is_rec_attributed = 1 THEN line_total ELSE 0 END)"
DISPLAYS = "COUNT(DISTINCT fact_id)"
CLICKS = "COUNT(DISTINCT CASE WHEN was_clicked = 1 THEN fact_id END)"
CARTS = "COUNT(DISTINCT CASE WHEN was_added_to_cart = 1 THEN fact_id END)"
FUNNEL = (
    ("Hiển thị", DISPLAYS),
    ("Nhấp", CLICKS),
    ("Thêm giỏ", CARTS),
    ("Đơn từ gợi ý", "COUNT(DISTINCT order_id)"),
)

# (tên hiển thị, nguồn, công thức, định dạng D3)
CARDS = (
    ("Doanh thu hoàn tất (đ)", ORDERS, REVENUE, ",.0f"),
    ("Giá trị đơn trung bình (đ)", ORDERS, f"1.0*{REVENUE}/NULLIF({COMPLETED},0)", ",.2f"),
    ("Điểm đánh giá trên 5", REVIEWS, "AVG(rating) FILTER (WHERE is_simulated)", ".2f"),
    ("Hoàn tất trên đơn đã kết thúc", ORDERS, f"1.0*{COMPLETED}/NULLIF({ENDED},0)", ".2%"),
    ("Tỷ lệ hoàn tất chung", ORDERS, f"1.0*{COMPLETED}/NULLIF({ELIGIBLE},0)", ".2%"),
    ("Doanh thu từ gợi ý", ORDERS, f"1.0*{ATTRIBUTED}/NULLIF({REVENUE},0)", ".2%"),
    ("Tỷ lệ nhấp gợi ý", RECS, f"1.0*{CLICKS}/NULLIF({DISPLAYS},0)", ".2%"),
    ("Tỷ lệ thêm giỏ từ gợi ý", RECS, f"1.0*{CARTS}/NULLIF({DISPLAYS},0)", ".2%"),
    (
        "Phiên đặt món từ gợi ý",
        SESSIONS,
        "AVG(has_attributed_order) FILTER (WHERE is_simulated = 1 "
        "AND has_rec_impression = 1 AND is_observation_complete = 1)",
        ".2%",
    ),
)


def charts(datasets):
    for title, name, expression, fmt in CARDS:
        yield (
            title,
            datasets[name],
            "big_number_total",
            {
                "metric": metric(title, expression),
                "y_axis_format": fmt,
                "granularity_sqla": TIME_COLUMNS[name],
            },
        )
    for title, name, group in (
        ("Đơn theo trạng thái", ORDERS, "Trạng thái"),
        ("Lý do quán từ chối đơn", REJECTIONS, "reason"),
    ):
        yield (
            title,
            datasets[name],
            "pie",
            {
                "groupby": [group],
                "metric": metric("Số đơn", "COUNT(DISTINCT order_id)"),
                "granularity_sqla": TIME_COLUMNS[name],
                "donut": True,
                "show_labels": True,
                "label_type": "key_value",
                "show_legend": True,
                "legendOrientation": "bottom",
            },
        )
    for title, name, groups, measures in (
        (
            "Từ hiển thị đến đặt món theo khẩu vị",
            RECS,
            ["Vùng miền", "Độ cay"],
            FUNNEL,
        ),
        (
            "Kết quả kinh doanh theo quán",
            ORDERS,
            ["Quán"],
            [
                ("Đơn", "COUNT(DISTINCT order_id)"),
                ("Hoàn tất", COMPLETED),
                ("Doanh thu (đ)", REVENUE),
            ],
        ),
    ):
        yield (
            title,
            datasets[name],
            "table",
            {
                "groupby": groups,
                "metrics": [metric(label, sql) for label, sql in measures],
                "granularity_sqla": TIME_COLUMNS[name],
                "query_mode": "aggregate",
                "order_desc": True,
                "show_cell_bars": True,
                "page_length": 10,
            },
        )


def create_sample_dashboard(session, datasets, admin):
    from superset.models.dashboard import Dashboard

    board = session.query(Dashboard).filter_by(slug=SLUG).first()
    if board is not None:
        # Đồng bộ biểu thức tính trên đúng biểu đồ mẫu, giữ vị trí và bộ lọc đã chỉnh.
        definitions = {(title, ds.id): params for title, ds, _, params in charts(datasets)}
        for chart in board.slices:
            spec = definitions.get((chart.slice_name, chart.datasource_id))
            if spec is None:
                continue
            params = json.loads(chart.params)
            for key in ("metric", "metrics", "page_length"):
                if key in spec:
                    params[key] = spec[key]
            chart.params = json.dumps(params)
        return
    board = Dashboard(slug=SLUG, published=True, owners=[admin], created_by=admin, changed_by=admin)
    session.add(board)
    populate(session, board, datasets, admin, title=TITLE, definitions=charts, columns=3)
    metadata = json.loads(board.json_metadata)
    metadata["native_filter_configuration"] = [
        {
            "id": "NATIVE_FILTER-VIVIET-BI-TIME",
            "name": "Khoảng thời gian",
            "description": "Theo ngày tạo đơn, hiển thị gợi ý, bắt đầu phiên hoặc đánh giá.",
            "filterType": "filter_time",
            "type": "NATIVE_FILTER",
            "targets": [
                {"datasetId": datasets[name].id, "column": {"name": column}}
                for name, column in TIME_COLUMNS.items()
            ],
            "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
            "controlValues": {},
            "cascadeParentIds": [],
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "chartsInScope": [chart.id for chart in board.slices],
            "tabsInScope": [],
        }
    ]
    board.json_metadata = json.dumps(metadata)
