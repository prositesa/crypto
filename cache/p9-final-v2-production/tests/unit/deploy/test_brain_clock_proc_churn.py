# ruff: noqa: INP001
"""Actual process births between native /proc reads; no stat, UID or mount is faked.

procfs root ``st_nlink`` is its fixed entries plus the KERNEL-WIDE process count, so
any process birth or exit on the same kernel (any container) changes it. These tests
start REAL child processes between the guarded reads and keep them alive across the
second read. They are unit controls of the proc-root projection only and confer no
peer, Root, UID, time-namespace, CLOCK stamp or readiness proof.
"""

from __future__ import annotations

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_clock_probe as probe
from deploy.router import brain_startup_coordinator as image

from trader.sys.service import brain_installation as core
from trader_harness.supervisor import account_control as supervisor

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import ModuleType

OWNERS = [core, image, supervisor]
IDS = ["core", "image", "supervisor"]
_SPAWN_LIMIT = 8
_CHILD = (sys.executable, "-I", "-c", "import time; time.sleep(120)")


def _proc_links() -> int:
    return Path("/proc").lstat().st_nlink


@contextmanager
def _births() -> Iterator[Callable[[], tuple[int, int]]]:
    """Start real children until the proc-root link count has actually moved."""
    children: list[subprocess.Popen[bytes]] = []

    def spawn() -> tuple[int, int]:
        start = _proc_links()
        for _ in range(_SPAWN_LIMIT):
            children.append(
                subprocess.Popen(
                    _CHILD,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
            current = _proc_links()
            if current != start:
                return start, current
        return start, _proc_links()

    try:
        yield spawn
    finally:
        for child in children:
            child.kill()
        for child in children:
            child.wait()


class _BirthOnLstat(os.PathLike[str]):
    """The real /proc path; its first lstat follows one real process birth."""

    def __init__(self, spawn: Callable[[], tuple[int, int]]) -> None:
        self.spawn = spawn
        self.seen: list[tuple[int, int]] = []

    def __fspath__(self) -> str:
        return "/proc"

    def lstat(self) -> os.stat_result:
        if not self.seen:
            self.seen.append(self.spawn())
        return Path("/proc").lstat()


@pytest.mark.parametrize("module", OWNERS, ids=IDS)
def test_actual_process_birth_between_context_reads_keeps_the_same_domain(
    module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform == "linux"
    quiet = module._clock_domain()
    native_features = module._clock_features
    seen: list[tuple[int, int]] = []
    with _births() as spawn:

        def features(process: int, namespaces: int, native: object) -> object:
            # Between the first and second context reads; the child stays alive.
            if not seen:
                seen.append(spawn())
            return native_features(process, namespaces, native)

        monkeypatch.setattr(module, "_clock_features", features)
        assert module._clock_domain() == quiet
    assert len(seen) == 1
    assert seen[0][0] != seen[0][1]


@pytest.mark.parametrize("module", OWNERS, ids=IDS)
def test_actual_process_birth_between_held_fd_and_path_reads_keeps_the_same_domain(
    module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform == "linux"
    quiet = module._clock_domain()
    with _births() as spawn:
        births = _BirthOnLstat(spawn)
        monkeypatch.setattr(module, "_CLOCK_PROC", births)
        assert module._clock_domain() == quiet
    assert len(births.seen) == 1
    assert births.seen[0][0] != births.seen[0][1]


def test_actual_process_births_around_peer_snapshots_keep_the_same_peer_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert sys.platform == "linux"
    view = probe._PeerView(cast("probe.Guard", image), os.getpid(), os.getuid(), os.getgid())
    try:
        before = view.snapshot()
        with _births() as spawn:
            moved = spawn()
            assert view.snapshot() == before
        assert moved[0] != moved[1]
        with _births() as spawn:
            births = _BirthOnLstat(spawn)
            monkeypatch.setattr(probe, "_PROC", births)
            assert view.snapshot() == before
        assert len(births.seen) == 1
        assert births.seen[0][0] != births.seen[0][1]
    finally:
        view.close()


def _rows() -> tuple[os.stat_result, os.stat_result, os.stat_result]:
    return (
        os.stat_result((0o40555, 101, 7, 80, 0, 0, 0, 0, 0, 0)),
        os.stat_result((0o40555, 202, 7, 9, 1120, 1120, 0, 0, 0, 0)),
        os.stat_result((0o40555, 303, 7, 2, 1120, 1120, 0, 0, 0, 0)),
    )


def _changed(info: os.stat_result, index: int) -> os.stat_result:
    values = list(info)
    values[index] += 1
    return os.stat_result(values)


@pytest.mark.parametrize("module", OWNERS, ids=IDS)
def test_proc_root_process_counter_is_not_part_of_the_context_identity(
    module: ModuleType,
) -> None:
    rows = _rows()
    baseline = module._clock_proc_identities(rows)
    assert tuple(map(len, baseline)) == (5, 6, 6)
    assert module._clock_proc_identities((_changed(rows[0], 3), rows[1], rows[2])) == baseline


@pytest.mark.parametrize("module", OWNERS, ids=IDS)
@pytest.mark.parametrize("field_index", [0, 1, 2, 4, 5])
def test_proc_root_device_inode_mode_and_credentials_still_fence_the_context(
    module: ModuleType, field_index: int
) -> None:
    rows = _rows()
    changed = (_changed(rows[0], field_index), rows[1], rows[2])
    assert module._clock_proc_identities(changed) != module._clock_proc_identities(rows)


@pytest.mark.parametrize("module", OWNERS, ids=IDS)
@pytest.mark.parametrize("row_index", [1, 2])
@pytest.mark.parametrize("field_index", [0, 1, 2, 3, 4, 5])
def test_process_and_namespace_directories_keep_every_identity_field(
    module: ModuleType, row_index: int, field_index: int
) -> None:
    rows = list(_rows())
    rows[row_index] = _changed(rows[row_index], field_index)
    changed = (rows[0], rows[1], rows[2])
    assert module._clock_proc_identities(changed) != module._clock_proc_identities(_rows())
