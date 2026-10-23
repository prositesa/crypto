"""SB-ARM: build the read-only measurement trees and their sha256 pins (host side, cache only).

Variants (each a full tree; the scope case scans src/ of its own tree):
  red981          the exact tree of the ARM RED (copy of runtime-source, 981 pins, scope 0b271d39)
  pre-bypass      commit 77c5e2d96 (git archive): main just before the bypass, scope 0b271d39
  bypass          commit e584c9ffc (git archive): the accepted bypass, scope 55a36c95
  head            commit 0e11b73aa (git archive): PR #4 HEAD at measurement, scope a8ad7f61
  work            the PR #4 worktree as it is on disk now: tracked files plus untracked files
                  under src/ tests/ config/ (other lanes' unfinished edits included), read only

Nothing is written outside OUT; the worktree and the closed evidence are only read.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

WORKTREE = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f")
EVIDENCE = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
)
OUT = WORKTREE / ".cache/claude-85437152/SB-ARM/trees"
COMMITS = {"pre-bypass": "77c5e2d96", "bypass": "e584c9ffc", "head": "0e11b73aa"}
SCOPE = "tests/architecture/rules/scope.py"
TRIPWIRES = "tests/architecture/test_tripwires.py"
EXPECTED_SCOPE = {
    "red981": "0b271d39497bb9e5",
    "pre-bypass": "0b271d39497bb9e5",
    "bypass": "55a36c95ac7e5b01",
    "head": "a8ad7f61601db25e",
}
UNTRACKED_ROOTS = ("src/", "tests/", "config/")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(WORKTREE), *args], check=True, capture_output=True
    ).stdout


def write_tree(name: str, files: dict[str, bytes]) -> dict[str, str]:
    target = OUT / name
    if target.exists():
        shutil.rmtree(target)
    for relative, data in files.items():
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    pins = {relative: sha(data) for relative, data in sorted(files.items())}
    on_disk = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert on_disk == set(pins), name
    (OUT / f"pins-{name}.json").write_text(json.dumps(pins, indent=1) + "\n", encoding="utf-8")
    return pins


def from_commit(commit: str) -> dict[str, bytes]:
    archive = git("-c", "core.autocrlf=false", "archive", "--format=tar", commit)
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            if member.isfile():
                handle = tar.extractfile(member)
                assert handle is not None
                files[member.name] = handle.read()
    for relative, data in files.items():
        blob = git("-c", "core.autocrlf=false", "cat-file", "blob", f"{commit}:{relative}")
        assert data == blob, (commit, relative)
    return files


def from_red() -> dict[str, bytes]:
    source = EVIDENCE / "runtime-source"
    pins = json.loads((EVIDENCE / "runtime-source981-pins.json").read_text(encoding="utf-8"))
    files = {
        p.relative_to(source).as_posix(): p.read_bytes() for p in source.rglob("*") if p.is_file()
    }
    assert set(files) == set(pins) and len(pins) == 981
    assert all(sha(files[k]) == v for k, v in pins.items())
    return files


def from_worktree() -> dict[str, bytes]:
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    files: dict[str, bytes] = {}
    tracked = set(git("ls-files", "-z", "--cached").split(b"\0"))
    for raw in listed:
        if not raw:
            continue
        relative = raw.decode("utf-8")
        if raw not in tracked and not relative.startswith(UNTRACKED_ROOTS):
            continue
        path = WORKTREE / relative
        if path.is_file():
            files[relative] = path.read_bytes()
    return files


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    summary: dict[str, object] = {}
    builds = {"red981": from_red, "work": from_worktree}
    builds |= {name: (lambda c=commit: from_commit(c)) for name, commit in COMMITS.items()}
    for name in ("red981", "pre-bypass", "bypass", "head", "work"):
        files = builds[name]()
        pins = write_tree(name, files)
        scope = pins[SCOPE]
        if name in EXPECTED_SCOPE:
            assert scope.startswith(EXPECTED_SCOPE[name]), (name, scope)
        summary[name] = {
            "commit": COMMITS.get(name),
            "files": len(pins),
            "src_py": sum(1 for k in pins if k.startswith("src/") and k.endswith(".py")),
            "src_py_bytes": sum(
                len(files[k]) for k in pins if k.startswith("src/") and k.endswith(".py")
            ),
            "scope_sha256": scope,
            "tripwires_sha256": pins[TRIPWIRES],
            "sources_sha256": pins["tests/architecture/rules/sources.py"],
            "pins_file_sha256": sha((OUT / f"pins-{name}.json").read_bytes()),
        }
    (OUT / "trees-summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    json.dump(summary, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
