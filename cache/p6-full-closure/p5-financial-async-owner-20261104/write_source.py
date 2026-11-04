from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/p5-financial-async-owner-20261104'
name = 'src/trader/sys/service/financial_owner.py'
source = '''"""One retained original financial job; caller timeout is not transaction failure.

Create/use on one event loop. Keep borrowed Store/risk/publication alive until
release_ready after close. A timed-out/cancelled close retains debt; it does not
authorize the caller's AsyncExitStack to dispose Store. Engine/stack wiring and
process/loop-death recovery remain separate. No native financial lock is moved.
"""

# ruff: noqa: SLF001 -- Pin actual native borrowed owners without synchronous writer I/O.
from __future__ import annotations

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from typing import TYPE_CHECKING

from trader.config.keys import REGISTERED_KEYS
from trader.config.settings import Settings
from trader.execution.oms import FillTransition, OrderOutcomeTransition
from trader.risk.durable_repository import native_method_matches
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.risk_wiring import DurableRiskPublication

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import LocalEvidence, OrderEvidence, OrderRecord

type FinancialResult = FillTransition | OrderOutcomeTransition
_ORIGINAL = (NativeOmsPublication.fill, NativeOmsPublication.outcome)
_MS_PER_SECOND = 1000


def _observe(future: asyncio.Future[FinancialResult]) -> None:
    if not future.cancelled():
        future.exception()  # Retain the job, but never lose an unawaited error to logging.


class FinancialOwner:
    def __init__(
        self, settings: Settings, store: ExecutionStoreRuntime,
        financial: DurableRiskPublication, publication: NativeOmsPublication,
    ) -> None:
        if (
            type(settings) is not Settings or type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
            or type(publication) is not NativeOmsPublication
        ):
            raise TypeError("ACTUAL_FINANCIAL_OWNERS_REQUIRED")
        keys = tuple(key for key in REGISTERED_KEYS if key.name == "exec.report_wait_ms")
        if len(keys) != 1:
            raise ValueError("FINANCIAL_REPORT_WAIT_NOT_REGISTERED")
        wait = settings.get(keys[0])
        if type(wait) is not int or wait <= 0:
            raise ValueError("FINANCIAL_REGISTERED_REPORT_WAIT_REQUIRED")
        self._settings, self._key, self._wait_ms = settings, keys[0], wait
        self._store, self._financial, self._publication = store, financial, publication
        self._writer, self._repository, self._clock = (
            publication._writer, financial.repository, store.clock
        )
        self._operations = (publication.fill, publication.outcome)
        self._loop, self._collect_lock = asyncio.get_running_loop(), asyncio.Lock()
        self._native: Future[FinancialResult] | None = None
        self._bridge: asyncio.Future[FinancialResult] | None = None
        self._closed = self._pool_closed = False
        self._last_error: str | None = None
        self._check()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="financial-owner")

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("FINANCIAL_OWNER_LOOP_CHANGED")

    def _check(self) -> None:
        wait = self._settings.get(self._key)
        if (
            type(wait) is not int or wait != self._wait_ms
            or type(self._writer) is not WriterThread
            or self._store._closed or self._writer._closed
            or self._store._core is not self._writer
            or self._store.clock is not self._clock or self._writer.clock is not self._clock
            or self._financial.repository is not self._repository
            or self._repository._store._writer is not self._writer
            or self._financial._store.owner is not self._writer
            or self._publication._writer is not self._writer
            or self._publication._repository is not self._repository
        ):
            raise ValueError("FINANCIAL_BORROWED_BINDING_CHANGED")
        for current, original in zip(self._operations, _ORIGINAL, strict=True):
            if not native_method_matches(current, self._publication, original):
                raise ValueError("FINANCIAL_ORIGINAL_OPERATION_CHANGED")

    def _run(self, operation: Callable[[], FinancialResult]) -> FinancialResult:
        self._check()
        return operation()  # The whole original native lock→writer→root path stays here.

    def _start(self, operation: Callable[[], FinancialResult]) -> None:
        self._same_loop()
        if self._closed or self._last_error is not None:
            raise RuntimeError("FINANCIAL_CLOSED_OR_FAILED")
        if self._native is not None:
            raise RuntimeError("FINANCIAL_COMPLETION_UNCOLLECTED")
        self._check()  # Raw same-owner checks only; no WriterThread.call on the event loop.
        self._native = self._pool.submit(self._run, operation)
        self._bridge = asyncio.wrap_future(self._native, loop=self._loop)
        self._bridge.add_done_callback(_observe)

    def _forget(self) -> None:
        self._native = self._bridge = None
        if self._closed and not self._pool_closed:
            self._pool.shutdown(wait=False, cancel_futures=False)
            self._pool_closed = True

    async def collect(self) -> FinancialResult | None:
        """Observe one result/error once; timeout/cancel retains the actual worker and debt."""
        self._same_loop()
        async with asyncio.timeout(self._wait_ms / _MS_PER_SECOND):
            async with self._collect_lock:
                if self._native is None:
                    return None
                bridge = self._bridge
                if bridge is None:
                    raise RuntimeError("FINANCIAL_JOB_BRIDGE_MISSING")
                try:
                    result = await asyncio.shield(bridge)
                except Exception as failure:
                    self._last_error = type(failure).__name__
                    self._forget()
                    raise
                else:
                    self._forget()
                    return result

    async def fill(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> FillTransition:
        self._start(lambda: self._operations[0](key, order, evidence))
        result = await self.collect()
        if not isinstance(result, FillTransition):
            raise RuntimeError("FINANCIAL_FILL_COMPLETION_UNAVAILABLE")
        return result

    async def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        self._start(lambda: self._operations[1](key, order, evidence))
        result = await self.collect()
        if not isinstance(result, OrderOutcomeTransition):
            raise RuntimeError("FINANCIAL_OUTCOME_COMPLETION_UNAVAILABLE")
        return result

    async def close(self) -> FinancialResult | None:
        """Stop admission, then observe/drain; a raised timeout/cancel means debt remains."""
        self._same_loop()
        self._closed = True
        result = await self.collect()
        self._forget()
        return result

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
        """Business job drained, not a success/rollback or physical thread-reap assertion."""
        return self._closed and self._native is None and self._pool_closed
'''
path = out / 'files' / name
path.parent.mkdir(parents=True, exist_ok=True)
assert not path.exists() and not (root / name).exists()
path.write_bytes(source.encode('utf-8'))
inputs = ['src/trader/sys/service/oms_publication.py', 'src/trader/sys/service/risk_wiring.py', 'src/trader/store/runtime.py', 'src/trader/store/writer_thread.py', 'src/trader/risk/durable_repository.py', 'src/trader/execution/oms.py', 'src/trader/config/keys.py', 'src/trader/config/deferred.py', 'src/trader/config/settings.py', 'tests/unit/execution/test_native_oms_outcome.py', 'tests/unit/execution/test_reservations_handoff.py', 'pyproject.toml', 'requirements.lock', 'requirements-dev.lock']
(out / 'readonly-input-pins.json').write_bytes((json.dumps({'files': {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in inputs}, 'effective_scope': 'ROOT007b547c7; P5 E4/E11/E17 async lifetime only; original financial/writer locks/transactions/seals unchanged', 'registered_key_dependency': 'exec.report_wait_ms currently DEFERRED, not registered; owner refuses until separate real registration. No fallback or fake positive value.'}, indent=2) + '\n').encode('utf-8'))
print('Financial owner source written cache only; actual report key dependency remains open.')
