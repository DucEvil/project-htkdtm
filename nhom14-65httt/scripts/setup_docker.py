"""Tạo cấu hình lần đầu cho Compose, giữ nguyên tệp của lần chạy trước."""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def setup(root: Path) -> None:
    env = root / ".env"
    if not env.exists():
        template = (root / ".env.example").read_text(encoding="utf-8")
        template = template.replace(
            "POSTGRES_PASSWORD=\n", f"POSTGRES_PASSWORD={secrets.token_hex(32)}\n"
        )
        template = template.replace(
            "SECRET_KEY=changeme-generate-a-random-secret-key",
            f"SECRET_KEY={secrets.token_hex(48)}",
        )
        with env.open("x", encoding="utf-8") as config:
            config.write(template)
        env.chmod(0o600)
    directory = root / ".runtime" / "superset"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ("key", "metadata", "reader", "admin"):
        path = directory / name
        if not path.exists():
            with path.open("x", encoding="ascii") as out:
                out.write(secrets.token_urlsafe(48 if name == "key" else 24))
            # Trên Linux, các file được mount vào container chạy bằng user superset.
            # Thư mục cha 0700 giới hạn quyền truy cập trên host.
            path.chmod(0o444)


if __name__ == "__main__":
    setup(ROOT)
    print("Superset admin password file: .runtime/superset/admin")
