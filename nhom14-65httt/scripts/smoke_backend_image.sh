#!/usr/bin/env bash
set -euo pipefail

DEFAULT_IMAGE="nhom14-65httt-backend:latest"
IMAGE="${1:-$DEFAULT_IMAGE}"
CONTAINER_NAME="viviet-backend-smoke-$$"

cleanup() {
  docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

if ! command -v docker >/dev/null 2>&1; then
  echo "[FAIL] Docker CLI khong ton tai trong PATH." >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "[FAIL] Khong ket noi duoc Docker Engine. Hay kiem tra Docker Desktop da khoi dong." >&2
  exit 1
fi

if ! docker image inspect "${IMAGE}" >/dev/null 2>&1; then
  echo "[FAIL] Khong tim thay Docker image '${IMAGE}'." >&2
  echo "       Hay chay 'docker compose build backend' tu thu muc nhom14-65httt/ truoc khi chay smoke test." >&2
  exit 1
fi

echo "Running backend Docker image smoke tests for: ${IMAGE}"

docker run \
  --rm \
  --init \
  --interactive \
  --name "${CONTAINER_NAME}" \
  --network none \
  "${IMAGE}" \
  python - <<'PYEOF'
import importlib
import json
import os
import pwd
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

EXPECTED_UID = 10001
EXPECTED_GID = 10001
EXPECTED_USER = "appuser"
EXPECTED_DATA_DIR = Path("/data")

REQUIRED_MODULES = (
    "fastapi",
    "sqlalchemy",
    "psycopg2",
    "alembic",
    "uvicorn",
)

REQUIRED_READABLE_FILES = (
    Path("/app/app/main.py"),
    Path("/app/app/config.py"),
    Path("/app/requirements.txt"),
    Path("/app/alembic.ini"),
    Path("/app/alembic/versions/001_initial_schema.py"),
    Path("/data/seed/canonical_dishes.json"),
)

FORBIDDEN_DIR_NAMES = frozenset(
    {
        ".git",
        ".vscode",
        ".idea",
        ".runtime",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "htmlcov",
    }
)

FORBIDDEN_EXACT_PATHS = (Path("/app/reports"),)

STARTUP_TIMEOUT_SECONDS = 15.0
POLL_INTERVAL_SECONDS = 0.25
REQUEST_TIMEOUT_SECONDS = 2.0
SHUTDOWN_TIMEOUT_SECONDS = 5.0


def fail(step: str, detail: str) -> None:
    print(f"[FAIL] {step}: {detail}", file=sys.stderr)
    sys.exit(1)


def check_runtime_user() -> None:
    step = "Runtime user"
    uid = os.getuid()
    gid = os.getgid()
    try:
        username = pwd.getpwuid(uid).pw_name
    except KeyError as exc:
        fail(step, f"Khong tim thay thong tin user cho UID {uid}: {exc}")

    if uid == 0 or gid == 0:
        fail(step, f"Container dang chay bang root (uid={uid}, gid={gid}).")
    if uid != EXPECTED_UID or gid != EXPECTED_GID or username != EXPECTED_USER:
        fail(
            step,
            f"Ky vong {EXPECTED_USER} ({EXPECTED_UID}:{EXPECTED_GID}), "
            f"thuc te {username} ({uid}:{gid}).",
        )
    print(f"[PASS] {step} ({username}, uid={uid}, gid={gid})")


def is_forbidden_file(name: str) -> bool:
    if name == ".env" or name.startswith(".env."):
        return True
    if name == ".coverage" or name.startswith(".coverage."):
        return True
    if name in {".DS_Store", "Thumbs.db"}:
        return True
    if name.endswith((".pyc", ".pyo", ".db", ".tsbuildinfo")):
        return True
    if ".db-" in name:
        return True
    return False


def check_dockerignore_exclusions() -> None:
    step = "Dockerignore exclusions"
    found: list[str] = []

    for forbidden_path in FORBIDDEN_EXACT_PATHS:
        if forbidden_path.exists():
            found.append(str(forbidden_path))

    for root_dir in (Path("/app"), Path("/data")):
        if not root_dir.is_dir():
            fail(step, f"Thu muc bat buoc khong ton tai: {root_dir}")
        for current_root, dirnames, filenames in os.walk(root_dir):
            root_path = Path(current_root)
            for dirname in list(dirnames):
                if dirname in FORBIDDEN_DIR_NAMES:
                    found.append(str(root_path / dirname))
                    dirnames.remove(dirname)
            for filename in filenames:
                if is_forbidden_file(filename):
                    found.append(str(root_path / filename))

    if found:
        sample = ", ".join(sorted(found)[:10])
        fail(step, f"Phat hien file/thu muc khong mong muon trong image: {sample}")
    print(f"[PASS] {step}")


def check_files_and_permissions() -> None:
    step = "Application files and permissions"
    for file_path in REQUIRED_READABLE_FILES:
        if not file_path.is_file():
            fail(step, f"Thieu file bat buoc: {file_path}")
        if not os.access(file_path, os.R_OK):
            fail(step, f"appuser khong co quyen doc file: {file_path}")

    main_file = Path("/app/app/main.py")
    if os.access(main_file, os.W_OK):
        fail(step, f"appuser khong duoc co quyen ghi vao {main_file} trong image doc lap.")

    print(f"[PASS] {step}")


def check_runtime_dependencies() -> None:
    step = "Runtime dependencies"
    pip_result = subprocess.run(
        [sys.executable, "-m", "pip", "check"],
        capture_output=True,
        text=True,
        check=False,
    )
    if pip_result.returncode != 0:
        output = (pip_result.stdout + "\n" + pip_result.stderr).strip()
        fail(step, f"pip check that bai (exit {pip_result.returncode}): {output}")

    for module_name in REQUIRED_MODULES:
        try:
            importlib.import_module(module_name)
        except Exception as exc:
            fail(step, f"Khong import duoc module '{module_name}': {exc}")

    print(f"[PASS] {step}")


def check_application_configuration() -> None:
    step = "Application configuration"
    if os.environ.get("PYTHONDONTWRITEBYTECODE") != "1" or not sys.dont_write_bytecode:
        fail(step, "PYTHONDONTWRITEBYTECODE=1 chua co hieu luc.")

    if "/app" not in sys.path:
        sys.path.insert(0, "/app")

    try:
        from app.config import settings
        from app.main import app
    except Exception as exc:
        fail(step, f"Loi import app.config/app.main: {type(exc).__name__}: {exc}")

    if settings.DATA_DIR != EXPECTED_DATA_DIR:
        fail(step, f"DATA_DIR ky vong '{EXPECTED_DATA_DIR}', thuc te '{settings.DATA_DIR}'.")

    if settings.model_config.get("env_file") is not None:
        fail(step, "Settings trong Docker khong duoc tro vao file .env cuc bo.")

    if app is None:
        fail(step, "Doi tuong FastAPI app khong hop le.")

    print(f"[PASS] {step}")


def check_http_health_endpoint() -> None:
    step = "HTTP health endpoint"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd="/app",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error = "Chua nhan duoc phan hoi tu Uvicorn."
    health_ok = False

    try:
        while time.monotonic() < deadline:
            exit_code = proc.poll()
            if exit_code is not None:
                logs = proc.stdout.read().strip() if proc.stdout else ""
                fail(step, f"Uvicorn thoat som voi ma {exit_code}. Log: {logs[-500:]}")

            try:
                with urllib.request.urlopen(
                    "http://127.0.0.1:8000/health",
                    timeout=REQUEST_TIMEOUT_SECONDS,
                ) as response:
                    status_code = response.status
                    body = response.read().decode("utf-8")
                if status_code != 200:
                    fail(step, f"HTTP status ky vong 200, thuc te {status_code}.")
                payload = json.loads(body)
                if payload != {"status": "ok"}:
                    fail(step, f"JSON phan hoi khong khop: {payload!r}.")
                health_ok = True
                break
            except (urllib.error.URLError, OSError) as exc:
                last_error = str(exc)
                time.sleep(POLL_INTERVAL_SECONDS)
            except json.JSONDecodeError as exc:
                fail(step, f"Phan hoi /health khong phai JSON hop le: {exc}")

        if not health_ok:
            fail(
                step,
                f"Qua thoi gian cho {STARTUP_TIMEOUT_SECONDS}s khi kiem tra /health: {last_error}",
            )
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)
        if proc.stdout is not None:
            proc.stdout.close()

    print(f"[PASS] {step}")


def main() -> None:
    check_runtime_user()
    check_dockerignore_exclusions()
    check_files_and_permissions()
    check_runtime_dependencies()
    check_application_configuration()
    check_http_health_endpoint()
    print("Backend Docker image smoke tests passed.")


if __name__ == "__main__":
    main()
PYEOF
