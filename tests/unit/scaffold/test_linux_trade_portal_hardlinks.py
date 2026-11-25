"""Real own-UID prefix hardlink closure, never a native Root/profile assertion."""

from __future__ import annotations

import errno
import os
import select
import stat
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from scripts import linux_trade_portal_data as data

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Callable

FUNCTIONAL_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _run(root: Path, *, boundary: Callable[[], None] | None = None) -> None:
    descriptor = os.open(root, data.DIR_FLAGS)
    before = root.stat()

    def check() -> None:
        held, named = os.fstat(descriptor), root.stat()
        assert (
            (held.st_dev, held.st_ino, held.st_mode, held.st_uid, held.st_gid)
            == (named.st_dev, named.st_ino, named.st_mode, named.st_uid, named.st_gid)
            == (before.st_dev, before.st_ino, before.st_mode, before.st_uid, before.st_gid)
        )
        if boundary is not None:
            boundary()

    try:
        data._retire_closed_prefix_fd(
            descriptor, frozenset({os.getuid()}), active=lambda: None, check_root=check
        )
    finally:
        data._close_retirement_fds([descriptor], sys.exception())


def _tree(tmp_path: Path) -> tuple[Path, Path, Path]:
    root = tmp_path / "prefix"
    nested = root / "backup"
    nested.mkdir(parents=True)
    first, second = root / "vault", nested / "vault.g3"
    first.write_bytes(b"opaque owned fixture")
    first.chmod(0o600)
    os.link(first, second)
    return root, first, second


def test_internal_aliases_retire_with_owned_link_and_ctime_progress(tmp_path: Path) -> None:
    root, first, second = _tree(tmp_path)
    assert first.stat().st_nlink == second.stat().st_nlink == 2
    before_fds = len(list(Path("/proc/self/fd").iterdir()))
    _run(root)
    assert list(root.iterdir()) == []
    assert len(list(Path("/proc/self/fd").iterdir())) == before_fds


def test_external_alias_refuses_before_any_unlink(tmp_path: Path) -> None:
    root, first, second = _tree(tmp_path)
    external = tmp_path / "outside"
    os.link(first, external)
    ordinary = root / "000-before-vault"
    ordinary.write_bytes(b"must survive complete preflight refusal")
    before = {
        path: data._retirement_identity(path.lstat())
        for path in (first, second, external, ordinary)
    }
    with pytest.raises(RuntimeError, match="LINKS_NOT_CLOSED_INSIDE_PREFIX"):
        _run(root)
    assert {path: data._retirement_identity(path.lstat()) for path in before} == before
    assert ordinary.read_bytes() == b"must survive complete preflight refusal"


def test_symlink_refuses_without_following_target_or_deleting_prior_leaf(tmp_path: Path) -> None:
    root = tmp_path / "prefix"
    root.mkdir()
    ordinary = root / "000-ordinary"
    ordinary.write_bytes(b"owned")
    target = tmp_path / "external"
    target.write_bytes(b"not part of prefix")
    (root / "zzz-link").symlink_to(target)
    with pytest.raises(RuntimeError, match="KIND_OR_LINKS"):
        _run(root)
    assert ordinary.read_bytes() == b"owned"
    assert target.read_bytes() == b"not part of prefix"
    assert stat.S_ISLNK((root / "zzz-link").lstat().st_mode)


@pytest.mark.parametrize("change", ["mode", "replace", "outside-link"])
def test_real_actor_change_after_full_plan_refuses_before_unlink(
    tmp_path: Path, change: str
) -> None:
    root, first, second = _tree(tmp_path)
    ready, done = threading.Event(), threading.Event()
    errors: list[BaseException] = []

    def mutate() -> None:
        try:
            if not ready.wait(FUNCTIONAL_SECONDS):
                raise TimeoutError("Race control boundary unavailable")  # noqa: TRY301 -- Real actor must stop before touching the fixture.
            if change == "mode":
                first.chmod(0o640)
            elif change == "replace":
                replacement = tmp_path / "replacement"
                replacement.write_bytes(b"replacement")
                replacement.replace(first)
            else:
                os.link(first, tmp_path / "late-outside")
        except BaseException as error:  # noqa: BLE001 -- Transfer the real actor failure to the joining test.
            errors.append(error)
        finally:
            done.set()

    calls = 0

    def boundary() -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            ready.set()
            assert done.wait(FUNCTIONAL_SECONDS)

    actor = threading.Thread(target=mutate, daemon=False)
    actor.start()
    try:
        with pytest.raises(RuntimeError, match="LEAF_CHANGED"):
            _run(root, boundary=boundary)
        assert first.exists()
        assert second.exists()
        assert errors == []
    finally:
        ready.set()
        actor.join(FUNCTIONAL_SECONDS)
        assert not actor.is_alive()


def test_primary_after_seal_closes_real_held_inode_and_keeps_existing_cause(tmp_path: Path) -> None:
    root, first, second = _tree(tmp_path)
    cause = LookupError("original cause")
    primary = OSError(errno.EIO, "declared boundary failure")
    primary.__cause__ = cause
    calls = 0
    before_fds = len(list(Path("/proc/self/fd").iterdir()))

    def boundary() -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise primary

    with pytest.raises(OSError, match="declared boundary failure") as caught:
        _run(root, boundary=boundary)
    assert caught.value is primary
    assert primary.__cause__ is cause
    assert first.stat().st_nlink == second.stat().st_nlink == 2
    assert len(list(Path("/proc/self/fd").iterdir())) == before_fds


def test_independent_actual_fd_close_failure_retains_primary_and_prior_cause() -> None:
    read, write = os.pipe()
    os.close(read)
    primary, prior = ValueError("primary"), LookupError("prior")
    primary.__cause__ = prior
    with pytest.raises(ValueError, match="primary") as caught:
        data._close_retirement_fds([write, read], primary)
    assert caught.value is primary
    assert isinstance(primary.__cause__, BaseExceptionGroup)
    assert primary.__cause__.exceptions[0] is prior
    with pytest.raises(OSError, match="Bad file descriptor") as closed:
        os.fstat(write)
    assert closed.value.errno == errno.EBADF


def test_real_expired_timer_refuses_without_unlink(tmp_path: Path) -> None:
    root, first, second = _tree(tmp_path)
    descriptor = os.open(root, data.DIR_FLAGS)
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    try:
        os.timerfd_settime_ns(timer, initial=1, interval=0)
        assert select.select([timer], [], [], FUNCTIONAL_SECONDS)[0]

        def active() -> None:
            if select.select([timer], [], [], 0)[0]:
                raise TimeoutError("actual timer expired")

        with pytest.raises(TimeoutError, match="actual timer expired"):
            data._retire_closed_prefix_fd(
                descriptor, frozenset({os.getuid()}), active=active, check_root=lambda: None
            )
        assert first.stat().st_nlink == second.stat().st_nlink == 2
    finally:
        data._close_retirement_fds([descriptor, timer], sys.exception())
