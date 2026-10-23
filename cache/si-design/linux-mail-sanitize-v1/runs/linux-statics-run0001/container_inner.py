"""Inside the Linux runner image (no network, read-only tree): the statics or the mutation run.

Usage (the host runs it): /opt/venv/bin/python -I /control/container_inner.py statics|mutations

The read-only tree at /tree (the scratch copy: worktree plus this packet's sources) is copied to
/tmp/work without its .cache; nothing outside /tmp is written. The last stdout line is
``SI7_CACHE_RESULT {json}``.

* statics: ruff check, ruff format --check and mypy --strict on the packet's source and test
  folders, with the tree's pyproject.toml.
* mutations: /control/mutations.json lists each mutant (file, before, after, killer tests). The
  unmutated baseline must pass; each mutant replaces ``before`` (present exactly once) by
  ``after``, runs the packet's three test files, and is KILLED only when pytest fails and a
  failing test is one of its named killers; the file is restored and re-hashed after each.
"""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

WORK = Path("/tmp/work")
VENV = Path("/opt/venv/bin")
STATIC_PATHS = (
    "src/trader_safebox/mail",
    "src/trader_safebox/approve",
    "tests/safebox/mail",
    "tests/safebox/approve",
)
TESTS = (
    "tests/safebox/mail/test_sanitize.py",
    "tests/safebox/mail/test_templates.py",
    "tests/safebox/approve/test_fingerprints.py",
)
FAILED = re.compile(r"^FAILED (\S+)", re.MULTILINE)
ENV = {
    "PATH": f"{VENV}:/usr/local/bin:/usr/bin:/bin",
    "HOME": "/tmp/home",
    "PYTHONUTF8": "1",
    "LANG": "C.UTF-8",
    "TZ": "UTC",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONPATH": str(WORK / "src"),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command: list[str]) -> dict:
    done = subprocess.run(command, cwd=WORK, env=ENV, capture_output=True, text=True, check=False)
    return {"command": command, "exit": done.returncode, "stdout": done.stdout,
            "stderr": done.stderr}  # fmt: skip


def statics() -> dict:
    rows = [
        run([str(VENV / "ruff"), "check", "--no-cache", *STATIC_PATHS]),
        run([str(VENV / "ruff"), "format", "--check", "--no-cache", *STATIC_PATHS]),
        run([str(VENV / "mypy"), "--strict", "--no-incremental", "--cache-dir=/tmp/mypy",
             *STATIC_PATHS]),  # fmt: skip
    ]
    return {"kind": "statics", "tools": rows, "exit": int(any(r["exit"] for r in rows))}


def pytest() -> dict:
    row = run([str(VENV / "python"), "-m", "pytest", "-p", "no:cacheprovider", "-q", "-rf",
               *TESTS])  # fmt: skip
    row["failed"] = sorted(set(FAILED.findall(row["stdout"])))
    row["stdout_sha256"] = hashlib.sha256(row["stdout"].encode()).hexdigest()
    row["summary"] = row["stdout"].strip().splitlines()[-1:] if row["stdout"].strip() else []
    del row["stdout"], row["stderr"]
    return row


def mutations() -> dict:
    plan = json.loads(Path("/control/mutations.json").read_text(encoding="utf-8"))
    baseline = pytest()
    rows = []
    for mutant in plan["mutants"]:
        path = WORK / mutant["file"]
        original = path.read_text(encoding="utf-8")
        digest = sha(path)
        count = original.count(mutant["before"])
        row = {"id": mutant["id"], "file": mutant["file"], "occurrences": count}
        if count == 1:
            path.write_text(original.replace(mutant["before"], mutant["after"]), encoding="utf-8")
            result = pytest()
            path.write_text(original, encoding="utf-8")
            killers = [f for f in result["failed"] if any(k in f for k in mutant["killers"])]
            row |= {
                "exit": result["exit"],
                "failed": result["failed"],
                "named_killers_failed": killers,
                "summary": result["summary"],
                "killed": result["exit"] == 1 and bool(killers),
            }
        else:
            row["killed"] = False
        row["restored"] = sha(path) == digest
        rows.append(row)
    killed = sum(1 for row in rows if row["killed"] and row["restored"])
    return {
        "kind": "mutations",
        "baseline": baseline,
        "rows": rows,
        "killed": killed,
        "total": len(rows),
        "exit": int(baseline["exit"] != 0 or killed != len(rows)),
    }


def main() -> int:
    Path("/tmp/home").mkdir(exist_ok=True)
    shutil.copytree("/tree", WORK, ignore=shutil.ignore_patterns(".cache", "__pycache__"))
    for path in WORK.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)
    before = {p: sha(WORK / p) for p in TESTS}
    result = statics() if sys.argv[1] == "statics" else mutations()
    result |= {
        "python": sys.version,
        "machine": platform.machine(),
        "uid": os.getuid(),
        "tests_unchanged": before == {p: sha(WORK / p) for p in TESTS},
    }
    print("SI7_CACHE_RESULT " + json.dumps(result, sort_keys=True))
    return result["exit"]


if __name__ == "__main__":
    raise SystemExit(main())
