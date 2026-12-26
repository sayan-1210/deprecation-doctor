"""Cross-platform task runner matching Makefile targets."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"


def _run(cmd: list[str], cwd: Path = ROOT) -> None:
    print(f"> {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, cwd=cwd, check=False)  # noqa: S603
    if result.returncode != 0:
        sys.exit(result.returncode)


def _uv_cmd(*args: str) -> list[str]:
    return [sys.executable, "-m", "uv", *args]


def _npm_bin() -> str:
    return "npm.cmd" if os.name == "nt" else "npm"


def _load_dotenv_into_env() -> None:
    """Load key=value lines from .env into os.environ without printing values."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def task_setup() -> None:
    _run(_uv_cmd("sync", "--group", "dev", "--group", "ingest"))
    if (FRONTEND_DIR / "package.json").exists():
        lockfile = FRONTEND_DIR / "package-lock.json"
        cmd = [_npm_bin(), "ci" if lockfile.exists() else "install"]
        _run(cmd, cwd=FRONTEND_DIR)


def task_dev() -> None:
    _load_dotenv_into_env()
    _run(
        _uv_cmd(
            "run",
            "uvicorn",
            "app.main:app",
            "--reload",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        )
    )


def task_test() -> None:
    _run(_uv_cmd("run", "pytest", "--cov=app", "--cov-report=term-missing"))
    if (FRONTEND_DIR / "package.json").exists():
        _run([_npm_bin(), "run", "test"], cwd=FRONTEND_DIR)


def task_lint() -> None:
    _run(_uv_cmd("run", "ruff", "check", "backend", "ingest", "evals", "tasks.py"))
    _run(_uv_cmd("run", "ruff", "format", "--check", "backend", "ingest", "evals", "tasks.py"))
    _run(_uv_cmd("run", "mypy", "--strict", "backend/app"))
    if (FRONTEND_DIR / "package.json").exists():
        _run([_npm_bin(), "run", "lint"], cwd=FRONTEND_DIR)
        _run([_npm_bin(), "run", "typecheck"], cwd=FRONTEND_DIR)


def task_security() -> None:
    _run(_uv_cmd("run", "bandit", "-r", "backend/app", "ingest", "-c", "pyproject.toml"))
    _run(_uv_cmd("run", "pip-audit"))
    if (FRONTEND_DIR / "package.json").exists():
        _run([_npm_bin(), "audit", "--audit-level=high"], cwd=FRONTEND_DIR)


def task_ingest() -> None:
    _load_dotenv_into_env()
    _run(_uv_cmd("run", "--group", "ingest", "python", "-m", "ingest"))


def task_evals() -> None:
    _load_dotenv_into_env()
    _run(_uv_cmd("run", "--group", "ingest", "python", "-m", "evals.runner"))


def task_build() -> None:
    if (FRONTEND_DIR / "package.json").exists():
        _run([_npm_bin(), "run", "build"], cwd=FRONTEND_DIR)
    else:
        print("frontend/package.json not present yet; skipping frontend build.")


TARGETS = {
    "setup": task_setup,
    "dev": task_dev,
    "test": task_test,
    "lint": task_lint,
    "security": task_security,
    "ingest": task_ingest,
    "evals": task_evals,
    "build": task_build,
}


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in TARGETS:
        print(f"Usage: python tasks.py [{'|'.join(TARGETS)}]", file=sys.stderr)
        sys.exit(2)
    TARGETS[sys.argv[1]]()


if __name__ == "__main__":
    main()
