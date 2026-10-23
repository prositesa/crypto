"""SB-ARM addendum: is the x64 measurement of 2026-10-23 ~21:00 still about the CURRENT scope.py?

Static and read-only (no container, no ARM, no write outside this scratch folder): compares the
measured head tree (0e11b73aa) and working tree with the PR #4 HEAD now and the live worktree now,
by the same metrics build_trees.py used (src .py count and bytes, scanner and tripwire hashes).
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

WORKTREE = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f")
HERE = Path(__file__).resolve().parent
UNTRACKED_ROOTS = ("src/", "tests/", "config/")
WATCH = (
    "tests/architecture/rules/scope.py",
    "tests/architecture/rules/scope_kr.py",
    "tests/architecture/rules/scope_mv.py",
    "tests/architecture/rules/scope_sb.py",
    "tests/architecture/rules/sources.py",
    "tests/architecture/test_tripwires.py",
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(WORKTREE), "-c", "core.autocrlf=false", *args],
        check=True,
        capture_output=True,
    ).stdout


def from_commit(commit: str) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", commit))) as tar:
        for member in tar.getmembers():
            if member.isfile():
                handle = tar.extractfile(member)
                assert handle is not None
                files[member.name] = handle.read()
    return files


def from_worktree() -> dict[str, bytes]:
    tracked = set(git("ls-files", "-z", "--cached").split(b"\0"))
    files: dict[str, bytes] = {}
    for raw in git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0"):
        if not raw:
            continue
        relative = raw.decode("utf-8")
        if raw not in tracked and not relative.startswith(UNTRACKED_ROOTS):
            continue
        path = WORKTREE / relative
        if path.is_file():
            files[relative] = path.read_bytes()
    return files


def summary(files: dict[str, bytes]) -> dict[str, object]:
    src = {k: v for k, v in files.items() if k.startswith("src/") and k.endswith(".py")}
    return {
        "files": len(files),
        "src_py": len(src),
        "src_py_bytes": sum(len(v) for v in src.values()),
        "sha256": {name: sha(files[name]) if name in files else None for name in WATCH},
    }


def main() -> int:
    head_now = git("rev-parse", "HEAD").decode().strip()
    measured = json.loads(
        Path(
            "C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/arm-measure/trees/trees-summary.json"
        ).read_text(encoding="utf-8")
    )
    now = {
        f"head_now_{head_now[:9]}": summary(from_commit(head_now)),
        "live_worktree_now": summary(from_worktree()),
    }
    scope_measured = measured["head"]["scope_sha256"]
    out: dict[str, object] = {
        "head_now": head_now,
        "status_short_count": len(
            [line for line in git("status", "--short").decode().splitlines() if line]
        ),
        "measured": {k: measured[k] for k in ("red981", "head", "work")},
        "now": now,
        "scope_py_unchanged_since_measurement": all(
            entry["sha256"]["tests/architecture/rules/scope.py"] == scope_measured  # type: ignore[index]
            for entry in now.values()
        ),
        "src_py_bytes_scale_vs_red981": {
            name: round(entry["src_py_bytes"] / measured["red981"]["src_py_bytes"], 3)  # type: ignore[operator]
            for name, entry in {
                "measured_head": measured["head"],
                "measured_work": measured["work"],
                **now,
            }.items()
        },
    }
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
