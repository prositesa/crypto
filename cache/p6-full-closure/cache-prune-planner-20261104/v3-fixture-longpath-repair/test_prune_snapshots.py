"""Tiny local Git/ZIP DATA fixtures; never use the canonical cache or remote Git.

ROOT runs these tests. No credential body is used: the protected-name fixture is
an explicit nonsecret marker, and the tool is forbidden to read even that body.
"""

# ruff: noqa: INP001 -- Standalone cache-only hermetic test module.

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "_prune_snapshots_under_test", Path(__file__).with_name("prune_snapshots.py")
)
assert _SPEC is not None
assert _SPEC.loader is not None
tool = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = tool
_SPEC.loader.exec_module(tool)


def git(repo: Path, *args: str) -> bytes:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        GIT_AUTHOR_DATE="2026-10-20T00:00:00Z",
        GIT_COMMITTER_DATE="2026-10-20T00:00:00Z",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )
    return subprocess.check_output(
        ["git", "-C", str(repo), *args], env=env, stderr=subprocess.DEVNULL
    )


@pytest.fixture
def frozen(tmp_path: Path) -> tuple[Any, Path]:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Hermetic DATA")
    git(repo, "config", "user.email", "data@example.invalid")
    (repo / "ordinary.py").write_bytes(b"VALUE = 1\n")
    (repo / "bootstrap.toml").write_text("NOT_A_CREDENTIAL = 'DATA'\n", encoding="utf-8")
    git(repo, "add", "ordinary.py", "bootstrap.toml")
    git(repo, "commit", "-qm", "closed fixture")
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    folder = repo / ".cache/continuation-20261024/completed"
    source = folder / "source"
    source.mkdir(parents=True)
    archive = folder / "frozen.zip"
    archive.write_bytes(git(repo, "archive", "--format=zip", head))
    files: dict[str, str] = {}
    with zipfile.ZipFile(archive) as zipped:
        for entry in zipped.infolist():
            if not entry.is_dir():
                data = zipped.read(entry)  # Setup-only explicit synthetic DATA.
                (source / entry.filename).write_bytes(data)
                files[entry.filename] = hashlib.sha256(data).hexdigest()
    manifest = {
        "head": head,
        "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "file_count": len(files),
        "files": files,
        "all_git_blobs_match": True,
        "source_basis": tool.BASIS,
        "worktree_status_at_freeze": "",
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    log = folder / "fixture-full.log"
    log.write_bytes(b"EXPLICIT_SYNTHETIC_FULL_GATE_REPORT_NOT_REAL_ACCEPTANCE\n")
    result = {
        **manifest,
        "state": "FULL_GATE_PASS_SOURCE_BOUND",
        "qualified": True,
        "exit": 0,
        "source_ZIP_wrapper_image_held": True,
        "image_before": "sha256:" + "0" * 64,
        "image_after": "sha256:" + "0" * 64,
        "summary": {
            "verdict": "GREEN",
            "findings": [],
            "policy": {"mode": "strict"},
            "containers": {"tools": {}, "pytest-A": {}, "pytest-B": {}},
            "counts": {"pytest-A": {"passed": 1}, "pytest-B": {"passed": 1}},
        },
        "label": "fixture-full",
        "argv": [
            sys.executable,
            "-I",
            "-B",
            str(source / "scripts/linux_gate.py"),
            "gate",
            "--label",
            "fixture-full",
        ],
        "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
    }
    (folder / "fixture-full-result.json").write_text(json.dumps(result), encoding="utf-8")
    (source / "nonmanifest.keep").write_bytes(b"UNIQUE_EVIDENCE_DATA")
    # Old snapshot commit remains an ancestor, not a currently active ref tip.
    (repo / "later.txt").write_text("current", encoding="utf-8")
    git(repo, "add", "later.txt")
    git(repo, "commit", "-qm", "later source")
    return tool.Planner(repo), folder


def test_exact_old_git_copy_is_selected_but_protected_and_unique_bytes_are_never_read(
    frozen: tuple[Any, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    planner, folder = frozen
    original = zipfile.ZipFile.open

    def observed(zipped: zipfile.ZipFile, member: Any, *args: Any, **kwargs: Any) -> Any:
        name = member.filename if isinstance(member, zipfile.ZipInfo) else member
        assert name != "bootstrap.toml", "tool opened protected member body"
        return original(zipped, member, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", observed)
    # Deny source protected-file opening independently of the ZIP observer.
    original_open = os.open

    def native_open(path: Any, *args: Any, **kwargs: Any) -> int:
        assert Path(path).name != "bootstrap.toml"
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", native_open)
    plan = planner.plan()
    assert plan["files"] == 1
    group = plan["targets"][0]
    assert group["files"][0]["path"] == "ordinary.py"
    assert (
        group["files"][0]["remote_path"]
        == "cache/continuation-20261024/completed/source/ordinary.py"
    )
    assert (
        group["files"][0]["git_blob"]
        == git(planner.repo, "rev-parse", group["head"] + ":ordinary.py").decode().strip()
    )
    assert group["protected_members"][0]["path"] == "bootstrap.toml"
    assert group["preserve_all_unlisted_paths"] is True
    assert (folder / "source/nonmanifest.keep").read_bytes() == b"UNIQUE_EVIDENCE_DATA"


def test_tampered_copy_refuses_planning_without_deleting_anything(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    source = folder / "source/ordinary.py"
    source.write_bytes(b"changed\n")
    with pytest.raises(tool.StopError, match="current copy differs"):
        planner.plan()
    assert source.read_bytes() == b"changed\n"
    assert (folder / "frozen.zip").is_file()


def test_apply_rechecks_plan_before_the_first_unlink(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    plan = planner.plan()
    source = folder / "source/ordinary.py"
    source.write_bytes(b"newer\n")
    with (folder / "journal.DATA").open("w+b") as journal:
        with pytest.raises(tool.StopError, match="current copy differs"):
            planner.apply(plan, journal)
        assert journal.tell() == 0
    assert source.read_bytes() == b"newer\n"


@pytest.mark.parametrize("bad_path", ["../escape", "/absolute", "C:/absolute", "folder\\alias"])
def test_manifest_traversal_is_stopped_before_git_or_file_reads(
    frozen: tuple[Any, Path],
    bad_path: str,
) -> None:
    planner, folder = frozen
    path = folder / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["files"] = {bad_path: "0" * 64}
    data["file_count"] = 1
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(tool.StopError, match="unsafe"):
        planner.plan()
    assert (folder / "source/ordinary.py").is_file()


def test_duplicate_json_key_does_not_become_an_empty_or_valid_inventory(
    frozen: tuple[Any, Path],
) -> None:
    planner, folder = frozen
    (folder / "manifest.json").write_text('{"head":"a","head":"b"}', encoding="utf-8")
    with pytest.raises(tool.StopError, match="duplicate JSON"):
        planner.plan()
    assert (folder / "source/ordinary.py").is_file()


def test_running_result_keeps_even_a_matching_full_gate_snapshot(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    (folder / "second-result.json").write_text('{"state":"RUNNING"}', encoding="utf-8")
    plan = planner.plan()
    assert plan["files"] == 0
    assert any(row["reason"] == "RUNNING result" for row in plan["kept"])
    assert (folder / "source/ordinary.py").is_file()


def test_missing_archive_is_kept_and_reported_not_deleted(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    (folder / "frozen.zip").unlink()
    plan = planner.plan()
    assert plan["files"] == 0
    assert any(row["reason"] == "archive absent: keep all paths" for row in plan["kept"])
    assert (folder / "source/ordinary.py").is_file()


def test_focused_or_wrong_archive_result_cannot_qualify(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    path = folder / "fixture-full-result.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["archive_sha256"] = "f" * 64
    path.write_text(json.dumps(data), encoding="utf-8")
    plan = planner.plan()
    assert plan["files"] == 0
    assert any("no matching qualified FULL_GATE" in row["reason"] for row in plan["kept"])


def test_hardlinked_copy_is_refused_and_foreign_alias_preserved(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    source = folder / "source/ordinary.py"
    alias = planner.repo / "foreign-ordinary.DATA"
    os.link(source, alias)
    with pytest.raises(tool.StopError, match="singly linked"):
        planner.plan()
    assert alias.read_bytes() == source.read_bytes() == b"VALUE = 1\n"


def test_current_ref_head_is_kept(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    head = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["head"]
    git(planner.repo, "branch", "active-DATA", head)
    plan = planner.plan()
    assert plan["files"] == 0
    assert any(row["reason"] == "currently referenced/active source head" for row in plan["kept"])


def test_real_unlink_only_removes_qualified_copy_and_preserves_all_evidence(
    frozen: tuple[Any, Path],
) -> None:
    planner, folder = frozen
    archive = (folder / "frozen.zip").read_bytes()
    plan = planner.plan()
    with (folder / "apply.DATA").open("w+b") as journal:
        planner.apply(plan, journal)
        journal.seek(0)
        events = [json.loads(line) for line in journal]
    assert not (folder / "source/ordinary.py").exists()
    assert (folder / "source").is_dir()
    assert (folder / "source/bootstrap.toml").is_file()
    assert (folder / "source/nonmanifest.keep").read_bytes() == b"UNIQUE_EVIDENCE_DATA"
    assert (folder / "frozen.zip").read_bytes() == archive
    assert (folder / "manifest.json").is_file()
    assert (folder / "fixture-full-result.json").is_file()
    assert events[-1] == {"state": "APPLIED_LOCAL_ONLY", "files": 1, "remote_deleted": False}
    assert [row["removed"] for row in events if "removed" in row] == [
        plan["targets"][0]["files"][0]["remote_path"]
    ]
    assert git(planner.repo, "cat-file", "-t", plan["targets"][0]["head"]).strip() == b"commit"


def test_focused_metadata_cannot_impersonate_a_full_gate(frozen: tuple[Any, Path]) -> None:
    planner, folder = frozen
    path = folder / "fixture-full-result.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["argv"][-3] = "pytest"
    path.write_text(json.dumps(data), encoding="utf-8")
    plan = planner.plan()
    assert plan["files"] == 0
    assert (folder / "source/ordinary.py").is_file()


def test_native_path_and_fd_time_baselines_allow_real_unchanged_file_read(tmp_path: Path) -> None:
    path = tmp_path / "owned.DATA"
    path.write_bytes(b"unchanged")
    before = path.lstat()
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 100_000_000))
    before = path.lstat()
    with tool.held_file(path) as stream:
        opened = os.fstat(stream.fileno())
        assert tool.path_fd_match(before, opened)
        assert stream.read() == b"unchanged"
    assert tool.identity(path.lstat()) == tool.identity(before)


def test_real_mutation_during_held_read_still_refuses(tmp_path: Path) -> None:
    path = tmp_path / "owned.DATA"
    path.write_bytes(b"original")

    def read_and_mutate() -> None:
        with tool.held_file(path) as stream:
            assert stream.read() == b"original"
            path.write_bytes(b"different real content length")

    with pytest.raises(tool.StopError, match="file changed while read"):
        read_and_mutate()
    assert path.read_bytes() == b"different real content length"


def test_real_long_path_is_read_and_missing_leaf_is_not_ignored(tmp_path: Path) -> None:
    nested = tmp_path
    for component in ("a" * 100, "b" * 100, "c" * 100):
        nested /= component
        Path(tool.native_path(nested)).mkdir()
    path = nested / "owned.DATA"
    assert len(str(path)) > 260
    fd = os.open(tool.native_path(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        assert os.write(fd, b"real owned long-path DATA") == len(b"real owned long-path DATA")
    finally:
        os.close(fd)
    with tool.held_file(path) as stream:
        assert stream.read() == b"real owned long-path DATA"
    with pytest.raises(FileNotFoundError):
        tool.checked(nested / "missing.DATA")
