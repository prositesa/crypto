"""Retire audited laptop duplicates into the original CRYPTO checkout (user 2026-10-19).

Windows only when applying. Never deploys, force-pushes, resets, creates a worktree,
or deletes arbitrary home files. Unfinished code is retained as a pending patch;
it is not silently declared reviewed or installed into the active source tree.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict

if TYPE_CHECKING:
    from types import ModuleType

    from scripts.sync_state import Context


class ConsolidationReport(TypedDict):
    canonical: str
    retired: list[dict[str, object]]
    pending: list[str]
    review: dict[str, int]
    status: NotRequired[str]


OLD_HEAD = "f5e474cf6cbacf3d8bc1e7fc6aba70d7e3a440a1"
SAVED_WIP = "6a676d79ce3210c9c9b4bc40c1ff9facd1a27d76"
VERIFIED = {
    "src/trader_domain/risk_records.py": (
        "1eeaa5d410c21723b9c5d33fcc499f073754376d35cb9d749dd3b4f9816e34ca"
    ),
    "src/trader_domain/risk_state.py": (
        "6d4a088e3616416196e5533b3682731878c026f88d0022ff02efaad49de48ef2"
    ),
    "tests/unit/risk/state_support.py": (
        "d2dbabbe45cdac4517685723173adb6a1f3c1da421266c88923dcf9ae46c14a1"
    ),
    "tests/unit/risk/test_kill_switch.py": (
        "c0e91a9991f57c7e5fe4a78353c997ed341026a6ac4db8aace0198de98bbb71e"
    ),
    "tests/unit/risk/test_state.py": (
        "1993f954ae7ca07f8fee58f05f94580242397166b412860d27b9068f07d98856"
    ),
}
REVIEW = "CRYPTO-REVIEW-20261019-081526"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def linked(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def inventory(root: Path) -> dict[str, str]:
    """Reject links rather than follow a path out of the audited directory."""
    if linked(root):
        raise RuntimeError("Linked source directory refused")
    result = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        base = Path(directory)
        if base == root:
            dirs[:] = [name for name in dirs if name != ".git"]
        for name in [*dirs, *files]:
            if linked(base / name):
                raise RuntimeError("A link needs inspection; nothing in this folder was removed")
        for name in files:
            path = base / name
            relative = path.relative_to(root).as_posix()
            if relative != ".git":
                result[relative] = digest(path)
    return result


def recovery_archive(root: Path, target: Path) -> dict[str, str]:
    """Every original file must survive both archive readback and source revalidation."""
    before = inventory(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        for relative in before:
            archive.write(root / relative, relative)
    with zipfile.ZipFile(target) as archive:
        if set(archive.namelist()) != set(before):
            raise RuntimeError("Recovery archive member mismatch")
        for relative, expected in before.items():
            h = hashlib.sha256()
            with archive.open(relative) as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    h.update(block)
            if h.hexdigest() != expected:
                raise RuntimeError("Recovery archive verification failed")
    if inventory(root) != before:
        raise RuntimeError("Source changed during backup; deletion refused")
    return before


def preserve_file(source: Path, target: Path) -> Path:
    """Deduplicate equal bytes; keep different versions beside each other."""
    if linked(target) or any(linked(parent) for parent in target.parents):
        raise RuntimeError("Linked destination refused")
    expected = digest(source)
    if target.exists() and digest(target) != expected:
        target = target.with_name(target.name + ".sync-conflict-" + expected[:16])
    if target.exists():
        if digest(target) != expected:
            raise RuntimeError("Conflict destination differs; refusing overwrite")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as incoming, target.open("xb") as outgoing:
        shutil.copyfileobj(incoming, outgoing)
    if digest(target) != expected:
        raise RuntimeError("Copied file verification failed")
    return target


def remove_review_duplicates(review: Path, home: Path) -> tuple[int, int]:
    """Only staging files identical to an existing original under home can be removed."""
    before = inventory(review)
    deleted = 0
    for relative, expected in before.items():
        original, copy = home / relative, review / relative
        if any(linked(parent) for parent in original.parents) or linked(original):
            continue
        if original.is_file() and digest(original) == expected and digest(copy) == expected:
            copy.unlink()
            deleted += 1
    for directory, _, _ in os.walk(review, topdown=False):
        with suppress(OSError):
            Path(directory).rmdir()
    return deleted, len(before) - deleted


def git(repo: Path, *args: str, optional: bool = False) -> bytes:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)
    if result.returncode and not optional:
        # Git diagnostics may include credential-bearing remotes. Keep output out of logs.
        raise RuntimeError(f"Git {args[0]} stopped (exit {result.returncode}); inspect locally")
    return result.stdout if result.returncode == 0 else b""


def update_main(repo: Path, private: Path) -> None:
    if git(repo, "symbolic-ref", "--short", "HEAD").strip() != b"main":
        raise RuntimeError("Canonical checkout must be on main")
    changed = {
        p.decode()
        for p in git(repo, "ls-files", "-z", "--modified", "--others", "--exclude-standard").split(
            b"\0"
        )
        if p
    }
    staged = git(repo, "diff", "--cached", "--name-only").strip()
    if staged:
        raise RuntimeError("Staged edits need inspection; no automatic replacement")
    if changed:
        if git(repo, "rev-parse", "HEAD").decode().strip() != OLD_HEAD or changed != set(VERIFIED):
            raise RuntimeError("Local edits differ from the audited five files; kept untouched")
        if any(digest(repo / p) != h for p, h in VERIFIED.items()):
            raise RuntimeError("An audited file changed; kept untouched")
        for p in VERIFIED:
            preserve_file(repo / p, private / "before-main-update" / p)
            git(repo, "add", "--", p)
        git(repo, "commit", "-m", "preserve verified laptop edits before consolidation")
        git(repo, "merge", "--no-edit", SAVED_WIP)
    git(repo, "merge", "--no-edit", "origin/main")


def sync_locked(ss: ModuleType, ctx: Context) -> None:
    report = ss.run_sync(ctx)
    for line in report.lines():
        print(line, flush=True)
    if report.failures or report.code_conflict:
        raise RuntimeError("Project sync needs inspection; cleanup stopped")


def write_report(target: Path, report: ConsolidationReport) -> None:
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def preserve_pending(
    repo: Path, branch: str, private: Path, ss: ModuleType, ctx: Context
) -> list[str]:
    wip = f"refs/remotes/origin/sync-wip/{ctx.machine}/{branch}"
    if not git(repo, "rev-parse", "--verify", wip, optional=True):
        return []
    patch = git(repo, "diff", "--binary", branch, wip)
    if not patch:
        return []
    target = private / (branch + ".patch")
    target.write_bytes(patch)
    if ss.content_reason(patch, assignments=True) is not None:
        return []  # The full private archive and local Git refs preserve it.
    public = repo / ".cache/reconciliation/pending" / (branch + ".patch")
    actual = preserve_file(target, public)
    return [actual.relative_to(repo).as_posix()]


def copy_shared(repo: Path, source: Path, original: dict[str, str], ss: ModuleType) -> None:
    for relative in original:
        if Path(relative).parts[0] not in {".cache", "_wf", ".claude"}:
            continue
        if ss.path_reason(relative):
            continue
        if ss.content_reason((source / relative).read_bytes(), assignments=True):
            continue
        preserve_file(source / relative, repo / relative)


def retire_worktree(
    repo: Path, source: Path, branch: str, private: Path, ss: ModuleType, ctx: Context
) -> tuple[dict[str, object], list[str]]:
    common = Path(
        git(source, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
    )
    if common.resolve() != (repo / ".git").resolve():
        raise RuntimeError("Folder is not linked to canonical CRYPTO; not removed")
    if git(source, "symbolic-ref", "--short", "HEAD").decode().strip() != branch:
        raise RuntimeError("Worktree branch changed; not removed")
    print("Archiving and verifying " + source.name, flush=True)
    archive = private / (source.name + ".zip")
    original = recovery_archive(source, archive)
    pending = preserve_pending(repo, branch, private, ss, ctx)
    copy_shared(repo, source, original, ss)
    if inventory(source) != original:
        raise RuntimeError("Worktree changed during consolidation; removal refused")
    # Force applies only to an audited dirty worktree AFTER complete recovery verification.
    # Local branches, refs, canonical .git and unrelated home folders are retained.
    git(repo, "worktree", "remove", "--force", str(source))
    return {"name": source.name, "files": len(original), "archive": str(archive)}, pending


def apply(repo: Path) -> None:
    home = Path.home().resolve()
    if os.name != "nt" or repo != home / "CRYPTO" or linked(repo):
        raise RuntimeError("Apply is restricted to the original Windows user/CRYPTO checkout")
    sys.path.insert(0, str(repo / "scripts"))
    ss = importlib.import_module("sync_state")
    host = ss.Host()
    ctx = ss.make_context(
        repo, runner=host.runner, environ=host.environ, home=home, system=host.system
    )
    # Same lock as the existing two-minute background synchronizer, for the whole operation.
    with ss.held_lock(ctx, 30):
        gitdir = repo / ".git"
        if not gitdir.is_dir():
            raise RuntimeError("Expected the original main repository, not a linked checkout")
        for marker in (
            "MERGE_HEAD",
            "CHERRY_PICK_HEAD",
            "REVERT_HEAD",
            "rebase-merge",
            "rebase-apply",
        ):
            if (gitdir / marker).exists():
                raise RuntimeError("Existing Git operation must finish first")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        # 'secret' and ZIP are both excluded by the existing sync policy. These backups
        # can include private local settings; they must never be uploaded wholesale.
        private = repo / ".cache/reconciliation/secret" / stamp
        private.mkdir(parents=True, exist_ok=False)
        git(repo, "fetch", "origin")
        # Publish dirty worktree snapshots before retiring any directory.
        sync_locked(ss, ctx)
        update_main(repo, private)
        report: ConsolidationReport = {
            "canonical": str(repo),
            "retired": [],
            "pending": [],
            "review": {},
        }
        target = repo / ".cache/reconciliation" / ("consolidation-" + stamp + ".json")
        write_report(target, report)
        for name, branch in (("CRYPTO-brain", "brain-stage-a"), ("CRYPTO-lane", "lane-newfiles")):
            if not (home / name).exists():
                continue
            retired, pending = retire_worktree(repo, home / name, branch, private, ss, ctx)
            report["retired"].append(retired)
            report["pending"].extend(pending)
            write_report(target, report)
        review = home / REVIEW
        if review.is_dir() and not linked(review):
            removed, kept = remove_review_duplicates(review, home)
            report["review"] = {"identical_copies_removed": removed, "unproven_files_kept": kept}
        report["status"] = (
            "folders consolidated; pending code remains unreviewed; no gate status changed"
        )
        write_report(target, report)
        # Do not write task completion into the memory index automatically; the shared
        # handoff and this manifest remain the authoritative exact execution evidence.
        sync_locked(ss, ctx)
        print("DONE: " + str(target), flush=True)
        print("Use only " + str(repo) + " and the existing Claude project memory.")
        if report["review"].get("unproven_files_kept"):
            print("Some review files had no proven identical original and were kept; see manifest.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    repo = (Path.home() / "CRYPTO").resolve()
    if not args.apply:
        print("Canonical: " + str(repo))
        print(
            "Retires only the two known worktrees after verified recovery, "
            "and removes proven review duplicates."
        )
        return 0
    try:
        apply(repo)
    except (OSError, RuntimeError, zipfile.BadZipFile, ss_error()) as exc:
        print("STOPPED: " + str(exc), file=sys.stderr)
        print(
            "No reset/force-push was used. Keep the canonical folder and recovery archives.",
            file=sys.stderr,
        )
        return 1
    return 0


def ss_error() -> type[Exception]:
    module = sys.modules.get("sync_state")
    return module.SyncError if module is not None else RuntimeError


if __name__ == "__main__":
    raise SystemExit(main())
