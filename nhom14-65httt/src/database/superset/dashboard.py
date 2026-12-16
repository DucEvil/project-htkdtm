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
    order_ids = sorted(by_name[name] for name in ORDER_CHARTS if name in by_name)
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
                "Lọc theo thời điểm tạo đơn (fact_order_item.created_at) cho 2 KPI thực tế."
            ),
            "filterType": "filter_time",
            "type": "NATIVE_FILTER",
            "targets": [
                {"datasetId": datasets["fact_order_item"].id, "column": {"name": "created_at"}}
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
    sync_dashboard_filters(board, datasets)
