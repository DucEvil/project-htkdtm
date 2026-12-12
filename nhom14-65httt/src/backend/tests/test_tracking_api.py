"""Tracking batch: quyền, ngữ cảnh gợi ý, mốc hiển thị, retry và rollback."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, func, select, text
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.menu.models import CanonicalDish, MenuItem
from app.restaurants import service as restaurant_service
from app.restaurants.models import Restaurant
from app.tracking import service
from app.tracking.models import InteractionEvent, RecommendationImpression, RecommendationRequest
from app.users.models import User

PATH = "/api/v1/tracking/events"
NOW = datetime(2026, 11, 27, 3, tzinfo=UTC)


def auth(uid):
    return {} if uid is None else {"Authorization": "Bearer " + create_token(uid, "access")}


@pytest.fixture
def tracking_api(menu_api, monkeypatch):
    client, engine = menu_api
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    session_id, request_id = uuid4(), uuid4()
    with Session(engine) as db:
        db.add(
            User(
                id=10,
                email="customer10@example.vn",
                full_name="Khách 10",
                role="customer",
                hashed_password="fixture",
            )
        )
        db.add(
            RecommendationRequest(
                id=request_id, user_id=1, session_id=session_id, algorithm_version="content_v1"
            )
        )
        db.flush()
        db.add_all(
            [
                RecommendationImpression(request_id=request_id, menu_item_id=mid, rank=rank)
                for rank, mid in [(1, 1), (2, 2)]
            ]
        )
        db.commit()
    yield client, engine, str(session_id), str(request_id)


def entry(
    session_id,
    request_id=None,
    *,
    kind="session_start",
    menu_id=None,
    value=None,
    event_id=None,
    occurred_at=None,
):
    return dict(
        event_id=str(event_id or uuid4()),
        session_id=session_id,
        event_type=kind,
        request_id=request_id,
        menu_item_id=menu_id,
        value=value,
        occurred_at=(occurred_at or NOW).isoformat(),
    )


def post(client, uid, events):
    return client.post(PATH, headers=auth(uid), json={"events": events})


def test_full_batch_sets_displayed_at_and_retry_is_idempotent(tracking_api):
    client, engine, sid, rid = tracking_api
    events = [
        entry(sid),
        entry(sid, rid, kind="impression", menu_id=1),
        entry(sid, rid, kind="click", menu_id=1),
        entry(sid, rid, kind="feedback", menu_id=1, value=1),
        entry(sid, rid, kind="add_to_cart", menu_id=1),
        entry(sid, kind="session_end"),
    ]
    first = post(client, 1, events)
    assert first.status_code == 200, first.text
    assert first.json() == {"accepted": 6, "duplicates": 0}
    second = post(client, 1, events)
    assert second.status_code == 200 and second.json() == {"accepted": 0, "duplicates": 6}
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 6
        impression = db.scalar(
            select(RecommendationImpression).where(RecommendationImpression.menu_item_id == 1)
        )
        assert impression.displayed_at is not None
        assert (
            db.scalar(
                select(RecommendationImpression).where(RecommendationImpression.menu_item_id == 2)
            ).displayed_at
            is None
        )
        assert all(
            row.user_id == 1 and row.is_simulated == (row.menu_item_id == 1)
            for row in db.scalars(select(InteractionEvent))
        )


def test_recommendations_respect_opening_hours_and_wait_for_impression(tracking_api, monkeypatch):
    client, engine, _, _ = tracking_api
    monkeypatch.setattr(restaurant_service, "utcnow", lambda: NOW.replace(hour=17))
    session_id = str(uuid4())
    response = client.post(
        "/api/v1/recommendations/",
        headers=auth(1),
        json={"latitude": 21, "longitude": 105, "session_id": session_id},
    )
    assert response.status_code == 200, response.text
    recommendation = response.json()
    request_id = UUID(recommendation["request_id"])
    assert recommendation["items"]
    assert {item["restaurant_id"] for item in recommendation["items"]} == {4}

    with Session(engine) as db:
        rows = db.scalars(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == request_id
            )
        ).all()
        assert rows and all(row.displayed_at is None for row in rows)

    click = entry(
        session_id,
        recommendation["request_id"],
        kind="click",
        menu_id=recommendation["items"][0]["menu_item_id"],
    )
    rejected = post(client, 1, [click])
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "IMPRESSION_NOT_DISPLAYED"

    displayed = entry(
        session_id,
        recommendation["request_id"],
        kind="impression",
        menu_id=recommendation["items"][0]["menu_item_id"],
    )
    assert post(client, 1, [displayed]).status_code == 200
    assert post(client, 1, [click]).status_code == 200


def test_batch_locks_impressions_in_stable_order_without_reordering_events(tracking_api):
    client, engine, sid, rid = tracking_api
    statements = []

    def capture(_conn, _cursor, statement, _params, _context, _many):
        if "recommendation_impressions" in statement.lower():
            statements.append(" ".join(statement.split()))

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = post(
            client,
            1,
            [
                entry(sid, rid, kind="click", menu_id=2),
                entry(sid, rid, kind="impression", menu_id=1),
            ],
        )
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IMPRESSION_NOT_DISPLAYED"
    lock_query = next(statement for statement in statements if "ORDER BY" in statement)
    assert (
        "ORDER BY recommendation_impressions.request_id, recommendation_impressions.menu_item_id"
    ) in lock_query
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0


@pytest.mark.parametrize("uid,status", [(None, 401), (2, 403), (3, 403), (10, 404)])
def test_role_and_request_owner(tracking_api, uid, status):
    client, _, sid, rid = tracking_api
    response = post(client, uid, [entry(sid, rid, kind="impression", menu_id=1)])
    assert response.status_code == status


@pytest.mark.parametrize(
    "kind,value,has_request,menu",
    [
        ("impression", None, None, 1),
        ("click", None, None, 1),
        ("feedback", None, None, 1),
        ("feedback", None, "req", 1),
        ("feedback", 2, "req", 1),
        ("click", 1, "req", 1),
        ("add_to_cart", None, None, None),
        ("session_start", None, "req", 1),
        ("session_end", None, "req", None),
    ],
)
def test_schema_context_rejected(tracking_api, kind, value, has_request, menu):
    client, engine, sid, rid = tracking_api
    response = post(
        client, 1, [entry(sid, rid if has_request else None, kind=kind, menu_id=menu, value=value)]
    )
    assert response.status_code == 422, response.text
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0


@pytest.mark.parametrize("kind", ["click", "feedback"])
def test_click_and_feedback_need_prior_display(tracking_api, kind):
    client, engine, sid, rid = tracking_api
    response = post(
        client, 1, [entry(sid, rid, kind=kind, menu_id=1, value=1 if kind == "feedback" else None)]
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IMPRESSION_NOT_DISPLAYED"
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0


def test_batch_failure_rolls_back_events_and_display_timestamp(tracking_api):
    client, engine, sid, rid = tracking_api
    response = post(
        client,
        1,
        [entry(sid, rid, kind="impression", menu_id=1), entry(sid, rid, kind="click", menu_id=2)],
    )
    assert response.status_code == 409
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0
        assert (
            db.scalar(
                select(RecommendationImpression).where(RecommendationImpression.menu_item_id == 1)
            ).displayed_at
            is None
        )


def test_foreign_session_and_unlisted_item_rejected(tracking_api):
    client, _, sid, rid = tracking_api
    for item in [
        entry(str(uuid4()), rid, kind="impression", menu_id=1),
        entry(sid, rid, kind="impression", menu_id=999),
        entry(sid, rid, kind="impression", menu_id=3),
    ]:
        assert post(client, 1, [item]).status_code == 404


def test_add_to_cart_without_request_and_duplicate_in_one_batch(tracking_api):
    client, engine, sid, _ = tracking_api
    item = entry(sid, kind="add_to_cart", menu_id=1)
    response = post(client, 1, [item, item])
    assert response.status_code == 200 and response.json() == {"accepted": 1, "duplicates": 1}
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 1


@pytest.mark.parametrize(
    "source", [None, "user", "restaurant", "menu", "canonical", "request", "impression"]
)
def test_tracking_inherits_simulation_from_each_source(tracking_api, source):
    client, engine, sid, rid = tracking_api
    with Session(engine) as db:
        for model in (User, Restaurant, MenuItem, CanonicalDish):
            for row in db.scalars(select(model)):
                row.is_simulated = False
        targets = {
            "user": User,
            "restaurant": Restaurant,
            "menu": MenuItem,
            "canonical": CanonicalDish,
        }
        if source in targets:
            db.get(targets[source], 1).is_simulated = True
        if source == "request":
            db.get(RecommendationRequest, UUID(rid)).is_simulated = True
        if source == "impression":
            db.scalar(
                select(RecommendationImpression).where(RecommendationImpression.menu_item_id == 1)
            ).is_simulated = True
        db.commit()
    events = [
        entry(sid, rid, kind="impression", menu_id=1),
        entry(sid, rid, kind="click", menu_id=1),
    ]
    assert post(client, 1, events).status_code == 200
    with Session(engine) as db:
        rows = db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 2 and all(row.is_simulated is (source is not None) for row in rows)


@pytest.mark.parametrize("source", ["user", "restaurant", "menu", "canonical"])
def test_cart_without_recommendation_keeps_simulation(tracking_api, source):
    client, engine, sid, _ = tracking_api
    targets = {"user": User, "restaurant": Restaurant, "menu": MenuItem, "canonical": CanonicalDish}
    with Session(engine) as db:
        for model in targets.values():
            for row in db.scalars(select(model)):
                row.is_simulated = False
        db.get(targets[source], 1).is_simulated = True
        db.commit()
    event = entry(sid, kind="add_to_cart", menu_id=1)
    assert post(client, 1, [event]).status_code == 200
    with Session(engine) as db:
        assert db.get(InteractionEvent, UUID(event["event_id"])).is_simulated


def test_retry_preserves_original_simulation_flag(tracking_api):
    client, engine, sid, _ = tracking_api
    event = entry(sid)
    assert post(client, 1, [event]).status_code == 200
    with Session(engine) as db:
        db.get(User, 1).is_simulated = True
        db.commit()
    assert post(client, 1, [event]).json() == {"accepted": 0, "duplicates": 1}
    with Session(engine) as db:
        assert not db.get(InteractionEvent, UUID(event["event_id"])).is_simulated


def test_same_id_different_content_conflicts_and_keeps_original(tracking_api):
    client, engine, sid, _ = tracking_api
    item = entry(sid)
    assert post(client, 1, [item]).status_code == 200
    changed = item | {"event_type": "session_end"}
    response = post(client, 1, [changed])
    assert response.status_code == 409 and response.json()["error"]["code"] == "EVENT_ID_CONFLICT"
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 1


@pytest.mark.parametrize("delta", [-86401, 301])
def test_time_window_rejects_old_or_future_event(tracking_api, delta):
    client, engine, sid, _ = tracking_api
    response = post(client, 1, [entry(sid, occurred_at=NOW + timedelta(seconds=delta))])
    assert response.status_code == 400 and response.json()["error"]["code"] == "EVENT_TIME_INVALID"
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0


def test_retry_after_window_still_succeeds(tracking_api, monkeypatch):
    client, _, sid, _ = tracking_api
    item = entry(sid)
    assert post(client, 1, [item]).status_code == 200
    monkeypatch.setattr(service, "utcnow", lambda: NOW + timedelta(days=2))
    assert post(client, 1, [item]).json() == {"accepted": 0, "duplicates": 1}


@pytest.mark.parametrize(
    "change",
    [
        {"event_id": "bad"},
        {"session_id": "bad"},
        {"event_type": "rec_click"},
        {"occurred_at": "2026-11-27T03:00:00"},
        {"value": True},
        {"user_id": 2},
        {"is_simulated": True},
    ],
)
def test_invalid_event_input(tracking_api, change):
    client, _, sid, _ = tracking_api
    assert post(client, 1, [entry(sid) | change]).status_code == 422


def test_openapi_and_batch_limits(tracking_api):
    client, _, sid, _ = tracking_api
    assert post(client, 1, []).status_code == 422
    assert post(client, 1, [entry(sid)] * 101).status_code == 422
    op = client.get("/openapi.json").json()["paths"][PATH]
    assert set(op) == {"post"} and op["post"]["security"]


# ---------------------------------------------------------------------------
# BIZ-13 (Part 2): Tracking Simulated Data Propagation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("user_simulated", [False, True])
def test_no_request_events_inherit_user_simulated_flag(tracking_api, user_simulated):
    client, engine, sid, _rid = tracking_api
    with Session(engine) as db:
        for model in (Restaurant, MenuItem, CanonicalDish):
            for row in db.scalars(select(model)):
                row.is_simulated = False
        db.get(User, 1).is_simulated = user_simulated
        db.commit()

    e1, e2, e3 = uuid4(), uuid4(), uuid4()
    batch = [
        entry(sid, kind="session_start", event_id=e1),
        entry(sid, kind="add_to_cart", menu_id=1, event_id=e2),
        entry(sid, kind="session_end", event_id=e3),
    ]
    res = post(client, 1, batch)
    assert res.status_code == 200, res.text
    assert res.json() == {"accepted": 3, "duplicates": 0}

    with Session(engine) as db:
        rows = db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 3
        assert {r.event_id for r in rows} == {e1, e2, e3}
        assert all(r.is_simulated is user_simulated for r in rows)
        assert all(r.request_id is None for r in rows)


@pytest.mark.parametrize(
    ("user_simulated", "request_simulated", "expected_simulated"),
    [
        (False, False, False),
        (False, True, True),
        (True, False, True),
        (True, True, True),
    ],
)
def test_request_events_inherit_user_or_request_simulated_flag(
    tracking_api, user_simulated, request_simulated, expected_simulated
):
    client, engine, sid, rid = tracking_api
    with Session(engine) as db:
        for model in (Restaurant, MenuItem, CanonicalDish):
            for row in db.scalars(select(model)):
                row.is_simulated = False
        db.get(User, 1).is_simulated = user_simulated
        db.get(RecommendationRequest, UUID(rid)).is_simulated = request_simulated
        db.commit()

    e_imp, e_click, e_cart, e_fb = uuid4(), uuid4(), uuid4(), uuid4()
    t_imp = NOW - timedelta(seconds=20)
    t_click = NOW - timedelta(seconds=10)
    batch = [
        entry(sid, rid, kind="impression", menu_id=1, event_id=e_imp, occurred_at=t_imp),
        entry(sid, rid, kind="click", menu_id=1, event_id=e_click, occurred_at=t_click),
        entry(sid, rid, kind="add_to_cart", menu_id=1, event_id=e_cart, occurred_at=t_click),
        entry(
            sid,
            rid,
            kind="feedback",
            menu_id=1,
            value=1,
            event_id=e_fb,
            occurred_at=t_click,
        ),
    ]
    res = post(client, 1, batch)
    assert res.status_code == 200, res.text
    assert res.json() == {"accepted": 4, "duplicates": 0}

    with Session(engine) as db:
        rows = {r.event_id: r for r in db.scalars(select(InteractionEvent)).all()}
        assert set(rows) == {e_imp, e_click, e_cart, e_fb}
        assert all(r.is_simulated is expected_simulated for r in rows.values())
        assert rows[e_fb].value == 1
        imp = db.scalar(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == UUID(rid),
                RecommendationImpression.menu_item_id == 1,
            )
        )
        assert imp is not None and imp.displayed_at is not None


def test_mixed_provenance_batch_isolates_per_event_simulated_flag(tracking_api):
    client, engine, sid, rid_real = tracking_api
    rid_sim = uuid4()
    with Session(engine) as db:
        for model in (Restaurant, MenuItem, CanonicalDish):
            for row in db.scalars(select(model)):
                row.is_simulated = False
        db.get(User, 1).is_simulated = False
        db.get(RecommendationRequest, UUID(rid_real)).is_simulated = False
        db.add(
            RecommendationRequest(
                id=rid_sim,
                user_id=1,
                session_id=UUID(sid),
                algorithm_version="content_v1",
                is_simulated=True,
            )
        )
        db.flush()
        db.add(
            RecommendationImpression(
                request_id=rid_sim,
                menu_item_id=1,
                rank=1,
                is_simulated=True,
            )
        )
        db.commit()

    e_real_imp, e_sim_imp, e_real_click, e_sim_click, e_free_cart = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )
    batch = [
        entry(sid, rid_real, kind="impression", menu_id=1, event_id=e_real_imp),
        entry(sid, str(rid_sim), kind="impression", menu_id=1, event_id=e_sim_imp),
        entry(sid, kind="add_to_cart", menu_id=1, event_id=e_free_cart),
        entry(sid, rid_real, kind="click", menu_id=1, event_id=e_real_click),
        entry(sid, str(rid_sim), kind="click", menu_id=1, event_id=e_sim_click),
    ]
    res = post(client, 1, batch)
    assert res.status_code == 200, res.text
    assert res.json() == {"accepted": 5, "duplicates": 0}

    with Session(engine) as db:
        rows = {r.event_id: r for r in db.scalars(select(InteractionEvent)).all()}
        assert rows[e_real_imp].is_simulated is False
        assert rows[e_real_click].is_simulated is False
        assert rows[e_free_cart].is_simulated is False
        assert rows[e_sim_imp].is_simulated is True
        assert rows[e_sim_click].is_simulated is True


def test_ai_to_tracking_end_to_end_propagates_simulated_flag_and_bi_fact_session(
    tracking_api, monkeypatch
):
    client, engine, _sid, _rid = tracking_api
    monkeypatch.setattr(restaurant_service, "utcnow", lambda: NOW.replace(hour=17))
    with Session(engine) as db:
        db.get(User, 1).is_simulated = True
        db.get(User, 10).is_simulated = False
        db.commit()

    # Simulated user gets real recommendations from Commit 52 pipeline
    sim_sid = str(uuid4())
    rec_res = client.post(
        "/api/v1/recommendations/",
        headers=auth(1),
        json={"latitude": 21, "longitude": 105, "session_id": sim_sid},
    )
    assert rec_res.status_code == 200, rec_res.text
    rec_body = rec_res.json()
    assert len(rec_body["items"]) >= 1
    sim_rid = rec_body["request_id"]
    first_item_id = rec_body["items"][0]["menu_item_id"]

    # Send full tracking batch for simulated user
    e1, e2, e3, e4 = uuid4(), uuid4(), uuid4(), uuid4()
    sim_track = post(
        client,
        1,
        [
            entry(sim_sid, sim_rid, kind="impression", menu_id=first_item_id, event_id=e1),
            entry(sim_sid, sim_rid, kind="click", menu_id=first_item_id, event_id=e2),
            entry(sim_sid, sim_rid, kind="add_to_cart", menu_id=first_item_id, event_id=e3),
            entry(sim_sid, sim_rid, kind="feedback", menu_id=first_item_id, value=1, event_id=e4),
        ],
    )
    assert sim_track.status_code == 200 and sim_track.json() == {"accepted": 4, "duplicates": 0}

    # Real user sends a non-simulated session event for contrast in fact_session
    real_sid = str(uuid4())
    real_track = post(client, 10, [entry(real_sid, kind="session_start")])
    assert real_track.status_code == 200

    with Session(engine) as db:
        req = db.get(RecommendationRequest, UUID(sim_rid))
        assert req is not None and req.is_simulated is True
        imp = db.scalar(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == UUID(sim_rid),
                RecommendationImpression.menu_item_id == first_item_id,
            )
        )
        assert imp is not None and imp.is_simulated is True and imp.displayed_at is not None
        sim_events = db.scalars(select(InteractionEvent).where(InteractionEvent.user_id == 1)).all()
        assert len(sim_events) == 4 and all(ev.is_simulated is True for ev in sim_events)

        # Verify SQLite BI view fact_session reflects simulated vs real sessions
        session_flags = {
            row[0]: int(row[1])
            for row in db.execute(text("SELECT user_id, is_simulated FROM fact_session")).all()
        }
        assert session_flags[1] == 1
        assert session_flags[10] == 0


@pytest.mark.parametrize(("initial_flag", "flipped_flag"), [(False, True), (True, False)])
def test_replay_preserves_original_simulated_flag_after_user_flag_changes(
    tracking_api, initial_flag, flipped_flag
):
    client, engine, sid, _rid = tracking_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = initial_flag
        db.commit()

    first_eid = uuid4()
    first_event = entry(sid, kind="session_start", event_id=first_eid)
    assert post(client, 1, [first_event]).json() == {"accepted": 1, "duplicates": 0}

    with Session(engine) as db:
        db.get(User, 1).is_simulated = flipped_flag
        db.commit()

    # Exact replay keeps original persisted flag unchanged
    replay = post(client, 1, [first_event])
    assert replay.status_code == 200 and replay.json() == {"accepted": 0, "duplicates": 1}

    # New event ID uses updated User.is_simulated
    second_eid = uuid4()
    second = post(client, 1, [entry(sid, kind="session_end", event_id=second_eid)])
    assert second.status_code == 200 and second.json() == {"accepted": 1, "duplicates": 0}

    with Session(engine) as db:
        assert db.get(InteractionEvent, first_eid).is_simulated is initial_flag
        assert db.get(InteractionEvent, second_eid).is_simulated is flipped_flag


@pytest.mark.parametrize(("user_simulated", "client_flag"), [(True, False), (False, True)])
def test_client_cannot_override_is_simulated_in_event_payload(
    tracking_api, user_simulated, client_flag
):
    client, engine, sid, rid = tracking_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = user_simulated
        db.commit()

    bad_event = entry(sid, rid, kind="impression", menu_id=1) | {"is_simulated": client_flag}
    res = post(client, 1, [bad_event])
    assert res.status_code == 422

    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0
        imp = db.scalar(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == UUID(rid),
                RecommendationImpression.menu_item_id == 1,
            )
        )
        assert imp is not None and imp.displayed_at is None


def test_unauthorized_or_invalid_simulated_request_returns_404_without_persistence(tracking_api):
    client, engine, sid, _rid = tracking_api
    foreign_rid = uuid4()
    foreign_sid = uuid4()
    with Session(engine) as db:
        db.add(
            RecommendationRequest(
                id=foreign_rid,
                user_id=10,
                session_id=foreign_sid,
                algorithm_version="content_v1",
                is_simulated=True,
            )
        )
        db.flush()
        db.add(
            RecommendationImpression(
                request_id=foreign_rid, menu_item_id=1, rank=1, is_simulated=True
            )
        )
        db.commit()

    # 1. Request owned by user 10 -> 404 for user 1
    assert (
        post(
            client, 1, [entry(str(foreign_sid), str(foreign_rid), kind="impression", menu_id=1)]
        ).status_code
        == 404
    )
    # 2. Wrong session for own simulated request -> 404
    assert (
        post(client, 10, [entry(sid, str(foreign_rid), kind="impression", menu_id=1)]).status_code
        == 404
    )
    # 3. Menu item not belonging to simulated request -> 404
    assert (
        post(
            client, 10, [entry(str(foreign_sid), str(foreign_rid), kind="impression", menu_id=2)]
        ).status_code
        == 404
    )

    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0


def test_atomic_rollback_on_simulated_event_followed_by_invalid_event(tracking_api):
    client, engine, sid, rid = tracking_api
    with Session(engine) as db:
        db.get(User, 1).is_simulated = True
        db.get(RecommendationRequest, UUID(rid)).is_simulated = True
        db.commit()

    res = post(
        client,
        1,
        [
            entry(sid, rid, kind="impression", menu_id=1),
            # Click on item 2 which has NOT been displayed -> 409 must roll back entire batch
            entry(sid, rid, kind="click", menu_id=2),
        ],
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "IMPRESSION_NOT_DISPLAYED"

    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(InteractionEvent)) == 0
        imp1 = db.scalar(
            select(RecommendationImpression).where(
                RecommendationImpression.request_id == UUID(rid),
                RecommendationImpression.menu_item_id == 1,
            )
        )
        assert imp1 is not None and imp1.displayed_at is None


def test_provenance_does_not_add_extra_user_or_request_queries(tracking_api):
    _client, engine, sid, rid = tracking_api
    from app.tracking.schemas import EventBatch

    batch = EventBatch(
        events=[
            entry(sid, rid, kind="impression", menu_id=1),
            entry(sid, rid, kind="click", menu_id=1),
        ]
    )
    captured: list[str] = []

    def _capture(_conn, _cursor, statement, _params, _ctx, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            captured.append(statement.lower())

    with Session(engine) as db:
        event.listen(engine, "before_cursor_execute", _capture)
        try:
            res = service.ingest_events(db, 1, batch)
        finally:
            event.remove(engine, "before_cursor_execute", _capture)

    assert (res.accepted, res.duplicates) == (2, 0)
    # Exactly 1 User SELECT in ingest_events (no second provenance user lookup)
    assert sum(1 for sql in captured if "from users" in sql) == 1
    # At most 1 RecommendationRequest SELECT per event (no extra provenance query)
    assert sum(1 for sql in captured if "from recommendation_requests " in sql) <= len(batch.events)
