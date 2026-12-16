.PHONY: help dev dev-db dev-bi stop smoke-backend smoke-compose migrate migrate-new migrate-check migrate-status \
        seed seed-bi seed-bi-reset bi-sample etl-all load-vifoodrec test test-infra test-readiness test-postgres \
        test-postgres-schema test-postgres-orders test-postgres-reviews test-postgres-preferences \
        test-postgres-tracking test-postgres-auth test-postgres-core test-postgres-all \
        etl benchmark benchmark-api lint-backend lint-frontend install-backend install-frontend build-frontend

PYTHON ?= python
BASH ?= bash
IMAGE ?=

POSTGRES_INFRA_TESTS := tests/test_postgresql_connection.py tests/test_postgresql_readiness.py
POSTGRES_SCHEMA_TESTS := tests/test_postgresql_fixture.py tests/test_postgresql_migrations.py tests/test_postgresql_constraints.py
POSTGRES_ORDER_TESTS := tests/test_postgresql_order_idempotency.py tests/test_postgresql_order_transitions.py
POSTGRES_REVIEW_TESTS := tests/test_postgresql_reviews_concurrency.py
POSTGRES_PREFERENCE_TESTS := tests/test_postgresql_preferences_concurrency.py
POSTGRES_TRACKING_TESTS := tests/test_postgresql_tracking_concurrency.py
POSTGRES_AUTH_TESTS := tests/test_postgresql_auth_registration.py
POSTGRES_CORE_TESTS := $(POSTGRES_SCHEMA_TESTS) $(POSTGRES_ORDER_TESTS) $(POSTGRES_REVIEW_TESTS) $(POSTGRES_PREFERENCE_TESTS) $(POSTGRES_TRACKING_TESTS)
POSTGRES_ALL_TESTS := $(POSTGRES_INFRA_TESTS) $(POSTGRES_CORE_TESTS) $(POSTGRES_AUTH_TESTS)

help: ## Hiển thị trợ giúp
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-26s\033[0m %s\n", $$1, $$2}'

# --- Docker ---
dev: ## Khởi động toàn bộ (DB + backend + frontend)
	docker compose up --build

dev-db: ## Chỉ khởi động PostgreSQL
	docker compose up db -d

dev-bi: ## Chạy cả ứng dụng và dashboard Superset
	$(PYTHON) scripts/setup_docker.py
	docker compose --profile bi up -d --build --wait --wait-timeout 240

stop: ## Dừng các container Vị Việt, giữ volume PostgreSQL
	docker compose --profile bi down

smoke-backend: ## Chạy smoke test cho backend Docker image (IMAGE=tên_image)
	$(BASH) scripts/smoke_backend_image.sh "$(IMAGE)"

smoke-compose: ## Chạy smoke test tích hợp Docker Compose đang chạy
	$(BASH) scripts/smoke_compose.sh

# --- Backend (migration/seed dùng container; cài đặt/test dùng môi trường local) ---
install-backend: ## Cài gói Python
	cd src/backend && $(PYTHON) -m pip install -r requirements.txt -r requirements-dev.txt

migrate: ## Chạy migration lên bản mới nhất
	docker compose exec backend alembic upgrade head

migrate-new: ## Tạo migration mới (msg="mô tả")
	$(if $(strip $(msg)),docker compose exec backend alembic revision --autogenerate -m '$(subst ','\'',$(strip $(msg)))',$(error Thieu tham so msg. Cach dung: make migrate-new msg="add order index"))

migrate-check: ## Kiểm tra schema hiện tại so với models
	docker compose exec backend alembic check

migrate-status: ## Xem revision hiện tại của cơ sở dữ liệu
	docker compose exec backend alembic current

seed: ## Nạp dữ liệu mẫu
	$(if $(wildcard src/backend/scripts/seed.py src/backend/scripts/seed/__init__.py),docker compose exec backend python -m scripts.seed,$(error Module scripts.seed chua ton tai trong src/backend/scripts/. Khong the chay seed))

seed-bi: ## Sinh dữ liệu mẫu BI (30 khách, 100 đơn, gợi ý, đánh giá; is_simulated = TRUE)
	docker compose exec backend python -m scripts.seed_bi_sample

seed-bi-reset: ## Xóa bộ mẫu BI cũ rồi sinh lại
	docker compose exec backend python -m scripts.seed_bi_sample --reset

bi-sample: ## Dựng dashboard Superset trên database riêng gồm 100 đơn mô phỏng
	docker compose --profile bi up -d --build --wait --wait-timeout 240
	docker compose exec -T backend python -m scripts.prepare_bi_sample
	docker compose --profile bi run --rm --no-deps superset-init python /app/viviet/bootstrap.py --sample

load-vifoodrec: ## Nhập dữ liệu ViFoodRec (input="đường_dẫn")
	$(if $(strip $(input)),$(if $(wildcard src/backend/scripts/load_vifoodrec.py src/backend/scripts/load_vifoodrec/__init__.py),docker compose exec backend python -m scripts.load_vifoodrec '$(subst ','\'',$(strip $(input)))',$(error Module scripts.load_vifoodrec chua ton tai trong src/backend/scripts/. Khong the chay load-vifoodrec)),$(error Thieu tham so input. Cach dung: make load-vifoodrec input="path/to/vifoodrec"))

test: ## Chạy toàn bộ test backend
	cd src/backend && $(PYTHON) -m pytest tests/ -v

test-infra: ## Chạy kiểm thử hạ tầng backend (không cần PostgreSQL/Docker)
	cd src/backend && $(PYTHON) -m pytest tests/test_config.py tests/test_health.py tests/test_readiness.py tests/test_database_timeout.py -q

test-readiness: ## Chạy kiểm thử database readiness (unit và API)
	cd src/backend && $(PYTHON) -m pytest tests/test_readiness.py -q

test-postgres: ## Chạy kiểm thử tích hợp PostgreSQL hạ tầng (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_INFRA_TESTS) -q

test-postgres-schema: ## Chạy kiểm thử fixture, Alembic migration và constraints trên PostgreSQL 16 (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_SCHEMA_TESTS) -q

test-postgres-orders: ## Chạy kiểm thử Order idempotency và state transitions trên PostgreSQL 16 (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_ORDER_TESTS) -q

test-postgres-reviews: ## Chạy kiểm thử Reviews concurrency trên PostgreSQL 16 (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_REVIEW_TESTS) -q

test-postgres-preferences: ## Chạy kiểm thử Preferences concurrency trên PostgreSQL 16 (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_PREFERENCE_TESTS) -q

test-postgres-tracking: ## Chạy kiểm thử Tracking transaction và concurrency trên PostgreSQL 16 (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_TRACKING_TESTS) -q

test-postgres-auth: ## Chạy kiểm thử đăng ký tài khoản đồng thời và rollback trên PostgreSQL 16 (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_AUTH_TESTS) -q

test-postgres-core: ## Chạy toàn bộ 8 bộ kiểm thử Backend Core trên PostgreSQL 16 (opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_CORE_TESTS) -q

test-postgres-all: ## Chạy toàn bộ 11 bộ kiểm thử PostgreSQL (hạ tầng + Backend Core + Auth, opt-in)
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m pytest $(POSTGRES_ALL_TESTS) -q

etl: ## Chạy ETL
	$(if $(wildcard src/backend/app/etl/run_etl.py src/backend/app/etl/run_etl/__init__.py),docker compose exec backend python -m app.etl.run_etl,$(error Module app.etl.run_etl chua ton tai trong src/backend/app/etl/. Khong the chay etl))

etl-all: ## Chạy ETL, KPI tính cả dữ liệu mô phỏng
	docker compose exec backend python -m app.etl.run_etl --include-simulated

benchmark: ## Kiểm tra Precision@5 mô phỏng và đo độ trễ trong bộ nhớ
	cd src/backend && $(PYTHON) scripts/benchmark_recommendation.py

benchmark-api: ## Đo 100 yêu cầu HTTP với 10 khách đồng thời trên PostgreSQL 16 tạm
	cd src/backend && RUN_POSTGRES_TESTS=1 $(PYTHON) -m scripts.benchmark_recommendation --api

lint-backend: ## Kiểm tra lint backend
	cd src/backend && $(PYTHON) -m ruff check . && $(PYTHON) -m ruff format --check .

# --- Frontend (chạy ngoài Docker) ---
install-frontend: ## Cài gói npm
	cd src/frontend && npm install

lint-frontend: ## Kiểm tra lint frontend
	cd src/frontend && npm run lint

build-frontend: ## Build frontend production
	cd src/frontend && npm run build
