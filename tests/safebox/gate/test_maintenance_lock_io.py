"""Observe the real maintenance owner at its native open and close boundaries."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from tests.safebox.test_unrestored_root_runtime import maintenance
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_maintenance_owner_does_not_hold_its_ram_lock_during_actual_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listener = maintenance(tmp_path / "root.sock")
    real_open, real_close = os.open, os.close
    seen_open: list[bool] = []
    seen_close: list[bool] = []
    descriptors: set[int] = set()

    def held() -> bool:
        owner = listener._maintenance_owner
        lock = getattr(owner, "_state", None)
        return lock is not None and lock.locked()

    def observe_open(path: object, flags: int, mode: int = 0o777, **kwargs: object) -> int:
        if path == tmp_path:
            seen_open.append(held())
        return real_open(path, flags, mode, **kwargs)  # type: ignore[arg-type]

    def observe_close(fd: int) -> None:
        if fd in descriptors:
            seen_close.append(held())
        real_close(fd)

    monkeypatch.setattr(os, "open", observe_open)
    monkeypatch.setattr(os, "close", observe_close)
    try:
        listener.start_root_maintenance(SystemClock())
        owner = listener._maintenance_owner
        descriptors.update((owner.node, owner.lock, owner.directory))
        listener.stop()
        assert seen_open == [False]
        assert seen_close == [False, False, False]
    finally:
        listener.stop()
