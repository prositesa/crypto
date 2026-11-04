from pathlib import Path
base=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-financial-async-owner-20261104')
a=base/'split-goals/retained-job-v1/files'
p=a/'src/trader/sys/service/retained_job.py';p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists()
p.write_bytes('''"""One same-loop native job: finite caller waits, retained work, explicit quiescence.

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
        self.clock, self.wait_ms = clock, wait_ms
        self._loop, self._collect_lock = asyncio.get_running_loop(), asyncio.Lock()
        self._native: Future[T] | None = None
        self._bridge: asyncio.Future[T] | None = None
        self._closed = self._pool_closed = False
        self._last_error: str | None = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="retained-job")

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("RETAINED_LOOP_CHANGED")

    def _seconds(self, deadline_ns: int) -> float:
        now = self.clock.monotonic_ns()
        if type(deadline_ns) is not int or type(now) is not int or now < 0:
            raise ValueError("RETAINED_NATIVE_DEADLINE_REQUIRED")
        remaining = deadline_ns - now
        if remaining <= 0:
            raise TimeoutError("RETAINED_DEADLINE_EXPIRED")
        return min(self.wait_ms * 1_000_000, remaining) / 1_000_000_000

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
'''.encode('utf-8'))
old=(base/'files/tests/unit/service/test_financial_owner.py').read_text(encoding='utf-8')
t=old[:old.index('\n\ndef test_worker_failure')]
t=t.replace('from dataclasses import replace\n','').replace('    OmsConflictError,\n','').replace('FillTransition, OmsConflictError, OrderOutcomeTransition','FillTransition, OrderOutcomeTransition')
t=t.replace('from trader.sys.service.financial_owner import FinancialOwner','from trader.sys.service.retained_job import RetainedJob').replace('from trader_domain.clock import ManualClock\n','')
t=t.replace('FinancialOwner','RetainedJob[FillTransition | OrderOutcomeTransition]')
t=t.replace('def assert_empty(owner: RetainedJob[FillTransition | OrderOutcomeTransition]) -> None:\n    assert not owner.uncollected\n    assert not owner.pending\n\n\n','')
t=t.replace('    method = owner.fill if action == "fill" else owner.outcome\n','''    operation = current.publisher.fill if action == "fill" else current.publisher.outcome

    async def method() -> FillTransition | OrderOutcomeTransition | None:
        owner.start(lambda: operation(current.fill.dispatch.key, current.fill.order, evidence),
                    deadline_ns=deadline)
        return await owner.collect(deadline_ns=deadline)
''')
start=t.index('    pending = asyncio.create_task(')
end=t.index('\n    try:',start)
t=t[:start]+'    pending = asyncio.create_task(method())'+t[end:]
start=t.index('        with pytest.raises(RuntimeError, match="UNCOLLECTED"):')
end=t.index('        async with asyncio.timeout(1):',start)
t=t[:start]+'''        with pytest.raises(RuntimeError, match="UNCOLLECTED"):
            await method()
'''+t[end:]
t=t.replace('''        release.set()
        await asyncio.wrap_future(held)
        assert_retained(owner, running=False)
        result = await owner.close(deadline_ns=deadline)
''','''        async with owner._collect_lock:
            cleanup = asyncio.create_task(owner.quiesce())
            await asyncio.sleep(0)
            assert not cleanup.done()
            release.set()
            await asyncio.wrap_future(held)
            assert_retained(owner, running=False)
        result = await cleanup
''')
t=t.replace('owner = RetainedJob[FillTransition | OrderOutcomeTransition](config, store, financial, current.publisher)','owner = RetainedJob[FillTransition | OrderOutcomeTransition](\n                    store.clock, wait_ms=config.get(EXEC_REPORT_WAIT_MS)\n                )')
t=t.replace('''"""Real native writer/financial job lifetime; settings, deadlines and exchange facts DATA.

NativeFillRig supplies original FULL Store/OMS/risk/outbox paths. No sender, LIVE
permission or authenticated shim lease is created. Requires actual report-key
registration dependency, never a fabricated positive Registry/Settings seam.
"""''','''"""Reusable retained-job owner over ORIGINAL native financial callbacks, facts DATA.

No new financial facade is imported. Actual FULL SQL/RAM/outbox oracles and
physical pool join precede disposal of the real native Store fixture.
"""''')
q=a/'tests/unit/service/test_retained_job.py';q.parent.mkdir(parents=True,exist_ok=True);assert not q.exists();q.write_bytes(t.encode('utf-8'))
print('A source and tests written; original ee170 files untouched')
