#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

READY_TIMEOUT_SECONDS=30
POLL_INTERVAL_SECONDS=2

fail() {
  echo "[FAIL] $1" >&2
  exit 1
}

# --- 1. Docker environment and Compose configuration ---

if ! command -v docker >/dev/null 2>&1; then
  fail "Docker environment: Docker CLI khong ton tai trong PATH."
fi

if ! docker info >/dev/null 2>&1; then
  fail "Docker environment: Khong ket noi duoc Docker Engine. Hay kiem tra Docker Desktop da khoi dong."
fi

if ! docker compose version >/dev/null 2>&1; then
  fail "Docker environment: Docker Compose V2 khong kha dung."
fi
echo "[PASS] Docker environment"

if ! docker compose config --quiet >/dev/null 2>&1; then
  fail "Docker Compose configuration: 'docker compose config --quiet' that bai. Kiem tra docker-compose.yml va bien moi truong trong .env."
fi
echo "[PASS] Docker Compose configuration"

# --- 2. Service readiness (db, backend, frontend) ---

get_container_id() {
  local service="$1"
  local cid
  cid="$(docker compose ps -q "${service}" 2>/dev/null | tr -d '\r' | head -n 1 || true)"
  if [[ -z "${cid}" ]]; then
    fail "Service '${service}': khong tim thay container dang chay. Hay chay 'docker compose up -d' tu thu muc nhom14-65httt/."
  fi
  printf '%s' "${cid}"
}

wait_service_healthy() {
  local service="$1"
  local label="$2"
  local cid="$3"
  local elapsed=0
  local inspect_out status health

  while true; do
    inspect_out="$(docker inspect --format '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "${cid}" 2>/dev/null | tr -d '\r' || true)"
    status="${inspect_out%%|*}"
    health="${inspect_out#*|}"

    if [[ "${status}" != "running" ]]; then
      fail "${label}: container '${service}' dang o trang thai '${status:-unknown}' (khong phai running). Hay chay 'docker compose up -d'."
    fi

    if [[ "${health}" == "healthy" ]]; then
      echo "[PASS] ${label}"
      return 0
    fi

    if [[ "${health}" == "unhealthy" ]]; then
      fail "${label}: container '${service}' o trang thai unhealthy."
    fi

    if [[ "${health}" == "none" ]]; then
      fail "${label}: container '${service}' khong co healthcheck."
    fi

    if (( elapsed >= READY_TIMEOUT_SECONDS )); then
      fail "${label}: container '${service}' van o trang thai '${health}' sau ${READY_TIMEOUT_SECONDS}s."
    fi

    sleep "${POLL_INTERVAL_SECONDS}"
    elapsed=$((elapsed + POLL_INTERVAL_SECONDS))
  done
}

check_service_running() {
  local service="$1"
  local label="$2"
  local cid="$3"
  local status
  status="$(docker inspect --format '{{.State.Status}}' "${cid}" 2>/dev/null | tr -d '\r' || true)"
  if [[ "${status}" != "running" ]]; then
    fail "${label}: container '${service}' dang o trang thai '${status:-unknown}' (khong phai running). Hay chay 'docker compose up -d'."
  fi
  echo "[PASS] ${label}"
}

DB_CID="$(get_container_id "db")"
BACKEND_CID="$(get_container_id "backend")"
FRONTEND_CID="$(get_container_id "frontend")"

wait_service_healthy "db" "PostgreSQL service healthy" "${DB_CID}"
wait_service_healthy "backend" "Backend service healthy" "${BACKEND_CID}"
check_service_running "frontend" "Frontend service running" "${FRONTEND_CID}"

# --- 3. PostgreSQL configuration consistency ---

get_container_env_var() {
  local cid="$1"
  local target="$2"
  local line
  while IFS= read -r line; do
    line="${line%$'\r'}"
    if [[ "${line}" == "${target}="* ]]; then
      printf '%s' "${line#*=}"
      return 0
    fi
  done < <(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "${cid}")
  return 1
}

check_postgres_config_consistency() {
  local var db_val be_val be_host be_port

  for var in POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD; do
    db_val="$(get_container_env_var "${DB_CID}" "${var}" || true)"
    be_val="$(get_container_env_var "${BACKEND_CID}" "${var}" || true)"

    if [[ -z "${db_val}" || -z "${be_val}" ]]; then
      unset db_val be_val
      fail "PostgreSQL configuration consistency: bien ${var} bi thieu hoac rong o service db/backend."
    fi

    if [[ "${db_val}" != "${be_val}" ]]; then
      unset db_val be_val
      fail "PostgreSQL configuration consistency: MISMATCH bien ${var} giua service db va backend."
    fi
  done
  unset db_val be_val

  be_host="$(get_container_env_var "${BACKEND_CID}" "POSTGRES_HOST" || true)"
  be_port="$(get_container_env_var "${BACKEND_CID}" "POSTGRES_PORT" || true)"

  if [[ "${be_host}" != "db" ]]; then
    fail "PostgreSQL configuration consistency: backend POSTGRES_HOST ky vong 'db', thuc te '${be_host:-<empty>}'."
  fi

  if [[ "${be_port}" != "5432" ]]; then
    fail "PostgreSQL configuration consistency: backend POSTGRES_PORT ky vong '5432', thuc te '${be_port:-<empty>}'."
  fi

  echo "[PASS] PostgreSQL configuration consistency (MATCH)"
}

check_postgres_config_consistency

# --- 4. Backend user, PostgreSQL connection, identity, and HTTP health ---

docker compose exec -T backend python - <<'PYEOF'
import json
import os
import pwd
import signal
import sys
import urllib.error
import urllib.request

from sqlalchemy import text

from app.config import settings
from app.database import engine

EXPECTED_UID = 10001
EXPECTED_GID = 10001
EXPECTED_USER = "appuser"
DB_OP_TIMEOUT_SECONDS = 15
QUERY_TIMEOUT_MS = 5000
HTTP_TIMEOUT_SECONDS = 5.0


def fail(step: str, detail: str) -> None:
    print(f"[FAIL] {step}: {detail}", file=sys.stderr)
    sys.exit(1)


def _on_timeout(_signum, _frame):
    raise TimeoutError(f"Qua thoi gian cho {DB_OP_TIMEOUT_SECONDS}s khi ket noi/truy van PostgreSQL.")


def check_backend_user() -> None:
    step = "Backend non-root user"
    uid = os.getuid()
    gid = os.getgid()
    try:
        username = pwd.getpwuid(uid).pw_name
    except KeyError as exc:
        fail(step, f"Khong xac dinh duoc user cho UID {uid}: {exc}")

    if uid == 0 or gid == 0:
        fail(step, f"Backend container dang chay bang root (uid={uid}, gid={gid}).")
    if uid != EXPECTED_UID or gid != EXPECTED_GID or username != EXPECTED_USER:
        fail(
            step,
            f"Ky vong {EXPECTED_USER} ({EXPECTED_UID}:{EXPECTED_GID}), "
            f"thuc te {username} ({uid}:{gid}).",
        )
    print(f"[PASS] {step}")


def check_postgres_connection_and_identity() -> None:
    step_conn = "PostgreSQL connection and SELECT 1"
    step_id = "Database identity"

    if engine.dialect.name != "postgresql":
        fail(step_conn, f"Dialect khong phai postgresql (thuc te: {engine.dialect.name}).")

    if settings.POSTGRES_HOST != "db" or settings.POSTGRES_PORT != 5432:
        fail(
            step_conn,
            f"Settings khong tro dung db:5432 (thuc te: {settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}).",
        )

    previous_handler = signal.signal(signal.SIGALRM, _on_timeout)
    signal.alarm(DB_OP_TIMEOUT_SECONDS)
    try:
        with engine.connect() as conn:
            conn.execute(text(f"SET statement_timeout = {QUERY_TIMEOUT_MS}"))
            select_one = conn.execute(text("SELECT 1")).scalar_one()
            if select_one != 1:
                fail(step_conn, f"SELECT 1 tra ve gia tri khong mong doi: {select_one!r}.")
            print(f"[PASS] {step_conn}")

            db_name, db_user = conn.execute(
                text("SELECT current_database(), current_user")
            ).one()
            if db_name != settings.POSTGRES_DB or db_user != settings.POSTGRES_USER:
                fail(
                    step_id,
                    "current_database()/current_user khong khop voi POSTGRES_DB/POSTGRES_USER cua Settings.",
                )
            print(f"[PASS] {step_id}")
    except TimeoutError as exc:
        fail(step_conn, str(exc))
    except Exception as exc:
        fail(step_conn, f"Loi ket noi hoac truy van PostgreSQL: {type(exc).__name__}")
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)
        engine.dispose()


def check_backend_http_health() -> None:
    step = "Backend HTTP health endpoint"
    try:
        with urllib.request.urlopen(
            "http://127.0.0.1:8000/health",
            timeout=HTTP_TIMEOUT_SECONDS,
        ) as response:
            status_code = response.status
            body = response.read().decode("utf-8")
    except (urllib.error.URLError, OSError) as exc:
        fail(step, f"Khong goi duoc GET http://127.0.0.1:8000/health: {exc}")

    if status_code != 200:
        fail(step, f"HTTP status ky vong 200, thuc te {status_code}.")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        fail(step, f"Phan hoi /health khong phai JSON hop le: {exc}")

    if payload != {"status": "ok"}:
        fail(step, f"JSON phan hoi khong khop: {payload!r}.")

    print(f"[PASS] {step}")


def check_backend_http_readiness() -> None:
    step = "Backend HTTP readiness endpoint"
    try:
        with urllib.request.urlopen(
            "http://127.0.0.1:8000/ready",
            timeout=HTTP_TIMEOUT_SECONDS,
        ) as response:
            status_code = response.status
            content_type = (response.headers.get("Content-Type") or "").lower()
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        exc.close()
        fail(step, f"HTTP status ky vong 200, thuc te {exc.code}.")
    except TimeoutError:
        fail(step, f"Qua thoi gian cho {HTTP_TIMEOUT_SECONDS}s khi goi GET /ready.")
    except (urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        if isinstance(reason, TimeoutError):
            fail(step, f"Qua thoi gian cho {HTTP_TIMEOUT_SECONDS}s khi goi GET /ready.")
        fail(step, f"Khong ket noi duoc GET http://127.0.0.1:8000/ready ({type(exc).__name__}).")

    if status_code != 200:
        fail(step, f"HTTP status ky vong 200, thuc te {status_code}.")

    if "application/json" not in content_type:
        fail(step, f"Content-Type khong phai application/json (thuc te: '{content_type}').")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        fail(step, "Phan hoi /ready khong phai JSON hop le.")

    if payload != {"status": "ready", "database": "ok"}:
        fail(step, "JSON phan hoi /ready khong khop contract mong doi.")

    print(f"[PASS] {step}")


def main() -> None:
    check_backend_user()
    check_postgres_connection_and_identity()
    check_backend_http_health()
    check_backend_http_readiness()


if __name__ == "__main__":
    main()
PYEOF

# --- 5. Frontend HTTP and Vite Proxy checks ---

docker compose exec -T frontend node - <<'JSEOF'
const HTTP_TIMEOUT_MS = 5000;

function fail(step, detail) {
  console.error(`[FAIL] ${step}: ${detail}`);
  process.exit(1);
}

async function checkFrontendHttp() {
  const step = "Frontend HTTP endpoint";
  let response;
  try {
    response = await fetch("http://127.0.0.1:5173/", {
      signal: AbortSignal.timeout(HTTP_TIMEOUT_MS),
    });
  } catch (err) {
    fail(step, `Khong goi duoc GET http://127.0.0.1:5173/: ${err.message}`);
  }

  if (response.status !== 200) {
    fail(step, `HTTP status ky vong 200, thuc te ${response.status}.`);
  }

  const contentType = (response.headers.get("content-type") || "").toLowerCase();
  const body = await response.text();
  const lowerBody = body.toLowerCase();
  if (!contentType.includes("text/html") && !lowerBody.includes("<!doctype html") && !lowerBody.includes("<html")) {
    fail(step, `Phan hoi khong phai HTML hop le (content-type='${contentType}').`);
  }

  console.log(`[PASS] ${step}`);
}

async function checkFrontendProxy() {
  const step = "Frontend-to-backend proxy";
  let response;
  try {
    response = await fetch("http://127.0.0.1:5173/health", {
      signal: AbortSignal.timeout(HTTP_TIMEOUT_MS),
    });
  } catch (err) {
    fail(step, `Khong goi duoc GET http://127.0.0.1:5173/health qua Vite proxy: ${err.message}`);
  }

  if (response.status !== 200) {
    fail(step, `HTTP status ky vong 200, thuc te ${response.status}.`);
  }

  let payload;
  try {
    payload = await response.json();
  } catch (err) {
    fail(step, `Phan hoi /health qua proxy khong phai JSON hop le: ${err.message}`);
  }

  if (!payload || payload.status !== "ok" || Object.keys(payload).length !== 1) {
    fail(step, `JSON phan hoi qua proxy khong khop: ${JSON.stringify(payload)}.`);
  }

  console.log(`[PASS] ${step}`);
}

(async () => {
  await checkFrontendHttp();
  await checkFrontendProxy();
})();
JSEOF

echo "Docker Compose integration smoke tests passed."
