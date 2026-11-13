"""Deterministic Writer holds for the E17 runtime producer tests: real threads and Events.

Nothing spins (AGENTS.md lesson 5): a condition another thread makes true is polled with a real
1 ms tick, bounded by the functional wait; every other wait is an Event with that same bound.
"""

import threading
from collections.abc import Callable
from types import TracebackType
from typing import Final, Self, cast

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store.connection import WriterConnection
from trader.store.writer_thread import WriterThread

FUNCTIONAL_S: Final = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_TICK_S: Final = 0.001


def wait_until(predicate: Callable[[], bool]) -> None:
    """Return once ``predicate`` holds; fail after the functional bound."""
    tick = threading.Event()
    for _ in range(FUNCTIONAL_JOURNAL_WAIT_MS):
        if predicate():
            return
        tick.wait(_TICK_S)
    raise AssertionError("condition not reached within the functional wait")


def queued_jobs(owner: WriterThread) -> int:
    """Write jobs admitted to the owner's FIFO and not yet retired (running included)."""
    return owner._write_jobs


class Background[T]:
    """One call on its own thread; its result or exception is kept for the test thread."""

    def __init__(self, target: Callable[[], T], name: str = "background") -> None:
        self._target = target
        self.value: T | None = None
        self.error: BaseException | None = None
        self.done = threading.Event()
        self._thread = threading.Thread(target=self._run, name=name)
        self._thread.start()

    def _run(self) -> None:
        try:
            self.value = self._target()
        except BaseException as error:  # noqa: BLE001 - handed to the test thread unchanged
            self.error = error
        finally:
            self.done.set()

    def join(self) -> None:
        assert self.done.wait(FUNCTIONAL_S), "background call did not finish"
        self._thread.join(FUNCTIONAL_S)
        assert not self._thread.is_alive()

    def result(self) -> T:
        self.join()
        if self.error is not None:
            raise self.error
        return cast("T", self.value)


class HeldWriter:
    """One real job that occupies a WriterThread until ``release`` is set."""

    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner
        self.entered = threading.Event()
        self.release = threading.Event()
        self._call: Background[None] | None = None

    def _hold(self, _writer: WriterConnection) -> None:
        self.entered.set()
        if not self.release.wait(FUNCTIONAL_S):
            raise TimeoutError("held writer was never released")

    def __enter__(self) -> Self:
        self._call = Background(lambda: self.owner.call(self._hold), name="held-writer")
        assert self.entered.wait(FUNCTIONAL_S), "the hold never reached the Writer thread"
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.release.set()
        if self._call is not None:
            self._call.result()
