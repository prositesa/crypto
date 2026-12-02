"""Static-only receipt for the one released power-admission regression path."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-power-admission-test/CRYPTO")
CACHE = Path(__file__).resolve().parent
BASE = "82462c71d58aef4ff2b54ddc5c3e576445e2bdef"
TARGET = "tests/unit/service/test_power_records_binding.py"
APP = "src/trader/sys/service/app.py"
RECEIPT = CACHE / "static.json"


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True
    ).stdout


def check(label: str, command: list[str]) -> dict[str, object]:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    return {
        "label": label,
        "command": command,
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["--finalize"]:
        record = json.loads(RECEIPT.read_text(encoding="utf-8"))
        current = (ROOT / TARGET).read_bytes()
        assert hashlib.sha256(current).hexdigest() == record["test_sha256"]
        record["committed_head"] = git("rev-parse", "HEAD").decode().strip()
        record["worktree_status"] = git("status", "--short").decode()
        record["committed_paths"] = git(
            "diff", "--name-only", BASE, "HEAD"
        ).decode().splitlines()
        assert record["committed_paths"] == [TARGET]
        assert not record["worktree_status"]
        RECEIPT.write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        print(record["committed_head"])
        return

    assert git("rev-parse", "HEAD").decode().strip() == BASE
    assert git("diff", "--name-only").decode().splitlines() == [TARGET]
    assert not git("diff", "--cached", "--name-only").strip()
    data = (ROOT / TARGET).read_bytes()
    tree = ast.parse(data, filename=TARGET)
    compile(tree, TARGET, "exec")
    frozen_app = (ROOT / APP).read_bytes()
    base_app = git("show", f"{BASE}:{APP}")
    assert frozen_app == base_app
    ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
    mypy = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe"
    checks = [
        check("ruff", [ruff, "check", "--no-cache", TARGET]),
        check("ruff-format", [ruff, "format", "--check", "--no-cache", TARGET]),
        check(
            "mypy",
            [
                mypy,
                "--strict",
                "--follow-imports=silent",
                "--no-incremental",
                "--cache-dir",
                str(CACHE / "mypy-cache"),
                TARGET,
            ],
        ),
        check("diff-check", ["git", "diff", "--check"]),
    ]
    record = {
        "utc": datetime.now(UTC).isoformat(),
        "root": str(ROOT),
        "base_head": BASE,
        "scope": [TARGET],
        "test_sha256": hashlib.sha256(data).hexdigest(),
        "ast": "PASS",
        "compile": "PASS (compile only; no import or execution)",
        "test_count_source": sum(
            isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
            for node in tree.body
        ),
        "frozen_app": {
            "path": APP,
            "sha256": hashlib.sha256(frozen_app).hexdigest(),
            "base_blob": git("rev-parse", f"{BASE}:{APP}").decode().strip(),
            "unchanged": True,
        },
        "checks": checks,
        "causal_control": {
            "records": "actual PowerRecords over original validated Store/Core directory",
            "clock": "explicit ManualClock-backed PowerClock test port; Core uses SystemClock",
            "positive": "actual alive write with delegated native file+directory fsync",
            "failure": "actual SQLite missing-table SELECT on original Core worker through actual bound runtime_failed",
            "ordering": "retain actual error's receive callback; original failure publication visible while stopping=False",
            "negative": "advance by configured precision; next due real power_tick has no fsync or alive bytes/stat/name change before callback",
            "cleanup": "release held callback in finally; actual resource/bootstrap/Store joins with FUNCTIONAL_JOURNAL_WAIT_MS bounds",
        },
        "tests": "UNRUN: Windows static-only; no pytest/product probe/Linux/native/SSH/sync",
        "qualification": "regression source only; no IOERR/FULL, native clock, PAPER or phase acceptance",
    }
    RECEIPT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    for result in checks:
        print(result["label"], result["exit_code"], result["stdout"], result["stderr"])
    if any(result["exit_code"] for result in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
