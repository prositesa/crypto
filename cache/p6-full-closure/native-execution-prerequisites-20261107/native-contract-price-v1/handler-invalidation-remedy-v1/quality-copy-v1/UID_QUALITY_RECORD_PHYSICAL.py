"""Own quality evidence recorder; protected NAME is index metadata ONLY.

Supersedes the executed-stdin recorder that historically read/hash all2564.
Never re-use that protected derived hash as physical acceptance.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path, PurePosixPath

WORKTREE = Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-quality-copy-baseline")
EVIDENCE = Path(__file__).parent
PROTECTED_NAMES = frozenset({"deploy/router/bootstrap.toml"})
EXPECTED_METADATA = 2564
EXPECTED_PHYSICAL = 2563


def record_physical(root: Path, name: str, mode: str, oid: str) -> dict[str, object]:
    row: dict[str, object] = {"path": name, "mode": mode, "git_blob": oid}
    # REQUIRED FIRST: no path construction, stat, read or hash above this branch.
    if name in PROTECTED_NAMES:
        row["physical_status"] = "UNREAD_UNQUALIFIED"
        return row
    logical = PurePosixPath(name)
    if logical.is_absolute() or ".." in logical.parts:
        raise AssertionError("tracked path escaped the owned worktree")
    path = root / name
    physical = Path("\\\\?\\" + str(path))
    before = physical.lstat()
    if not stat.S_ISREG(before.st_mode) or getattr(before, "st_file_attributes", 0) & 1024:
        raise AssertionError("not an original regular tracked file")
    raw = physical.read_bytes()
    after = physical.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise AssertionError("physical file changed during proof")
    actual = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
    if actual != oid:
        raise AssertionError("physical RAW Git blob differs")
    row.update(physical_status="QUALIFIED_RAW", physical_raw_git_blob=actual,
               sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    return row


def protected_guard_self_check() -> None:
    class ForbiddenRoot:
        def __truediv__(self, _name: object) -> object:
            raise AssertionError("protected NAME reached physical path construction")
    # Pure DATA counterfactual: no real path/filesystem or protected content.
    result = record_physical(ForbiddenRoot(), "deploy/router/bootstrap.toml", "100644", "0" * 40)
    if result != {"path": "deploy/router/bootstrap.toml", "mode": "100644",
                  "git_blob": "0" * 40, "physical_status": "UNREAD_UNQUALIFIED"}:
        raise AssertionError("protected NAME obtained physical/hash credit")
    if any(key in result for key in ("sha256", "bytes", "physical_raw_git_blob")):
        raise AssertionError("protected NAME obtained derived content metadata")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--guard-only", action="store_true")
    parser.add_argument("--head")
    parser.add_argument("--output-name")
    args = parser.parse_args()
    protected_guard_self_check()
    if args.guard_only:
        print("PROTECTED_NAME_GUARD_DATA_PASS_NO_FILESYSTEM")
        return
    if not args.head or not args.output_name or Path(args.output_name).name != args.output_name:
        raise AssertionError("exact source head and fresh evidence basename required")
    git_env = dict(os.environ)
    git_env["GIT_OPTIONAL_LOCKS"] = "0"
    def git(*parts: str) -> bytes:
        if git_env.get("GIT_OPTIONAL_LOCKS") != "0":
            raise AssertionError("Git optional locks must be disabled before probes")
        return subprocess.check_output(["git", "--no-optional-locks", *parts], cwd=WORKTREE, env=git_env)
    if git("status", "--porcelain") or git("rev-parse", "HEAD").decode().strip() != args.head:
        raise AssertionError("source is not clean and exact")
    if git("rev-parse", "--show-object-format").strip() != b"sha1":
        raise AssertionError("unsupported Git object format")
    entries = []
    for value in git("ls-tree", "-rz", "--full-tree", "HEAD").split(b"\0"):
        if not value:
            continue
        meta, name_bytes = value.split(b"\t", 1)
        mode, kind, oid = meta.decode("ascii").split()
        name = name_bytes.decode("utf-8")
        if kind != "blob" or mode not in ("100644", "100755"):
            raise AssertionError("unsupported tracked entry")
        entries.append((name, mode, oid))
    if len(entries) != EXPECTED_METADATA or {n for n, _, _ in entries if n in PROTECTED_NAMES} != PROTECTED_NAMES:
        raise AssertionError("index/protected-name scope changed before physical reads")
    rows = [record_physical(WORKTREE, *entry) for entry in entries]
    qualified = sum(row["physical_status"] == "QUALIFIED_RAW" for row in rows)
    excluded = [row for row in rows if row["physical_status"] == "UNREAD_UNQUALIFIED"]
    if qualified != EXPECTED_PHYSICAL or len(excluded) != 1:
        raise AssertionError("physical/index scope credit differs")
    if any(any(k in row for k in ("sha256", "bytes", "physical_raw_git_blob")) for row in excluded):
        raise AssertionError("protected content metadata cannot be accepted")
    result = {"head": args.head, "git_index_entries": len(entries),
              "physical_qualified": qualified, "protected_physical": "UNREAD_UNQUALIFIED",
              "raw_no_filter_normalization": True, "rows": rows}
    raw = (json.dumps(result, indent=2) + "\n").encode("utf-8")
    # Fresh artifact only. Never overwrite the historical offending evidence.
    with (EVIDENCE / args.output_name).open("xb") as stream:
        stream.write(raw)
    print(json.dumps({"physical_qualified": qualified, "git_index_entries": len(entries),
                      "result_sha256": hashlib.sha256(raw).hexdigest()}))


if __name__ == "__main__":
    main()
