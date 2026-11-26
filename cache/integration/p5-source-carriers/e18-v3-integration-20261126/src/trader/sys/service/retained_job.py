"""One same-loop native job: finite caller waits, retained work, explicit quiescence.

Timeout/cancellation retains the job; no rollback, retry or Store disposal is
implied. The callback owns its complete synchronous transaction/lock path.
quiesce has no inner deadline: a retained outer cleanup task can await the real
callback before disposing its borrowed resources. Pool exit is separate; close
requests shutdown only after the callback has returned. No physical reap claim.
Absolute deadlines are trusted caller DATA in the supplied Clock domain.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock


def _observe[T](future: asyncio.Future[T]) -> None:
    if not future.cancelled():
        future.exception()


class RetainedJob[T]:
    def __init__(self, clock: Clock, *, wait_ms: int) -> None:
        if type(wait_ms) is not int or wait_ms <= 0:
            raise ValueError("RETAINED_POSITIVE_WAIT_REQUIRED")
        self._clock, self._wait_ms = clock, wait_ms
        self._loop, self._collect_lock = asyncio.get_running_loop(), asyncio.Lock()
        self._native: Future[T] | None = None
        self._bridge: asyncio.Future[T] | None = None
        self._closed = self._pool_closed = False
        self._pool_reaped = False
        self._reaping: asyncio.Task[None] | None = None
        self._last_error: str | None = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="retained-job")

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("RETAINED_LOOP_CHANGED")

    def _seconds(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(deadline_ns) is not int or type(now) is not int or now < 0:
            raise ValueError("RETAINED_NATIVE_DEADLINE_REQUIRED")
        remaining = deadline_ns - now
        if remaining <= 0:
            raise TimeoutError("RETAINED_DEADLINE_EXPIRED")
        return min(self._wait_ms * 1_000_000, remaining) / 1_000_000_000

    def _run(self, operation: Callable[[], T], deadline_ns: int) -> T:
        self._seconds(deadline_ns)
        return operation()

    def start(self, operation: Callable[[], T], *, deadline_ns: int) -> None:
        """Retain exactly one callback; no future/cancel handle escapes this owner."""
        self._same_loop()
        if self._closed or self._last_error is not None:
            raise RuntimeError("RETAINED_CLOSED_OR_FAILED")
        if self._native is not None:
            raise RuntimeError("RETAINED_COMPLETION_UNCOLLECTED")
        self._seconds(deadline_ns)
        self._native = self._pool.submit(self._run, operation, deadline_ns)
        self._bridge = asyncio.wrap_future(self._native, loop=self._loop)
        self._bridge.add_done_callback(_observe)

    def _forget(self) -> None:
        self._native = self._bridge = None
        if self._closed and not self._pool_closed:
            self._pool.shutdown(wait=False, cancel_futures=False)
            self._pool_closed = True

    async def _collect(self) -> T | None:
        async with self._collect_lock:
            if self._native is None:
                self._forget()
                return None
            bridge = self._bridge
            if bridge is None:
                raise RuntimeError("RETAINED_JOB_BRIDGE_MISSING")
            try:
                result = await asyncio.shield(bridge)
            except Exception as failure:
                self._last_error = type(failure).__name__
                self._forget()
                raise
            else:
                self._forget()
                return result

    async def collect(self, *, deadline_ns: int) -> T | None:
        """Observe once; caller timeout/cancellation retains the job and resources."""
        self._same_loop()
        async with asyncio.timeout(self._seconds(deadline_ns)):
            return await self._collect()

    async def close(self, *, deadline_ns: int) -> T | None:
        self._same_loop()
        self._closed = True
        if self._native is None:
            self._forget()
            return None
        return await self.collect(deadline_ns=deadline_ns)

    async def quiesce(self) -> T | None:
        """Stop admission; await actual completion without an inner cleanup timeout."""
        self._same_loop()
        self._closed = True
        return await self._collect()

    async def _reap(self) -> None:
        try:
            await self.quiesce()
        finally:
            # Completion is not thread exit. Keep this owned task until the
            # actual executor join returns, even if an observer is cancelled.
            await asyncio.to_thread(self._pool.shutdown, wait=True, cancel_futures=False)
            self._pool_reaped = True

    async def reap(self) -> None:
        """Drain and physically join this exact pool; cancellation retains the task."""
        self._same_loop()
        self._closed = True
        if self._reaping is None:
            self._reaping = asyncio.create_task(self._reap())
            self._reaping.add_done_callback(_observe)
        await asyncio.shield(self._reaping)

    @property
    def physical_reaped(self) -> bool:
        return self._pool_reaped

    @property
    def pending(self) -> bool:
        return self._native is not None and not self._native.done()

    @property
    def uncollected(self) -> bool:
        return self._native is not None

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def release_ready(self) -> bool:
        """Callback drained and shutdown requested; not success, rollback or pool reap."""
        return self._closed and self._native is None and self._pool_closed
