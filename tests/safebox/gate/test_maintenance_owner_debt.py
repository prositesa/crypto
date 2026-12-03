"""Actual owner FD-close debt remains visible after maintenance retirement."""

from __future__ import annotations

import errno
import os
import threading
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.safebox.test_unrestored_root_runtime import maintenance
from trader_safebox.gate.server import ListenerRetirementError
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path


def leaves(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(found for item in error.exceptions for found in leaves(item))
    return (error,)


def test_owner_retains_actual_close_failure_across_repeated_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listener = maintenance(tmp_path / "root.sock")
    listener.start_root_maintenance(SystemClock())
    node = listener._maintenance_owner.node
    actual_close = os.close
    failure = OSError(errno.EIO, "owner node close debt")
    calls: list[int] = []

    def close(fd: int) -> None:
        if fd == node:
            calls.append(fd)
            actual_close(fd)
            raise failure
        actual_close(fd)

    monkeypatch.setattr(os, "close", close)
    try:
        with pytest.raises(ListenerRetirementError) as first:
            listener.stop()
        assert first.value.exceptions == (failure,)  # The original leaf object (identity).
        with pytest.raises(ListenerRetirementError) as second:
            listener.stop()
        assert second.value.exceptions == (failure,)  # The same retained debt, never re-closed.
        assert calls == [node]
    finally:
        monkeypatch.setattr(os, "close", actual_close)
        with suppress(OSError, BaseExceptionGroup):
            listener.stop()


def test_owner_attempts_every_descriptor_and_retains_all_actual_close_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listener = maintenance(tmp_path / "root.sock")
    listener.start_root_maintenance(SystemClock())
    owner = listener._maintenance_owner
    descriptors = (owner.node, owner.lock, owner.directory)
    actual_close = os.close
    failures = {
        descriptors[0]: OSError(errno.EIO, "owner node close debt"),
        descriptors[2]: OSError(errno.EIO, "owner directory close debt"),
    }
    calls: list[int] = []

    def close(fd: int) -> None:
        if fd in descriptors:
            calls.append(fd)
        actual_close(fd)
        if fd in failures:
            raise failures[fd]

    monkeypatch.setattr(os, "close", close)
    try:
        with pytest.raises((OSError, BaseExceptionGroup)) as caught:
            listener.stop()
        assert calls == list(descriptors)
        assert all(
            any(item is error for item in leaves(caught.value)) for error in failures.values()
        )
    finally:
        monkeypatch.setattr(os, "close", actual_close)
        with suppress(OSError, BaseExceptionGroup):
            listener.stop()


def test_start_primary_and_actual_owner_close_error_are_both_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listener = maintenance(tmp_path / "root.sock")
    actual_close = os.close
    actual_start = threading.Thread.start
    primary = RuntimeError("maintenance start failed")
    cleanup = OSError(errno.EIO, "maintenance node close failed")
    node: list[int] = []

    def start(thread: threading.Thread) -> None:
        if thread.name == "sbox-maintenance-root":
            node.append(listener._maintenance_owner.node)
            raise primary
        actual_start(thread)

    def close(fd: int) -> None:
        actual_close(fd)
        if node and fd == node[0]:
            raise cleanup

    monkeypatch.setattr(threading.Thread, "start", start)
    monkeypatch.setattr(os, "close", close)
    try:
        with pytest.raises(BaseExceptionGroup) as caught:
            listener.start_root_maintenance(SystemClock())
        assert leaves(caught.value) == (primary, cleanup)
        with pytest.raises(ListenerRetirementError) as repeated:
            listener.stop()
        assert repeated.value.exceptions == (cleanup,)  # The retained start cleanup leaf.
    finally:
        monkeypatch.setattr(threading.Thread, "start", actual_start)
        monkeypatch.setattr(os, "close", actual_close)
        with suppress(OSError, BaseExceptionGroup):
            listener.stop()
