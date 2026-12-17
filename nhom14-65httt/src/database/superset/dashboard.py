"""Bố cục và chỉ tiêu của dashboard Vị Việt."""

import json

SLUG = "vi-viet"
TITLE = "Vị Việt · Tổng quan quán và đơn hàng"
CATALOG = "viviet_catalog"
ORDER_CHARTS = ("Đơn hợp lệ · Thực tế", "Doanh thu (đ) · Thực tế")
CATALOG_CHARTS = ("Khoảng giá · Gồm mô phỏng", "Thực đơn theo quán · Gồm mô phỏng")
FILTER_ID_RESTAURANT = "NATIVE_FILTER-VIVIET-RESTAURANT"
FILTER_ID_TIME = "NATIVE_FILTER-VIVIET-TIME"
FILTER_ID_PRICE_BAND = "NATIVE_FILTER-VIVIET-PRICE-BAND"
CATALOG_SQL = """
SELECT r.restaurant_id, r.restaurant_name AS "Quán", d.menu_item_id, d.current_price,
       CASE WHEN d.current_price < 30000 THEN 'Dưới 30.000 đ'
            WHEN d.current_price < 50000 THEN '30.000 – dưới 50.000 đ'
            WHEN d.current_price < 70000 THEN '50.000 – dưới 70.000 đ'
            WHEN d.current_price < 100000 THEN '70.000 – dưới 100.000 đ'
            ELSE 'Từ 100.000 đ' END AS price_band
FROM public.dim_dish d JOIN public.dim_restaurant r USING (restaurant_id)
"""

# Phần "Phân tích chi tiết": chỉ dùng dữ liệu thực tế (bỏ bản ghi mô phỏng).
# Mọi tập dữ liệu ảo đều có restaurant_id và created_at để dùng chung bộ lọc quán/thời gian.
SALES = "viviet_sales"
RECS = "viviet_recs"
REVIEWS = "viviet_reviews"
SALES_SQL = """
SELECT f.fact_id, f.order_id, f.restaurant_id, r.restaurant_name AS "Quán", f.created_at,
       f.quantity, f.line_total, f.is_valid_order, f.is_completed, f.is_completion_eligible,
       f.is_rec_attributed, f.snapshot_name AS "Món",
       COALESCE(d.region, 'Chưa xác minh') AS "Vùng miền",
       CASE f.status WHEN 'pending' THEN 'Chờ xác nhận'
                     WHEN 'confirmed' THEN 'Đã xác nhận'
                     WHEN 'preparing' THEN 'Đang chuẩn bị'
                     WHEN 'delivering' THEN 'Đang giao'
                     WHEN 'completed' THEN 'Hoàn tất'
                     WHEN 'cancelled' THEN 'Đã hủy'
                     WHEN 'rejected' THEN 'Từ chối'
                     ELSE f.status END AS "Trạng thái",
       LPAD(EXTRACT(HOUR FROM f.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::int::text, 2, '0')
           || 'h' AS "Giờ",
       CASE EXTRACT(ISODOW FROM f.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::int
            WHEN 1 THEN '1. Thứ Hai' WHEN 2 THEN '2. Thứ Ba' WHEN 3 THEN '3. Thứ Tư'
            WHEN 4 THEN '4. Thứ Năm' WHEN 5 THEN '5. Thứ Sáu' WHEN 6 THEN '6. Thứ Bảy'
            ELSE '7. Chủ nhật' END AS "Thứ"
FROM public.fact_order_item f
JOIN public.dim_restaurant r ON r.restaurant_id = f.restaurant_id
LEFT JOIN public.dim_dish d ON d.menu_item_id = f.menu_item_id
WHERE NOT f.is_simulated
"""
RECS_SQL = """
SELECT i.fact_id, i.displayed_at AS created_at, d.restaurant_id, i.was_clicked,
       i.was_added_to_cart, i.algorithm_version AS "Thuật toán",
       COALESCE(d.region, 'Chưa xác minh') AS "Vùng miền", a.order_id
FROM public.fact_rec_impression i
JOIN public.dim_dish d ON d.menu_item_id = i.menu_item_id
LEFT JOIN (
    SELECT DISTINCT attributed_impression_id, order_id FROM public.fact_order_item
    WHERE NOT is_simulated AND is_rec_attributed = 1
) a ON a.attributed_impression_id = i.fact_id
WHERE i.displayed_at IS NOT NULL AND NOT i.is_simulated
"""
REVIEWS_SQL = """
SELECT v.fact_id, v.order_id, v.restaurant_id, r.restaurant_name AS "Quán", v.rating,
       v.created_at
FROM public.fact_review v
JOIN public.dim_restaurant r ON r.restaurant_id = v.restaurant_id
WHERE NOT v.is_simulated
"""
# Khía cạnh được nhắc trong nhận xét, gồm cả dữ liệu mô phỏng dùng để trình bày.
ASPECTS = "viviet_review_aspects"
ASPECTS_SQL = """
SELECT v.review_id, v.restaurant_id, r.restaurant_name AS "Quán", v.created_at, v.sentiment,
       CASE v.aspect WHEN 'taste' THEN 'Hương vị'
                     WHEN 'portion' THEN 'Khẩu phần'
                     WHEN 'packaging' THEN 'Đóng gói'
                     WHEN 'delivery' THEN 'Giao hàng'
                     WHEN 'price' THEN 'Giá cả'
                     ELSE v.aspect END AS "Khía cạnh",
       CASE v.sentiment WHEN 'positive' THEN 'Khen'
                        WHEN 'negative' THEN 'Chê'
                        ELSE 'Trung tính' END AS "Cảm xúc"
FROM public.fact_review_aspect v
JOIN public.dim_restaurant r ON r.restaurant_id = v.restaurant_id
"""
VIRTUAL = {
    CATALOG: CATALOG_SQL,
    SALES: SALES_SQL,
    RECS: RECS_SQL,
    REVIEWS: REVIEWS_SQL,
    ASPECTS: ASPECTS_SQL,
}
TIME_DATASETS = (SALES, RECS, REVIEWS, ASPECTS)

REVENUE = "COALESCE(SUM(line_total) FILTER (WHERE is_completed = 1), 0)"
VALID = "COUNT(DISTINCT order_id) FILTER (WHERE is_valid_order = 1)"
COMPLETED = "COUNT(DISTINCT order_id) FILTER (WHERE is_completed = 1)"
ELIGIBLE = "COUNT(DISTINCT order_id) FILTER (WHERE is_completion_eligible = 1)"
DISPLAYS = "COUNT(DISTINCT fact_id)"
CLICKS = "COUNT(DISTINCT fact_id) FILTER (WHERE was_clicked = 1)"
CARTS = "COUNT(DISTINCT fact_id) FILTER (WHERE was_added_to_cart = 1)"
PRAISE = "COUNT(*) FILTER (WHERE sentiment = 'positive')"
COMPLAINT = "COUNT(*) FILTER (WHERE sentiment = 'negative')"
INSIGHT_HEADER = "HEADER-INSIGHT"
INSIGHT_TITLE = "Phân tích chi tiết · Thực tế"


def metric(label, expression):
    return {
        "expressionType": "SQL",
        "sqlExpression": expression,
        "label": label,
        "hasCustomLabel": True,
        "optionName": f"metric_{label}",
    }


def charts(datasets):
    """Hàng đầu có bốn thẻ số. Hàng sau chia danh mục theo giá và theo quán."""
    orders = "fact_order_item"
    cards = [
        ("Quán · Gồm mô phỏng", "dim_restaurant", "COUNT(*)"),
        ("Món bán · Gồm mô phỏng", "dim_dish", "COUNT(*)"),
        (
            "Đơn hợp lệ · Thực tế",
            orders,
            "COUNT(DISTINCT CASE WHEN NOT is_simulated AND is_valid_order = 1 THEN order_id END)",
        ),
        (
            "Doanh thu (đ) · Thực tế",
            orders,
            "COALESCE(SUM(line_total) FILTER (WHERE NOT is_simulated AND is_completed = 1), 0)",
        ),
    ]
    for label, view, expression in cards:
        yield (
            label,
            datasets[view],
            "big_number_total",
            {
                "metric": metric(label, expression),
                "y_axis_format": ",.0f",
            },
        )
    yield (
        "Khoảng giá · Gồm mô phỏng",
        datasets[CATALOG],
        "pie",
        {
            "groupby": ["price_band"],
            "metric": metric("Số món", "COUNT(*)"),
            "donut": True,
            "show_labels": True,
            "show_legend": True,
            "label_type": "key_percent",
            "legendOrientation": "bottom",
        },
    )
    yield (
        "Thực đơn theo quán · Gồm mô phỏng",
        datasets[CATALOG],
        "table",
        {
            "groupby": ["Quán"],
            "metrics": [
                metric("Số món", "COUNT(*)"),
                metric("Giá TB (đ)", "ROUND(AVG(current_price))"),
            ],
            "query_mode": "aggregate",
            "order_desc": True,
            "show_cell_bars": True,
            "page_length": 10,
        },
    )


def _bars(x_axis, label, expression, *, sort_by_axis=True, fmt=",.0f"):
    return {
        "x_axis": x_axis,
        "metrics": [metric(label, expression)],
        "groupby": [],
        "x_axis_sort": x_axis if sort_by_axis else label,
        "x_axis_sort_asc": sort_by_axis,
        "y_axis_format": fmt,
        "show_legend": False,
        "show_value": True,
        "rich_tooltip": True,
    }


def _table(groups, measures, sort_label, page_length=10):
    metrics = [metric(label, sql) for label, sql in measures]
    return {
        "groupby": groups,
        "metrics": metrics,
        "timeseries_limit_metric": next(m for m in metrics if m["label"] == sort_label),
        "query_mode": "aggregate",
        "order_desc": True,
        "show_cell_bars": True,
        "page_length": page_length,
    }


def _pie(group, label, expression):
    return {
        "groupby": [group],
        "metric": metric(label, expression),
        "donut": True,
        "show_labels": True,
        "show_legend": True,
        "label_type": "key_percent",
        "legendOrientation": "bottom",
        "number_format": ",.0f",
    }


def _daily(label, expression, kind):
    return kind, {
        "x_axis": "created_at",
        "time_grain_sqla": "P1D",
        "metrics": [metric(label, expression)],
        "groupby": [],
        "x_axis_time_format": "%d/%m",
        "y_axis_format": ",.0f",
        "show_legend": False,
        "rich_tooltip": True,
        "markerEnabled": True,
    }


def insight_charts(datasets):
    """Phần phân tích chi tiết: 4 thẻ số và 12 biểu đồ; nhãn ghi rõ phạm vi dữ liệu."""
    sales, recs, reviews = datasets[SALES], datasets[RECS], datasets[REVIEWS]
    for label, dataset, expression, fmt in (
        ("Giá trị đơn TB (đ) · Thực tế", sales, f"1.0*{REVENUE}/NULLIF({COMPLETED},0)", ",.0f"),
        ("Tỷ lệ hoàn tất · Thực tế", sales, f"1.0*{COMPLETED}/NULLIF({ELIGIBLE},0)", ".1%"),
        ("Điểm đánh giá TB /5 · Thực tế", reviews, "AVG(rating)", ".2f"),
        ("Tỷ lệ nhấp gợi ý · Thực tế", recs, f"1.0*{CLICKS}/NULLIF({DISPLAYS},0)", ".1%"),
    ):
        yield (
            label,
            dataset,
            "big_number_total",
            {
                "metric": metric(label, expression),
                "y_axis_format": fmt,
            },
        )
    kind, params = _daily("Đơn hợp lệ", VALID, "echarts_timeseries_line")
    yield "Đơn hợp lệ theo ngày · Thực tế", sales, kind, params
    kind, params = _daily("Doanh thu (đ)", REVENUE, "echarts_timeseries_bar")
    yield "Doanh thu hoàn tất theo ngày · Thực tế", sales, kind, params
    yield (
        "Đơn theo trạng thái · Thực tế",
        sales,
        "pie",
        _pie("Trạng thái", "Số đơn", "COUNT(DISTINCT order_id)"),
    )
    yield (
        "Doanh thu theo vùng miền món · Thực tế",
        sales,
        "pie",
        _pie("Vùng miền", "Doanh thu (đ)", REVENUE),
    )
    yield (
        "Khung giờ đặt món · Thực tế",
        sales,
        "echarts_timeseries_bar",
        _bars("Giờ", "Đơn hợp lệ", VALID),
    )
    yield (
        "Đơn theo thứ trong tuần · Thực tế",
        sales,
        "echarts_timeseries_bar",
        _bars("Thứ", "Đơn hợp lệ", VALID),
    )
    yield (
        "Top món bán chạy · Thực tế",
        sales,
        "table",
        _table(
            ["Món", "Quán"],
            [
                ("Số phần", "COALESCE(SUM(quantity) FILTER (WHERE is_valid_order = 1), 0)"),
                ("Doanh thu (đ)", REVENUE),
            ],
            "Số phần",
        ),
    )
    yield (
        "Kết quả kinh doanh theo quán · Thực tế",
        sales,
        "table",
        _table(
            ["Quán"],
            [
                ("Đơn hợp lệ", VALID),
                ("Hoàn tất", COMPLETED),
                ("Doanh thu (đ)", REVENUE),
                ("Giá trị đơn TB (đ)", f"ROUND(1.0*{REVENUE}/NULLIF({COMPLETED},0))"),
            ],
            "Doanh thu (đ)",
        ),
    )
    yield (
        "Đánh giá theo quán · Thực tế",
        reviews,
        "table",
        _table(
            ["Quán"],
            [
                ("Lượt đánh giá", "COUNT(*)"),
                ("Điểm TB", "ROUND(AVG(rating), 2)"),
                ("Tỷ lệ 4–5 sao", "ROUND(100.0*AVG(CASE WHEN rating >= 4 THEN 1 ELSE 0 END), 1)"),
            ],
            "Lượt đánh giá",
        ),
    )
    yield (
        "Phễu gợi ý theo vùng miền món · Thực tế",
        recs,
        "table",
        _table(
            ["Vùng miền"],
            [
                ("Hiển thị", DISPLAYS),
                ("Nhấp", CLICKS),
                ("Thêm giỏ", CARTS),
                ("Đơn từ gợi ý", "COUNT(DISTINCT order_id)"),
                ("CTR (%)", f"ROUND(100.0*{CLICKS}/NULLIF({DISPLAYS},0), 1)"),
            ],
            "Hiển thị",
        ),
    )
    aspects = datasets[ASPECTS]
    yield (
        "Khía cạnh khách khen và chê · Gồm mô phỏng",
        aspects,
        "echarts_timeseries_bar",
        {
            **_bars("Khía cạnh", "Lượt nhắc", "COUNT(*)"),
            "groupby": ["Cảm xúc"],
            "stack": "Stack",
            "show_legend": True,
        },
    )
    yield (
        "Vấn đề cần cải thiện theo quán · Gồm mô phỏng",
        aspects,
        "table",
        _table(
            ["Quán", "Khía cạnh"],
            [
                ("Lượt chê", COMPLAINT),
                ("Lượt khen", PRAISE),
                ("Tỷ lệ chê (%)", f"ROUND(100.0*{COMPLAINT}/NULLIF(COUNT(*),0), 1)"),
            ],
            "Lượt chê",
        ),
    )


INSIGHT_TITLES = frozenset(
    title for title, *_ in insight_charts({SALES: None, RECS: None, REVIEWS: None, ASPECTS: None})
)


def _place(layout, prefix, capacity, chart_id, meta):
    """Đặt biểu đồ vào hàng còn chỗ cuối cùng có tiền tố cho trước, thiếu thì tạo hàng mới."""
    rows = [key for key in layout["GRID_ID"]["children"] if key.startswith(prefix)]
    row_id = rows[-1] if rows else None
    if row_id is None or len(layout[row_id]["children"]) >= capacity:
        row_id = f"{prefix}{len(rows)}"
        layout["GRID_ID"]["children"].append(row_id)
        layout[row_id] = {
            "id": row_id,
            "type": "ROW",
            "parents": ["ROOT_ID", "GRID_ID"],
            "children": [],
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
    layout[row_id]["children"].append(chart_id)
    layout[chart_id] = {
        "id": chart_id,
        "type": "CHART",
        "parents": ["ROOT_ID", "GRID_ID", row_id],
        "children": [],
        "meta": meta,
    }


def add_insights(session, board, datasets, admin):
    """Bổ sung phần phân tích chi tiết vào dashboard (kể cả dashboard đã tạo trước đó).

    Chỉ thêm biểu đồ còn thiếu theo tên; không đổi vị trí hay cấu hình biểu đồ đã có.
    """
    from superset.models.slice import Slice

    existing = {chart.slice_name for chart in board.slices}
    pending = [spec for spec in insight_charts(datasets) if spec[0] not in existing]
    if not pending:
        return
    layout = json.loads(board.position_json) if board.position_json else {}
    if "GRID_ID" not in layout:
        layout = {
            "DASHBOARD_VERSION_KEY": "v2",
            "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
            "GRID_ID": {"id": "GRID_ID", "type": "GRID", "parents": ["ROOT_ID"], "children": []},
        }
    if INSIGHT_HEADER not in layout:
        layout["GRID_ID"]["children"].append(INSIGHT_HEADER)
        layout[INSIGHT_HEADER] = {
            "id": INSIGHT_HEADER,
            "type": "HEADER",
            "parents": ["ROOT_ID", "GRID_ID"],
            "children": [],
            "meta": {
                "text": INSIGHT_TITLE,
                "headerSize": "MEDIUM_HEADER",
                "background": "BACKGROUND_TRANSPARENT",
            },
        }
    for title, dataset, kind, params in pending:
        params.update(
            datasource=f"{dataset.id}__table",
            viz_type=kind,
            row_limit=params.get("row_limit", 1000),
            time_range="No filter",
            adhoc_filters=[],
            granularity_sqla="created_at",
        )
        chart = Slice(
            slice_name=title,
            datasource_id=dataset.id,
            datasource_type="table",
            viz_type=kind,
            owners=[admin],
            params=json.dumps(params, ensure_ascii=False),
            created_by=admin,
            changed_by=admin,
        )
        board.slices.append(chart)
        session.flush()
        card = kind == "big_number_total"
        meta = {
            "width": 3 if card else 6,
            "height": 20 if card else 55,
            "chartId": chart.id,
            "sliceName": title,
            "uuid": str(chart.uuid),
        }
        prefix, capacity = ("ROW-INSIGHT-KPI-", 4) if card else ("ROW-INSIGHT-DETAIL-", 2)
        _place(layout, prefix, capacity, f"CHART-{chart.id}", meta)
    # Giữ thứ tự: tiêu đề → thẻ số → biểu đồ, luôn nằm sau phần tổng quan.
    grid = layout["GRID_ID"]["children"]
    tail = [INSIGHT_HEADER]
    tail += [key for key in grid if key.startswith("ROW-INSIGHT-KPI-")]
    tail += [key for key in grid if key.startswith("ROW-INSIGHT-DETAIL-")]
    layout["GRID_ID"]["children"] = [key for key in grid if key not in tail] + tail
    board.position_json = json.dumps(layout, ensure_ascii=False)


def populate(session, board, datasets, admin, *, title=TITLE, definitions=charts, columns=4):
    from superset.models.slice import Slice

    board.dashboard_title = title
    board.json_metadata = json.dumps(
        {"color_scheme": "supersetColors", "native_filter_configuration": []}
    )
    layout = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
        "GRID_ID": {"id": "GRID_ID", "type": "GRID", "parents": ["ROOT_ID"], "children": []},
    }
    card_count = detail_count = 0
    for title, dataset, kind, params in definitions(datasets):
        params.update(
            datasource=f"{dataset.id}__table",
            viz_type=kind,
            row_limit=100,
            time_range="No filter",
            adhoc_filters=[],
        )
        if title in ORDER_CHARTS:
            params["granularity_sqla"] = "created_at"
        chart = Slice(
            slice_name=title,
            datasource_id=dataset.id,
            datasource_type="table",
            viz_type=kind,
            owners=[admin],
            params=json.dumps(params),
            created_by=admin,
            changed_by=admin,
        )
        board.slices.append(chart)
        session.flush()
        card = kind == "big_number_total"
        if card:
            row_id = f"ROW-KPI-{card_count // columns}"
            card_count += 1
        else:
            row_id = f"ROW-DETAIL-{detail_count // 2}"
            detail_count += 1
        if row_id not in layout:
            layout["GRID_ID"]["children"].append(row_id)
            layout[row_id] = {
                "id": row_id,
                "type": "ROW",
                "parents": ["ROOT_ID", "GRID_ID"],
                "children": [],
                "meta": {"background": "BACKGROUND_TRANSPARENT"},
            }
        chart_id = f"CHART-{chart.id}"
        layout[row_id]["children"].append(chart_id)
        layout[chart_id] = {
            "id": chart_id,
            "type": "CHART",
            "parents": ["ROOT_ID", "GRID_ID", row_id],
            "children": [],
            "meta": {
                "width": 12 // columns if card else 6,
                "height": 20 if card else 62,
                "chartId": chart.id,
                "sliceName": title,
                "uuid": str(chart.uuid),
            },
        }
    board.position_json = json.dumps(layout)


def build_native_filters(board, datasets):
    """Dựng 3 bộ lọc native cho Superset 6.1.0 theo đúng chart IDs và dataset IDs hiện hữu."""
    all_ids = sorted(chart.id for chart in board.slices)
    by_name = {chart.slice_name: chart.id for chart in board.slices}
    order_ids = sorted(
        chart_id
        for name, chart_id in by_name.items()
        if name in ORDER_CHARTS or name in INSIGHT_TITLES
    )
    insight_targets = [
        datasets[name].id for name in TIME_DATASETS if datasets.get(name) is not None
    ]
    catalog_ids = sorted(by_name[name] for name in CATALOG_CHARTS if name in by_name)
    select_controls = {
        "enableEmptyFilter": False,
        "defaultToFirstItem": False,
        "multiSelect": True,
        "searchAllOptions": True,
        "inverseSelection": False,
    }
    empty_mask = {"extraFormData": {}, "filterState": {}, "ownState": {}}
    return [
        {
            "id": FILTER_ID_RESTAURANT,
            "name": "Quán",
            "description": "Lọc theo mã định danh quán (restaurant_id).",
            "filterType": "filter_select",
            "type": "NATIVE_FILTER",
            "targets": [
                {"datasetId": datasets["dim_restaurant"].id, "column": {"name": "restaurant_id"}},
                {"datasetId": datasets["dim_dish"].id, "column": {"name": "restaurant_id"}},
                {"datasetId": datasets["fact_order_item"].id, "column": {"name": "restaurant_id"}},
                {"datasetId": datasets[CATALOG].id, "column": {"name": "restaurant_id"}},
                *(
                    {"datasetId": dataset_id, "column": {"name": "restaurant_id"}}
                    for dataset_id in insight_targets
                ),
            ],
            "defaultDataMask": empty_mask,
            "controlValues": select_controls,
            "cascadeParentIds": [],
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "chartsInScope": all_ids,
            "tabsInScope": [],
        },
        {
            "id": FILTER_ID_TIME,
            "name": "Khoảng thời gian",
            "description": (
                "Lọc theo thời điểm tạo đơn, hiển thị gợi ý hoặc đánh giá (created_at) "
                "cho các biểu đồ dữ liệu thực tế."
            ),
            "filterType": "filter_time",
            "type": "NATIVE_FILTER",
            "targets": [
                {"datasetId": datasets["fact_order_item"].id, "column": {"name": "created_at"}},
                *(
                    {"datasetId": dataset_id, "column": {"name": "created_at"}}
                    for dataset_id in insight_targets
                ),
            ],
            "defaultDataMask": empty_mask,
            "controlValues": {},
            "cascadeParentIds": [],
            "scope": {
                "rootPath": ["ROOT_ID"],
                "excluded": sorted(cid for cid in all_ids if cid not in order_ids),
            },
            "chartsInScope": order_ids,
            "tabsInScope": [],
        },
        {
            "id": FILTER_ID_PRICE_BAND,
            "name": "Khoảng giá",
            "description": "Lọc theo phân khúc giá món bán (viviet_catalog.price_band).",
            "filterType": "filter_select",
            "type": "NATIVE_FILTER",
            "targets": [{"datasetId": datasets[CATALOG].id, "column": {"name": "price_band"}}],
            "defaultDataMask": empty_mask,
            "controlValues": select_controls,
            "cascadeParentIds": [],
            "scope": {
                "rootPath": ["ROOT_ID"],
                "excluded": sorted(cid for cid in all_ids if cid not in catalog_ids),
            },
            "chartsInScope": catalog_ids,
            "tabsInScope": [],
        },
    ]


def sync_dashboard_filters(board, datasets):
    """Cập nhật idempotent native_filter_configuration và cột thời gian, giữ nguyên layout."""
    for chart in board.slices:
        if chart.slice_name not in ORDER_CHARTS:
            continue
        params = json.loads(chart.params) if chart.params else {}
        if params.get("granularity_sqla") != "created_at":
            params["granularity_sqla"] = "created_at"
            chart.params = json.dumps(params)
    metadata = json.loads(board.json_metadata) if board.json_metadata else {}
    metadata.setdefault("color_scheme", "supersetColors")
    metadata["native_filter_configuration"] = build_native_filters(board, datasets)
    board.json_metadata = json.dumps(metadata)


def create_dashboard(session, datasets, admin):
    from superset.models.dashboard import Dashboard

    board = session.query(Dashboard).filter_by(slug=SLUG).first()
    if board is None:
        board = Dashboard(
            slug=SLUG, published=True, owners=[admin], created_by=admin, changed_by=admin
        )
        session.add(board)
        populate(session, board, datasets, admin)
    add_insights(session, board, datasets, admin)
    sync_dashboard_filters(board, datasets)
