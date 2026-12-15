"""Sinh dữ liệu mẫu cho ETL/Power BI theo docs/NGUON_DU_LIEU.md mục 5.

Tạo 30 khách thử, hồ sơ khẩu vị, phiên truy cập, lượt gợi ý, sự kiện tương tác,
100 đơn kiểm thử (kèm lịch sử trạng thái) và đánh giá. Quán/thực đơn lấy từ bộ
local `seed_hanoi` (tự nạp nếu chưa có). MỌI bản ghi sinh ra đều có
``is_simulated = TRUE``: đây là dữ liệu thử nghiệp vụ và đối soát BI, không phải
doanh thu hay hành vi khách thật.

Chạy được trên PostgreSQL và SQLite::

    python -m scripts.seed_bi_sample            # nạp lần đầu
    python -m scripts.seed_bi_sample --reset    # xóa bộ mẫu cũ rồi sinh lại

Để tái lập báo cáo, dùng cùng danh mục, ``--seed`` và ``--end-at`` có múi giờ.
Mật khẩu ngẫu nhiên của tài khoản được ghi vào ``.runtime/local/``, không vào Git.
"""

import argparse
import hashlib
import json
import random
import secrets
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.auth.utils import hash_password
from app.database import SessionLocal
from app.menu.models import MenuItem
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.preferences.models import Preference
from app.restaurants.models import Restaurant, RestaurantMembership, RestaurantStatus
from app.reviews.models import Review
from app.tracking.models import (
    EventType,
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)
from app.users.models import User, UserRole
from scripts.seed_hanoi import CENTER, DATA, ROOT, seed_hanoi

VN = timezone(timedelta(hours=7))
EMAIL_PREFIX = "bi.khach"
EMAIL_DOMAIN = "@viviet.local"
CUSTOMERS = 30
ORDERS = 100
SESSIONS = 300
DAYS = 60
ALGORITHMS = ("content_v1", "content_v2_ab")
# Xác suất click theo thứ hạng 1..5: vị trí đầu được click nhiều hơn.
CLICK_RATE = (0.30, 0.22, 0.16, 0.11, 0.08)
REGIONS = ("Bắc", "Trung", "Nam")
LIKED = ("bò", "gà", "heo", "tôm", "rau", "nấm", "trứng", "đậu phụ")
AVOIDED = ("hành", "ngò", "hải sản", "đậu phộng", "sữa")
REVIEW_TEXT = {
    5: ("Rất ngon, sẽ đặt lại.", "Đóng gói cẩn thận, giao nhanh.", ""),
    4: ("Ngon, phần ăn vừa đủ.", "Ổn, giao hơi lâu một chút.", ""),
    3: ("Bình thường.", "Hơi nhạt so với mong đợi.", ""),
    2: ("Món nguội khi nhận.", "Phần ăn ít."),
    1: ("Giao sai món.", "Không đúng mô tả."),
}
CANCEL_REASONS = ("Khách đổi ý (mô phỏng)", "Đặt nhầm món (mô phỏng)")
REJECT_REASONS = ("Quán hết món (mô phỏng)", "Quán quá tải đơn (mô phỏng)")
INTEGER_ID_TABLES = (
    "users",
    "restaurants",
    "canonical_dishes",
    "menu_items",
    "orders",
    "order_items",
    "order_status_history",
    "recommendation_impressions",
    "reviews",
)


@dataclass
class PlannedSession:
    customer: User
    started_at: datetime
    kind: str  # "browse" | "rec_order" | "late_order" | "direct_order"
    session_id: UUID = field(default_factory=lambda: UUID(int=0))


def _uuid4(rng: random.Random) -> UUID:
    """UUID v4 sinh từ rng để kết quả lặp lại được với cùng --seed."""
    return UUID(int=rng.getrandbits(128), version=4)


def _sample_customer_query():
    return select(User.id).where(
        User.email.like(f"{EMAIL_PREFIX}%{EMAIL_DOMAIN}"), User.is_simulated.is_(True)
    )


def reset_sample(db: Session) -> dict[str, int]:
    """Chỉ xóa namespace bi.khach*@viviet.local và dữ liệu phát sinh từ các tài khoản đó."""
    users = list(db.scalars(_sample_customer_query()))
    if not users:
        return {}
    orders = select(Order.id).where(Order.user_id.in_(users))
    requests = select(RecommendationRequest.id).where(RecommendationRequest.user_id.in_(users))
    removed = {}
    for name, statement in (
        ("reviews", delete(Review).where(Review.order_id.in_(orders))),
        ("history", delete(OrderStatusHistory).where(OrderStatusHistory.order_id.in_(orders))),
        ("order_items", delete(OrderItem).where(OrderItem.order_id.in_(orders))),
        ("orders", delete(Order).where(Order.user_id.in_(users))),
        ("events", delete(InteractionEvent).where(InteractionEvent.user_id.in_(users))),
        (
            "impressions",
            delete(RecommendationImpression).where(
                RecommendationImpression.request_id.in_(requests)
            ),
        ),
        ("requests", delete(RecommendationRequest).where(RecommendationRequest.user_id.in_(users))),
        ("preferences", delete(Preference).where(Preference.user_id.in_(users))),
        ("users", delete(User).where(User.id.in_(users))),
    ):
        removed[name] = db.execute(statement.execution_options(synchronize_session=False)).rowcount
    return removed


def _sync_postgres_sequences(db: Session) -> None:
    """seed_hanoi chèn ID tường minh; đẩy sequence lên MAX(id) để insert sau không trùng khóa."""
    if db.get_bind().dialect.name != "postgresql":
        return
    for table in INTEGER_ID_TABLES:
        db.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
            )
        )


def _menu_pool(db: Session) -> list[MenuItem]:
    return list(
        db.scalars(
            select(MenuItem)
            .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
            .where(
                MenuItem.is_simulated.is_(True),
                MenuItem.is_available.is_(True),
                Restaurant.is_simulated.is_(True),
                Restaurant.status == RestaurantStatus.APPROVED,
            )
            .order_by(MenuItem.id)
        )
    )


def _vn_time(day: date, rng: random.Random) -> datetime:
    """Giờ truy cập dồn vào bữa trưa và bữa tối theo giờ Việt Nam."""
    slot = rng.choices(
        [(10, 30, 13, 0), (17, 30, 20, 30), (7, 0, 9, 30), (14, 0, 16, 30), (21, 0, 22, 30)],
        weights=[45, 35, 8, 7, 5],
    )[0]
    start = slot[0] * 60 + slot[1]
    minute = rng.randint(start, slot[2] * 60 + slot[3])
    local = datetime.combine(day, time(minute // 60, minute % 60, rng.randint(0, 59)), VN)
    return local.astimezone(UTC)


class Generator:
    def __init__(self, db: Session, rng: random.Random, end: datetime):
        self.db = db
        self.rng = rng
        self.end = end
        self.counts = dict(
            customers=0,
            preferences=0,
            sessions=0,
            requests=0,
            impressions=0,
            events=0,
            orders=0,
            order_items=0,
            history=0,
            reviews=0,
        )
        self.pool = _menu_pool(db)
        if len(self.pool) < 10:
            raise RuntimeError("Chưa đủ món mô phỏng đang bán để sinh dữ liệu BI.")
        self.by_restaurant: dict[int, list[MenuItem]] = {}
        for item in self.pool:
            self.by_restaurant.setdefault(item.restaurant_id, []).append(item)
        self.owner = {
            m.restaurant_id: m.user_id
            for m in db.scalars(
                select(RestaurantMembership).where(
                    RestaurantMembership.restaurant_id.in_(self.by_restaurant)
                )
            )
        }
        # Một vài quán có chất lượng thấp hơn để biểu đồ điểm đánh giá có phân tán.
        restaurants = sorted(self.by_restaurant)
        self.quality = {rid: 1.0 for rid in restaurants}
        for rid in rng.sample(restaurants, k=min(3, len(restaurants))):
            self.quality[rid] = 0.55
        self.favorites: dict[int, list[int]] = {}

    # ---- tiện ích ghi sự kiện
    def _event(
        self,
        s: PlannedSession,
        kind: EventType,
        at: datetime,
        request_id: UUID | None = None,
        menu_item_id: int | None = None,
    ) -> None:
        self.db.add(
            InteractionEvent(
                event_id=_uuid4(self.rng),
                user_id=s.customer.id,
                session_id=s.session_id,
                event_type=kind,
                request_id=request_id,
                menu_item_id=menu_item_id,
                occurred_at=at,
                received_at=at + timedelta(milliseconds=self.rng.randint(80, 1500)),
                is_simulated=True,
            )
        )
        self.counts["events"] += 1

    # ---- khách và khẩu vị
    def customers(self, passwords: list[dict]) -> list[User]:
        start = self.end - timedelta(days=DAYS)
        users = []
        for number in range(1, CUSTOMERS + 1):
            email = f"{EMAIL_PREFIX}{number:02d}{EMAIL_DOMAIN}"
            password = secrets.token_urlsafe(12)
            user = User(
                email=email,
                full_name=f"Khách thử BI {number:02d}",
                hashed_password=hash_password(password),
                role=UserRole.CUSTOMER,
                is_simulated=True,
                created_at=start - timedelta(days=self.rng.randint(0, 30), hours=number),
            )
            self.db.add(user)
            users.append(user)
            passwords.append(dict(email=email, password=password, role="customer"))
        self.db.flush()
        for user in users:
            self.favorites[user.id] = self.rng.sample(
                sorted(self.by_restaurant), k=min(3, len(self.by_restaurant))
            )
            if self.rng.random() < 0.85:
                self.db.add(
                    Preference(
                        user_id=user.id,
                        regions=self.rng.sample(REGIONS, k=self.rng.randint(1, 3)),
                        spice_level=self.rng.choices([0, 1, 2, 3], weights=[3, 4, 2, 1])[0],
                        liked_ingredients=self.rng.sample(LIKED, k=self.rng.randint(1, 3)),
                        avoided_ingredients=self.rng.sample(AVOIDED, k=self.rng.randint(0, 2)),
                        exploration_level=self.rng.randint(0, 2),
                    )
                )
                self.counts["preferences"] += 1
        self.counts["customers"] = len(users)
        return users

    # ---- kế hoạch phiên
    def plan(self, customers: list[User]) -> list[PlannedSession]:
        first_day = (self.end.astimezone(VN) - timedelta(days=DAYS - 1)).date()
        sessions = []
        # Lưu lượng tăng dần theo thời gian (sản phẩm mới ra mắt).
        weights = [1 + day / DAYS for day in range(DAYS)]
        days = self.rng.choices(range(DAYS), weights=weights, k=SESSIONS)
        for offset in days:
            at = _vn_time(first_day + timedelta(days=offset), self.rng)
            if at > self.end - timedelta(hours=1):
                at = self.end - timedelta(hours=1, minutes=self.rng.randint(0, 600))
            sessions.append(PlannedSession(self.rng.choice(customers), at, "browse"))
        sessions.sort(key=lambda s: s.started_at)
        for s in sessions:
            s.session_id = _uuid4(self.rng)
        order_sessions = sorted(self.rng.sample(range(SESSIONS), k=ORDERS))
        kinds = ["rec_order"] * 62 + ["late_order"] * 8 + ["direct_order"] * (ORDERS - 70)
        self.rng.shuffle(kinds)
        for index, kind in zip(order_sessions, kinds, strict=True):
            sessions[index].kind = kind
        return sessions

    def _recommend(self, s: PlannedSession) -> list[MenuItem]:
        favorites = self.favorites[s.customer.id]
        picks: list[MenuItem] = []
        while len(picks) < 5:
            if self.rng.random() < 0.6:
                item = self.rng.choice(self.by_restaurant[self.rng.choice(favorites)])
            else:
                item = self.rng.choice(self.pool)
            if item not in picks:
                picks.append(item)
        return picks

    # ---- một phiên
    def run_session(self, s: PlannedSession, order_index: int, last_orders: int) -> None:
        self.counts["sessions"] += 1
        rng = self.rng
        clock = s.started_at
        self._event(s, EventType.SESSION_START, clock)
        carted: list[tuple[MenuItem, datetime]] = []
        wants_rec = s.kind in ("rec_order", "late_order") or rng.random() < (
            0.6 if s.kind == "direct_order" else 0.85
        )
        if wants_rec:
            # Nửa sau giai đoạn chạy thử nghiệm A/B: phiên bản v2 có CTR cao hơn.
            late = s.started_at > self.end - timedelta(days=DAYS // 2)
            version = rng.choice(ALGORITHMS) if late else ALGORITHMS[0]
            boost = 1.3 if version == ALGORITHMS[1] else 1.0
            request = RecommendationRequest(
                id=_uuid4(rng),
                user_id=s.customer.id,
                session_id=s.session_id,
                algorithm_version=version,
                created_at=clock + timedelta(seconds=rng.randint(2, 20)),
                is_simulated=True,
            )
            self.db.add(request)
            self.db.flush()
            self.counts["requests"] += 1
            clicked_any = False
            picks = self._recommend(s)
            first_item = picks[0]
            for rank, item in enumerate(picks, start=1):
                displayed = rank <= 3 or rng.random() < 0.7
                displayed_at = (
                    request.created_at + timedelta(milliseconds=rng.randint(300, 4000))
                    if displayed
                    else None
                )
                self.db.add(
                    RecommendationImpression(
                        request_id=request.id,
                        menu_item_id=item.id,
                        rank=rank,
                        displayed_at=displayed_at,
                        is_simulated=True,
                    )
                )
                self.counts["impressions"] += 1
                if displayed_at is None:
                    continue
                self.db.flush()
                self._event(s, EventType.IMPRESSION, displayed_at, request.id, item.id)
                must_click = s.kind in ("rec_order", "late_order") and rank == 1 and not clicked_any
                p_click = min(0.95, CLICK_RATE[rank - 1] * boost)
                if must_click or rng.random() < p_click:
                    clicked_any = True
                    click_at = displayed_at + timedelta(seconds=rng.randint(8, 150))
                    self._event(s, EventType.CLICK, click_at, request.id, item.id)
                    if rng.random() < (0.9 if must_click else 0.5):
                        cart_at = click_at + timedelta(seconds=rng.randint(10, 90))
                        self._event(s, EventType.ADD_TO_CART, cart_at, request.id, item.id)
                        carted.append((item, cart_at))
                        clock = max(clock, cart_at)
                    clock = max(clock, click_at)
            if s.kind in ("rec_order", "late_order") and not carted:
                # Đảm bảo phiên đặt từ gợi ý có ít nhất một món đã click được thêm giỏ.
                item = first_item
                cart_at = clock + timedelta(seconds=rng.randint(10, 60))
                self._event(s, EventType.ADD_TO_CART, cart_at, request.id, item.id)
                carted.append((item, cart_at))
                clock = cart_at

        if s.kind == "browse":
            self._end_session(s, clock)
            return
        if s.kind == "direct_order" or not carted:
            restaurant = rng.choice(self.favorites[s.customer.id])
            choices = rng.sample(
                self.by_restaurant[restaurant],
                k=min(rng.randint(1, 2), len(self.by_restaurant[restaurant])),
            )
            for item in choices:
                clock = clock + timedelta(seconds=rng.randint(20, 120))
                self._event(s, EventType.ADD_TO_CART, clock, None, item.id)
            lines = choices
        else:
            restaurant = carted[0][0].restaurant_id
            lines = [item for item, _ in carted if item.restaurant_id == restaurant]
            extras = [i for i in self.by_restaurant[restaurant] if i not in lines]
            if extras and rng.random() < 0.3:
                extra = rng.choice(extras)
                clock = clock + timedelta(seconds=rng.randint(20, 90))
                self._event(s, EventType.ADD_TO_CART, clock, None, extra.id)
                lines.append(extra)
        delay = (
            timedelta(minutes=rng.randint(35, 55))
            if s.kind == "late_order"
            else timedelta(minutes=rng.randint(2, 25))
        )
        created_at = min(clock + delay, self.end - timedelta(minutes=5))
        self._order(s, restaurant, lines, created_at, order_index, last_orders)
        self._end_session(s, created_at)

    def _end_session(self, s: PlannedSession, clock: datetime) -> None:
        if self.rng.random() < 0.8:
            self._event(s, EventType.SESSION_END, clock + timedelta(minutes=self.rng.randint(1, 6)))

    # ---- đơn hàng
    def _order(
        self,
        s: PlannedSession,
        restaurant_id: int,
        lines: list[MenuItem],
        created_at: datetime,
        order_index: int,
        last_orders: int,
    ) -> None:
        rng = self.rng
        quantities = [rng.choices([1, 2, 3], weights=[70, 22, 8])[0] for _ in lines]
        total = sum(q * item.price for q, item in zip(quantities, lines, strict=True))
        payload = json.dumps(
            dict(
                restaurant_id=restaurant_id,
                items=[[item.id, q] for item, q in zip(lines, quantities, strict=True)],
            ),
            sort_keys=True,
        )
        order = Order(
            user_id=s.customer.id,
            restaurant_id=restaurant_id,
            total=total,
            delivery_address=f"Địa chỉ mô phỏng số {rng.randint(1, 200)}, Đống Đa, Hà Nội",
            latitude=CENTER[0] + rng.uniform(-0.01, 0.01),
            longitude=CENTER[1] + rng.uniform(-0.01, 0.01),
            session_id=s.session_id,
            idempotency_key=_uuid4(rng),
            payload_hash=hashlib.sha256(payload.encode()).hexdigest(),
            is_simulated=True,
            created_at=created_at,
        )
        self.db.add(order)
        self.db.flush()
        self.counts["orders"] += 1
        for item, quantity in zip(lines, quantities, strict=True):
            self.db.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=item.id,
                    quantity=quantity,
                    snapshot_price=item.price,
                    snapshot_name=item.name,
                )
            )
            self.counts["order_items"] += 1

        # 4 đơn cuối đang xử lý để màn hình chủ quán có đơn "đang chạy".
        remaining = last_orders - order_index
        if remaining <= 4:
            final = (
                OrderStatus.PENDING,
                OrderStatus.CONFIRMED,
                OrderStatus.PREPARING,
                OrderStatus.DELIVERING,
            )[remaining - 1]
        else:
            final = rng.choices(
                [OrderStatus.COMPLETED, OrderStatus.CANCELLED, OrderStatus.REJECTED],
                weights=[82, 10, 8],
            )[0]
        order.status = final
        vendor = self.owner[restaurant_id]
        steps: list[tuple[OrderStatus, int, str | None]] = [
            (OrderStatus.PENDING, s.customer.id, None)
        ]
        if final == OrderStatus.CANCELLED:
            steps.append((OrderStatus.CANCELLED, s.customer.id, rng.choice(CANCEL_REASONS)))
        elif final == OrderStatus.REJECTED:
            steps.append((OrderStatus.REJECTED, vendor, rng.choice(REJECT_REASONS)))
        else:
            flow = [
                OrderStatus.CONFIRMED,
                OrderStatus.PREPARING,
                OrderStatus.DELIVERING,
                OrderStatus.COMPLETED,
            ]
            for status in flow[: flow.index(final) + 1] if final in flow else []:
                steps.append((status, vendor, None))
        at = created_at
        for index, (status, actor, reason) in enumerate(steps):
            if index:
                at = min(at + timedelta(minutes=rng.randint(2, 15)), self.end)
            self.db.add(
                OrderStatusHistory(
                    order_id=order.id, status=status, actor_id=actor, reason=reason, created_at=at
                )
            )
            self.counts["history"] += 1
        if final == OrderStatus.COMPLETED:
            self.db.flush()
            self._reviews(order, lines, at)

    def _reviews(self, order: Order, lines: list[MenuItem], completed_at: datetime) -> None:
        rng = self.rng
        quality = self.quality[order.restaurant_id]
        for item in lines:
            if rng.random() > 0.55:
                continue
            weights = [3, 5, 12, 35 * quality, 45 * quality]
            rating = rng.choices([1, 2, 3, 4, 5], weights=weights)[0]
            created = min(completed_at + timedelta(hours=rng.randint(1, 48)), self.end)
            self.db.add(
                Review(
                    order_id=order.id,
                    menu_item_id=item.id,
                    user_id=order.user_id,
                    rating=rating,
                    comment=rng.choice(REVIEW_TEXT[rating]),
                    is_simulated=True,
                    created_at=created,
                )
            )
            self.counts["reviews"] += 1


def generate(db: Session, seed: int, end: datetime) -> tuple[dict, list[dict]]:
    """Caller quản lý transaction. Trả về (số bản ghi đã tạo, tài khoản mới)."""
    if db.scalar(select(func.count()).select_from(_sample_customer_query().subquery())):
        raise RuntimeError("Bộ dữ liệu mẫu BI đã tồn tại; chạy lại với --reset để sinh lại.")
    records = json.loads(DATA.read_text(encoding="utf-8"))["restaurants"]
    floors = {
        model.__tablename__: db.scalar(select(func.max(model.id))) or 0
        for model in (User, Restaurant, MenuItem)
    }
    restaurants, vendor_accounts = seed_hanoi(db, records, floors)
    _sync_postgres_sequences(db)
    accounts = [dict(a, role="vendor") for a in vendor_accounts]
    rng = random.Random(seed)
    generator = Generator(db, rng, end)
    customers = generator.customers(accounts)
    sessions = generator.plan(customers)
    order_index = 0
    for s in sessions:
        if s.kind != "browse":
            order_index += 1
        generator.run_session(s, order_index, ORDERS)
    db.flush()
    _sync_postgres_sequences(db)
    return dict(restaurants_seed=restaurants, **generator.counts), accounts


def _parse_args(now: datetime, argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="Xóa bộ mẫu BI cũ trước khi sinh.")
    parser.add_argument("--seed", type=int, default=2026, help="Hạt giống ngẫu nhiên.")
    cutoff = parser.add_mutually_exclusive_group()
    cutoff.add_argument(
        "--end-date",
        type=date.fromisoformat,
        help="Ngày cuối (YYYY-MM-DD) lúc 23 giờ Việt Nam, tối đa đến hiện tại.",
    )
    cutoff.add_argument(
        "--end-at",
        type=datetime.fromisoformat,
        help="Mốc kết thúc có múi giờ, ví dụ 2026-12-05T13:42:52+07:00.",
    )
    args = parser.parse_args(argv)
    if args.end_at is not None:
        if args.end_at.tzinfo is None:
            parser.error("--end-at cần có múi giờ, ví dụ +07:00 hoặc Z.")
        args.end_at = args.end_at.astimezone(UTC)
        if args.end_at > now:
            parser.error("--end-at không được ở tương lai.")
    elif args.end_date is not None:
        args.end_at = min(now, datetime.combine(args.end_date, time(23, 0), VN).astimezone(UTC))
    else:
        args.end_at = now
    return args


def main() -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    args = _parse_args(now)

    with SessionLocal.begin() as db:
        removed = reset_sample(db) if args.reset else {}
        created, accounts = generate(db, args.seed, args.end_at)

    folder = ROOT / ".runtime/local"
    folder.mkdir(parents=True, exist_ok=True)
    receipt = folder / f"bi-sample-accounts-{now.strftime('%Y%m%d-%H%M%S')}.json"
    receipt.write_text(
        json.dumps(
            dict(
                data_kind="simulated_bi_sample",
                seed=args.seed,
                end_at=args.end_at.isoformat(),
                warning="Dữ liệu mô phỏng (is_simulated = TRUE), không phải giao dịch thật.",
                removed=removed,
                created=created,
                accounts=accounts,
            ),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("Đã xóa:", removed)
    print("Đã tạo:", created)
    print("Tài khoản thử (mật khẩu):", receipt)


if __name__ == "__main__":
    main()
