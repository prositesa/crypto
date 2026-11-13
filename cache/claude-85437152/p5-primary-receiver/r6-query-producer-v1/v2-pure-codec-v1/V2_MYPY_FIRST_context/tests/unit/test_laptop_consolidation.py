"""Deletion requires exact recovery, not matching names, sizes or timestamps."""

from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from scripts import consolidate_laptop as c
from scripts import sync_state

if TYPE_CHECKING:
    from scripts.sync_state import Context


def put(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_archive_roundtrips_every_original_including_ignored_private_files(tmp_path: Path) -> None:
    source = tmp_path / "source"
    put(source / "src/a.py", b"source\n")
    put(source / ".cache/secret/local.cfg", b"private-local-setting")
    put(source / ".git", b"gitdir: keep canonical metadata outside archive")
    before = c.inventory(source)
    assert c.recovery_archive(source, tmp_path / "recovery.zip") == before
    assert c.inventory(source) == before
    assert set(before) == {"src/a.py", ".cache/secret/local.cfg"}


def test_archive_refuses_changed_source_without_removing_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    file = put(source / "a.txt", b"before")
    original = c.inventory
    count = 0

    def changing_inventory(root: Path) -> dict[str, str]:
        nonlocal count
        count += 1
        if count == 2:
            file.write_bytes(b"after")
        return original(root)

    monkeypatch.setattr(c, "inventory", changing_inventory)
    with pytest.raises(RuntimeError, match="Source changed"):
        c.recovery_archive(source, tmp_path / "backup.zip")
    assert file.read_bytes() == b"after"


def test_archive_will_not_replace_an_existing_recovery(tmp_path: Path) -> None:
    source = tmp_path / "source"
    put(source / "a", b"data")
    archive = put(tmp_path / "backup.zip", b"existing recovery")
    with pytest.raises(FileExistsError):
        c.recovery_archive(source, archive)
    assert archive.read_bytes() == b"existing recovery"


def test_different_versions_survive_in_same_canonical_directory(tmp_path: Path) -> None:
    source = put(tmp_path / "incoming", b"new")
    target = put(tmp_path / "canonical/evidence.json", b"old")
    saved = c.preserve_file(source, target)
    assert target.read_bytes() == b"old"
    assert saved.parent == target.parent
    assert saved.name.startswith("evidence.json.sync-conflict-")
    assert saved.read_bytes() == b"new"
    assert c.preserve_file(source, target) == saved


def test_equal_files_are_deduplicated_without_rewrite(tmp_path: Path) -> None:
    source = put(tmp_path / "incoming", b"equal")
    target = put(tmp_path / "canonical/a", b"equal")
    before = target.stat().st_mtime_ns
    assert c.preserve_file(source, target) == target
    assert target.stat().st_mtime_ns == before


def test_hash_conflict_name_cannot_overwrite_another_version(tmp_path: Path) -> None:
    source = put(tmp_path / "incoming", b"new")
    target = put(tmp_path / "canonical/a", b"old")
    collision = put(target.with_name("a.sync-conflict-" + c.digest(source)[:16]), b"other")
    with pytest.raises(RuntimeError, match="refusing overwrite"):
        c.preserve_file(source, target)
    assert collision.read_bytes() == b"other"


def test_review_deletes_only_verified_copies_and_keeps_originals(tmp_path: Path) -> None:
    home = tmp_path / "home"
    review = home / "REVIEW"
    original = put(home / "Projects/a.py", b"important")
    put(review / "Projects/a.py", b"important")
    different = put(review / "Projects/b.py", b"new unique work")
    put(home / "Projects/b.py", b"older work")
    unique = put(review / "unique.txt", b"only copy")
    assert c.remove_review_duplicates(review, home) == (1, 2)
    assert original.read_bytes() == b"important"
    assert not (review / "Projects/a.py").exists()
    assert different.read_bytes() == b"new unique work"
    assert unique.read_bytes() == b"only copy"


def test_review_can_remove_empty_staging_tree_after_proven_deduplication(tmp_path: Path) -> None:
    home = tmp_path / "home"
    review = home / "REVIEW"
    put(home / "a", b"same")
    put(review / "a", b"same")
    assert c.remove_review_duplicates(review, home) == (1, 0)
    assert not review.exists()
    assert (home / "a").read_bytes() == b"same"


def test_source_links_are_not_followed_or_removed(tmp_path: Path) -> None:
    outside = put(tmp_path / "outside", b"private")
    source = tmp_path / "source"
    source.mkdir()
    (source / "link").symlink_to(outside)
    with pytest.raises(RuntimeError, match="link"):
        c.recovery_archive(source, tmp_path / "backup.zip")
    assert outside.read_bytes() == b"private"
    assert (source / "link").is_symlink()


def test_destination_link_does_not_redirect_a_copy(tmp_path: Path) -> None:
    source = put(tmp_path / "source", b"incoming")
    outside = tmp_path / "outside"
    outside.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(outside, target_is_directory=True)
    with pytest.raises(RuntimeError, match="destination"):
        c.preserve_file(source, alias / "file")
    assert not (outside / "file").exists()


def test_review_does_not_delete_a_file_based_on_linked_original(tmp_path: Path) -> None:
    home = tmp_path / "home"
    review = home / "REVIEW"
    outside = put(tmp_path / "outside", b"same")
    home.mkdir()
    (home / "a").symlink_to(outside)
    copy = put(review / "a", b"same")
    assert c.remove_review_duplicates(review, home) == (0, 1)
    assert copy.read_bytes() == b"same"


def make_worktree(tmp_path: Path) -> tuple[Path, Path, Path]:
    repo, source = tmp_path / "CRYPTO", tmp_path / "CRYPTO-lane"
    repo.mkdir()
    c.git(repo, "init", "--initial-branch=main")
    c.git(repo, "config", "user.name", "Consolidation test")
    c.git(repo, "config", "user.email", "test@example.invalid")
    c.git(repo, "config", "core.hooksPath", str(tmp_path / "no-hooks"))
    put(repo / "source.py", b"committed baseline\n")
    c.git(repo, "add", "source.py")
    c.git(repo, "commit", "-m", "baseline")
    c.git(repo, "worktree", "add", "-b", "lane-newfiles", str(source))
    put(source / "source.py", b"unfinished local change\n")
    put(source / ".cache/evidence.json", b'{"result":"historical"}')
    put(source / ".cache/secret/local.cfg", b"private local data")
    return repo, source, repo / ".cache/reconciliation/secret/test"


def test_real_dirty_worktree_is_retired_only_with_complete_recovery(tmp_path: Path) -> None:
    repo, source, private = make_worktree(tmp_path)
    before = c.inventory(source)
    ctx = cast("Context", SimpleNamespace(machine="test"))
    result, pending = c.retire_worktree(repo, source, "lane-newfiles", private, sync_state, ctx)
    assert not source.exists()
    assert result["files"] == len(before)
    assert pending == []
    assert (repo / "source.py").read_bytes() == b"committed baseline\n"
    assert (repo / ".cache/evidence.json").read_bytes() == b'{"result":"historical"}'
    assert not (repo / ".cache/secret/local.cfg").exists()
    assert c.git(repo, "rev-parse", "--verify", "lane-newfiles")
    assert (private / "CRYPTO-lane.zip").is_file()
    assert b"CRYPTO-lane" not in c.git(repo, "worktree", "list")


def test_real_worktree_changed_after_backup_is_never_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, source, private = make_worktree(tmp_path)
    ctx = cast("Context", SimpleNamespace(machine="test"))
    copy = c.copy_shared

    def changed_after_copy(*_args: object) -> None:
        copy(repo, source, c.inventory(source), sync_state)
        put(source / "newly-written.py", b"must survive")

    monkeypatch.setattr(c, "copy_shared", changed_after_copy)
    with pytest.raises(RuntimeError, match="removal refused"):
        c.retire_worktree(repo, source, "lane-newfiles", private, sync_state, ctx)
    assert (source / "newly-written.py").read_bytes() == b"must survive"
    assert b"CRYPTO-lane" in c.git(repo, "worktree", "list")


def test_pending_code_survives_retirement_without_replacing_active_source(tmp_path: Path) -> None:
    repo, source, private = make_worktree(tmp_path)
    c.git(source, "add", "source.py")
    tree = c.git(source, "write-tree").decode().strip()
    snapshot = c.git(repo, "commit-tree", tree, "-p", "lane-newfiles", "-m", "saved work")
    c.git(
        repo,
        "update-ref",
        "refs/remotes/origin/sync-wip/test/lane-newfiles",
        snapshot.decode().strip(),
    )
    c.git(source, "restore", "--staged", "source.py")
    ctx = cast("Context", SimpleNamespace(machine="test"))
    _, pending = c.retire_worktree(repo, source, "lane-newfiles", private, sync_state, ctx)
    assert len(pending) == 1
    assert b"+unfinished local change" in (repo / pending[0]).read_bytes()
    assert (repo / "source.py").read_bytes() == b"committed baseline\n"
    assert not source.exists()


def test_unreadable_directory_never_produces_a_partial_recovery_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    file = put(source / "important.txt", b"must survive")

    def unreadable(*_args: object, **kwargs: object) -> object:
        callback = kwargs.get("onerror")
        assert callable(callback), "walking without onerror silently omits unreadable files"
        callback(PermissionError("unreadable subtree"))
        return iter(())

    monkeypatch.setattr("scripts.consolidate_laptop.os.walk", unreadable)
    with pytest.raises(PermissionError):
        c.recovery_archive(source, tmp_path / "backup.zip")
    assert not (tmp_path / "backup.zip").exists()
    assert file.read_bytes() == b"must survive"


def test_long_path_files_survive_recovery_and_consolidation(tmp_path: Path) -> None:
    source = tmp_path / "source"
    relative = Path("p" * 180) / ("q" * 180) / "result.json"
    original = put(c.native(source / relative), b"long-path evidence")
    target = tmp_path / "canonical" / relative
    expected = c.recovery_archive(source, tmp_path / "backup.zip")
    assert expected[relative.as_posix()] == c.digest(original)
    c.preserve_file(original, target)
    assert c.digest(target) == c.digest(original)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("C:\\long\\file", "\\\\?\\C:\\long\\file"),
        ("\\\\server\\share\\file", "\\\\?\\UNC\\server\\share\\file"),
        ("\\\\?\\C:\\long\\file", "\\\\?\\C:\\long\\file"),
    ],
)
def test_extended_windows_names_preserve_drive_and_unc_paths(name: str, expected: str) -> None:
    assert c.extended_windows_name(name) == expected


def test_detached_prewarm_copy_can_retire_when_already_in_main(tmp_path: Path) -> None:
    repo, source, private = make_worktree(tmp_path)
    c.git(source, "checkout", "--detach")
    ctx = cast("Context", SimpleNamespace(machine="test"))
    result, _ = c.retire_worktree(repo, source, "", private, sync_state, ctx)
    assert result["name"] == source.name
    assert not source.exists()


def test_unique_committed_work_blocks_retirement(tmp_path: Path) -> None:
    repo, source, private = make_worktree(tmp_path)
    c.git(source, "add", "source.py")
    c.git(source, "commit", "-m", "unique committed change")
    ctx = cast("Context", SimpleNamespace(machine="test"))
    with pytest.raises(RuntimeError, match="Unique committed work"):
        c.retire_worktree(repo, source, "lane-newfiles", private, sync_state, ctx)
    assert source.exists()


def test_candidates_include_only_this_repos_copilot_copies(tmp_path: Path) -> None:
    repo, _, _ = make_worktree(tmp_path)
    nested = tmp_path / "copilot-worktrees/CRYPTO/current-name"
    prewarm = tmp_path / "copilot-worktrees/CRYPTO/prewarm-name"
    unrelated = tmp_path / "copilot-worktrees/OTHER/keep"
    c.git(repo, "worktree", "add", "-b", "current-name", str(nested))
    c.git(repo, "worktree", "add", "--detach", str(prewarm))
    c.git(repo, "worktree", "add", "-b", "other-name", str(unrelated))
    host = sync_state.Host()
    ctx = sync_state.make_context(
        repo, runner=host.runner, environ=host.environ, home=tmp_path, system=host.system
    )
    selected = dict(c.retirement_candidates(repo, tmp_path, sync_state, ctx))
    assert selected[nested] == "current-name"
    assert selected[prewarm] == ""
    assert selected[tmp_path / "CRYPTO-lane"] == "lane-newfiles"
    assert unrelated not in selected
    assert repo not in selected
