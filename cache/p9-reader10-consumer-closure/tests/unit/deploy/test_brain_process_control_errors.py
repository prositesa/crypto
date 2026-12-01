# ruff: noqa: INP001
"""Ordinary Linux callback/FD error precedence, never Root identity or native evidence.

The DATA shell does not call the Root-only constructor or enter its installation
context. Observation callbacks fail before any successful native identity check;
forwarded callbacks only retire descriptors owned by this test. The real UID1101
monitor/orphan/post-reap paths remain separate native coverage obligations.
"""

from __future__ import annotations

import errno
import os
import signal
import sys
from contextlib import ExitStack, contextmanager
from types import ModuleType
from typing import TYPE_CHECKING

import pytest
from tests.unit.deploy import brain_process_controls as controls

from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Real owned Linux descriptors")


class _OwnedPipe:
    """Own only these two real descriptors; cleanup never uses the injected close."""

    def __init__(self) -> None:
        self.reader, self.writer = os.pipe2(os.O_CLOEXEC)
        self.held = {self.reader, self.writer}
        self.native_close = os.close

    def retire(self, descriptor: int) -> None:
        assert descriptor in self.held
        self.native_close(descriptor)
        self.held.remove(descriptor)

    def cleanup(self, descriptor: int) -> None:
        if descriptor in self.held:
            self.retire(descriptor)


@contextmanager
def _owned_pipe() -> Iterator[_OwnedPipe]:
    owned = _OwnedPipe()
    with ExitStack() as cleanup:
        cleanup.callback(owned.cleanup, owned.reader)
        cleanup.callback(owned.cleanup, owned.writer)
        yield owned


def _require_retired(descriptor: int) -> None:
    caught: OSError | None = None
    try:
        os.fstat(descriptor)
    except OSError as error:
        caught = error
    assert caught is not None, "retired descriptor is still open"
    assert caught.errno == errno.EBADF


def _shell() -> controls.RootProcessObservation:
    """Uninstalled callback state, not a Root/native authority instance."""
    observer = object.__new__(controls.RootProcessObservation)
    observer.kernel = ModuleType("ordinary_callback_error_shell")
    observer.originals = {}
    observer.cell = controls.GRANDCHILD
    observer.clock = SystemClock()
    observer.leader = None
    observer.leader_exit = None
    observer.orphan = None
    observer.signals = []
    observer.orphan_signals = []
    observer.leader_fd = -1
    observer.orphan_fd = -1
    observer.closed = False
    return observer


def _group_members(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for item in error.exceptions for leaf in _group_members(item)]
    return [error]


def _require_primary(
    actual: BaseException, primary: BaseException, *secondary: BaseException
) -> None:
    assert actual is primary
    cause = actual.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    leaves = _group_members(cause)
    for expected in secondary:
        assert any(error is expected for error in leaves)


def _failure_flow(
    operation: str,
    observer: controls.RootProcessObservation,
    owned: _OwnedPipe,
    monkeypatch: pytest.MonkeyPatch,
    primary: BaseException,
    secondary: BaseException | None,
) -> tuple[Callable[[], None], list[tuple[object, ...]]]:
    """Install only observation errors and a descriptor-owning forwarded callback."""
    calls: list[tuple[object, ...]] = []

    def observe(_pid: int, _clock: SystemClock) -> dict[str, object] | None:
        raise primary

    def capture(_uid: int) -> None:
        raise primary

    def complete(*arguments: object) -> None:
        calls.append(arguments)
        owned.retire(owned.writer)
        if secondary is not None:
            raise secondary

    monkeypatch.setattr(controls, "_identity", observe)
    if operation == "kill_group":
        observer.kill_group = complete
        return lambda: observer._kill_group(os.getpid(), signal.SIGTERM), calls
    if operation == "sweep":
        observer.leader_exit = {}
        monkeypatch.setattr(observer, "_capture_orphan", capture)
        observer.sweep = complete
        return lambda: observer._sweep(os.getuid(), observer.clock), calls
    assert operation == "reap_call"
    # The first observation raises before any start/UID assertion is reached.
    observer.orphan = {"pid": os.getpid()}
    return lambda: observer._reap_call(os.getuid(), "_reap_uid", complete), calls


@pytest.mark.parametrize("operation", ["kill_group", "sweep", "reap_call"])
def test_first_observation_error_survives_mandatory_original_failure(
    operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = OSError(errno.EIO, "initiating observation failed")
    secondary = RuntimeError("mandatory original callback also failed")
    with _owned_pipe() as owned:
        invoke, calls = _failure_flow(operation, _shell(), owned, monkeypatch, primary, secondary)
        with pytest.raises((OSError, RuntimeError)) as caught:
            invoke()
        _require_primary(caught.value, primary, secondary)
        assert len(calls) == 1
        _require_retired(owned.writer)


@pytest.mark.parametrize("operation", ["kill_group", "sweep", "reap_call"])
def test_observation_refusal_still_forwards_original_once_when_it_returns(
    operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = OSError(errno.EIO, "read refused before original callback")
    with _owned_pipe() as owned:
        invoke, calls = _failure_flow(operation, _shell(), owned, monkeypatch, primary, None)
        with pytest.raises(OSError, match="read refused before original callback") as caught:
            invoke()
        assert caught.value is primary
        assert len(calls) == 1
        _require_retired(owned.writer)


def test_forwarded_failure_retains_the_primary_existing_cause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary = OSError(errno.EIO, "first observation failed")
    previous = ValueError("earlier initiating cause")
    primary.__cause__ = previous
    secondary = RuntimeError("mandatory signal callback failed")
    with _owned_pipe() as owned:
        invoke, calls = _failure_flow(
            "kill_group", _shell(), owned, monkeypatch, primary, secondary
        )
        with pytest.raises((OSError, RuntimeError)) as caught:
            invoke()
        _require_primary(caught.value, primary, previous, secondary)
        assert len(calls) == 1
        _require_retired(owned.writer)


def test_original_reap_error_without_an_observed_orphan_is_unchanged() -> None:
    observer = _shell()
    primary = OSError(errno.EIO, "original reap callback failed")
    calls: list[int] = []
    with _owned_pipe() as owned:

        def original(uid: int) -> None:
            calls.append(uid)
            owned.retire(owned.writer)
            raise primary

        with pytest.raises(OSError, match="original reap callback failed") as caught:
            observer._reap_call(os.getuid(), "_reap_uid", original)
        assert caught.value is primary
        assert calls == [os.getuid()]
        _require_retired(owned.writer)


@pytest.mark.parametrize("first_error_type", [RuntimeError, KeyboardInterrupt])
def test_non_oserror_close_does_not_skip_the_second_real_descriptor(
    first_error_type: type[BaseException], monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = LookupError("original owner operation failed")
    previous = ValueError("preexisting owner cause")
    primary.__cause__ = previous
    first = first_error_type("first close failed after real retirement")
    second = OSError(errno.EIO, "second close failed after real retirement")
    observer = _shell()
    attempts: list[int] = []
    with _owned_pipe() as owned:
        observer.leader_fd, observer.orphan_fd = owned.reader, owned.writer

        def close(descriptor: int) -> None:
            if descriptor not in {owned.reader, owned.writer}:
                owned.native_close(descriptor)
                return
            attempts.append(descriptor)
            owned.retire(descriptor)
            raise first if descriptor == owned.reader else second

        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close)
            with pytest.raises((LookupError, RuntimeError, KeyboardInterrupt, OSError)) as caught:
                observer.__exit__(type(primary), primary, None)
        _require_primary(caught.value, primary, previous, first, second)
        assert attempts == [owned.reader, owned.writer]
        assert observer.leader_fd == observer.orphan_fd == -1
        assert observer.closed is False
        _require_retired(owned.reader)
        _require_retired(owned.writer)


def test_two_oserror_closes_without_primary_keep_the_existing_group_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = OSError(errno.EIO, "first descriptor close observation failed")
    second = OSError(errno.ENOSPC, "second descriptor close observation failed")
    observer = _shell()
    attempts: list[int] = []
    with _owned_pipe() as owned:
        observer.leader_fd, observer.orphan_fd = owned.reader, owned.writer

        def close(descriptor: int) -> None:
            if descriptor not in {owned.reader, owned.writer}:
                owned.native_close(descriptor)
                return
            attempts.append(descriptor)
            owned.retire(descriptor)
            raise first if descriptor == owned.reader else second

        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close)
            with pytest.raises(BaseExceptionGroup) as caught:
                observer.__exit__(None, None, None)
        leaves = _group_members(caught.value)
        assert leaves == [first, second]
        assert attempts == [owned.reader, owned.writer]
        assert observer.closed is False
        _require_retired(owned.reader)
        _require_retired(owned.writer)
