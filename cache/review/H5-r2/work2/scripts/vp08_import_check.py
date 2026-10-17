"""VP-08 import check: every module of the pinned stack imports on this interpreter.

Source: research/runtime.md VP-08 ("import each module in a clean venv"), ARCHITECTURE.md
AR-RV-01 and AR-P-01 gate key ``vp08_pass``. Standard library only, so it can run in any venv.
It imports modules and reads package metadata; it creates no key, opens no file or socket and
reads no credential.

Run::

    .venv/Scripts/python.exe scripts/vp08_import_check.py [--dev] [--optional]

``--dev`` adds the test and analysis tools, ``--optional`` adds PySide6 (AR-T-11). The exit code is
1 if anything failed to import. Output is one JSON object.
"""

import argparse
import importlib
import importlib.metadata
import json
import platform
import sqlite3
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass

EXIT_FAILED = 1


@dataclass(frozen=True, slots=True)
class Target:
    """A module to import and the distribution whose version is reported."""

    module: str
    distribution: str


RUNTIME_TARGETS = (
    Target("pydantic", "pydantic"),
    Target("pydantic_core", "pydantic-core"),
    Target("sqlalchemy", "SQLAlchemy"),
    Target("sqlalchemy.engine", "SQLAlchemy"),
    Target("alembic", "alembic"),
    Target("alembic.config", "alembic"),
    Target("alembic.operations", "alembic"),
    Target("fastapi", "fastapi"),
    Target("starlette", "starlette"),
    Target("uvicorn", "uvicorn"),
    Target("websockets", "websockets"),
    Target("httpx2", "httpx2"),
    Target("mcp", "mcp"),
    Target("pywintypes", "pywin32"),
    Target("win32api", "pywin32"),
    Target("win32cred", "pywin32"),
    Target("cryptography", "cryptography"),
    Target("cryptography.hazmat.primitives.asymmetric.ed25519", "cryptography"),
    Target("cryptography.hazmat.primitives.asymmetric.rsa", "cryptography"),
    Target("numpy", "numpy"),
)
DEV_TARGETS = (
    Target("pytest", "pytest"),
    Target("hypothesis", "hypothesis"),
    Target("coverage", "coverage"),
    Target("pytest_cov", "pytest-cov"),
    Target("mypy.version", "mypy"),
    Target("importlinter", "import-linter"),
    Target("grimp", "grimp"),
    Target("setuptools", "setuptools"),
)
OPTIONAL_TARGETS = (
    Target("PySide6", "PySide6"),
    Target("PySide6.QtCore", "PySide6-Essentials"),
    Target("shiboken6", "shiboken6"),
)


def try_import(target: Target) -> dict[str, object]:
    """Import one module and report the outcome; never raises."""
    result: dict[str, object] = {**asdict(target), "ok": False}
    try:
        importlib.import_module(target.module)
        result["version"] = importlib.metadata.version(target.distribution)
        result["ok"] = True
    except Exception as exc:  # noqa: BLE001 - every failure is a finding, not a crash
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def run(targets: Sequence[Target]) -> dict[str, object]:
    """Import all targets and describe the interpreter."""
    results = [try_import(t) for t in targets]
    return {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "executable": sys.executable,
        "sqlite_library_version": sqlite3.sqlite_version,
        "all_ok": all(r["ok"] for r in results),
        "results": results,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--dev", action="store_true", help="also import the dev tools")
    parser.add_argument("--optional", action="store_true", help="also import PySide6")
    args = parser.parse_args(argv)
    targets = [
        *RUNTIME_TARGETS,
        *(DEV_TARGETS if args.dev else ()),
        *(OPTIONAL_TARGETS if args.optional else ()),
    ]
    report = run(targets)
    print(json.dumps(report, indent=2))
    return 0 if report["all_ok"] else EXIT_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
