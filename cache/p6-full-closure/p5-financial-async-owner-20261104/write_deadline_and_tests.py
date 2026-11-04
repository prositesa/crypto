from pathlib import Path

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-financial-async-owner-20261104')
source = out / 'files/src/trader/sys/service/financial_owner.py'
text = source.read_text(encoding='utf-8')
text = text.replace('process/loop-death recovery remain separate. No native financial lock is moved.\n', 'process/loop-death recovery remain separate. No native financial lock is moved.\nThe explicit deadline is trusted caller DATA; genuine shim lease/Engine binding\nis not authenticated here and remains a separate composition prerequisite.\n')
anchor = '    def _run(self, operation: Callable[[], FinancialResult]) -> FinancialResult:\n'
replacement = '''    def _seconds(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(deadline_ns) is not int or type(now) is not int or now < 0:
            raise ValueError("FINANCIAL_NATIVE_DEADLINE_REQUIRED")
        remaining = deadline_ns - now
        if remaining <= 0:
            raise TimeoutError("FINANCIAL_DEADLINE_EXPIRED")
        return min(self._wait_ms * 1_000_000, remaining) / 1_000_000_000

    def _run(
        self, operation: Callable[[], FinancialResult], deadline_ns: int
    ) -> FinancialResult:
'''
assert text.count(anchor) == 1
text = text.replace(anchor, replacement)
text = text.replace('        return operation()  # The whole original native lock→writer→root path stays here.\n', '        self._seconds(deadline_ns)  # Refuse an expired job before any financial operation.\n        return operation()  # The whole original native lock→writer→root path stays here.\n')
text = text.replace('    def _start(self, operation: Callable[[], FinancialResult]) -> None:\n', '    def _start(self, operation: Callable[[], FinancialResult], deadline_ns: int) -> None:\n')
text = text.replace('        self._native = self._pool.submit(self._run, operation)\n', '        self._seconds(deadline_ns)\n        self._native = self._pool.submit(self._run, operation, deadline_ns)\n')
text = text.replace('    async def collect(self) -> FinancialResult | None:\n', '    async def collect(self, *, deadline_ns: int) -> FinancialResult | None:\n')
text = text.replace('        async with asyncio.timeout(self._wait_ms / _MS_PER_SECOND):\n', '        async with asyncio.timeout(self._seconds(deadline_ns)):\n')
text = text.replace('        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence\n', '        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence, *, deadline_ns: int\n')
text = text.replace('        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence\n', '        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence,\n        *, deadline_ns: int,\n')
text = text.replace('self._start(lambda: self._operations[0](key, order, evidence))', 'self._start(lambda: self._operations[0](key, order, evidence), deadline_ns)')
text = text.replace('self._start(lambda: self._operations[1](key, order, evidence))', 'self._start(lambda: self._operations[1](key, order, evidence), deadline_ns)')
text = text.replace('result = await self.collect()', 'result = await self.collect(deadline_ns=deadline_ns)')
text = text.replace('    async def close(self) -> FinancialResult | None:\n', '    async def close(self, *, deadline_ns: int) -> FinancialResult | None:\n')
text = text.replace('        self._closed = True\n        result = await', '        self._closed = True\n        if self._native is None:\n            self._forget()\n            return None\n        result = await')
text = text.replace('_MS_PER_SECOND = 1000\n', '')
source.write_bytes(text.encode('utf-8'))
tests = '''"""Real native writer/financial job lifetime; settings, deadlines and exchange facts DATA.

NativeFillRig supplies original FULL Store/OMS/risk/outbox paths. No sender, LIVE
permission or authenticated shim lease is created. Requires actual report-key
registration dependency, never a fabricated positive Registry/Settings seam.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.unit.config.support import row
from tests.unit.execution.test_native_oms_outcome import (
    assert_current, financial_count, native_fill_rig, partial,
)
from tests.unit.execution.test_oms import outbox
from tests.unit.execution.test_oms_fills import fill_count
from tests.unit.execution.test_order_table import native
from tests.unit.service.test_app import settings_at
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.config.settings import build_settings
from trader.execution.oms import FillTransition, OmsConflictError, OrderOutcomeTransition
from trader.sys.service.financial_owner import FinancialOwner
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection


def settings(tmp_path: Path, wait_ms: int) -> Settings:
    base = settings_at(tmp_path / "settings-DATA")
    return build_settings(base.bootstrap, (row(EXEC_REPORT_WAIT_MS, str(wait_ms)),))


@pytest.mark.parametrize("action", ["fill", "outcome"])
@pytest.mark.parametrize("stop", ["deadline", "cancel"])
def test_held_real_writer_keeps_one_original_job_after_caller_leaves_and_drains_before_release(
    tmp_path: Path, action: str, stop: str
) -> None:
    config = settings(tmp_path, 25)
    with native_fill_rig(tmp_path / "native") as current:
        store, financial = current.risk.runtime, current.risk.durable
        writer = current.fill.journal.owner
        before, events = financial_count(current), outbox(current.fill)
        original_root = financial.repository._root
        evidence = (partial(current) if action == "fill" else
                    native(current.fill.order, OrderStatus.CANCELED, Decimal(0), exchange_ms=1200))
        entered, release = Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            assert release.wait(15), "test must release actual held writer"

        with ThreadPoolExecutor(max_workers=1) as blocker:
            blocked = blocker.submit(writer.call, hold)
            assert entered.wait(5)
            owners: list[FinancialOwner] = []

            async def case() -> FillTransition | OrderOutcomeTransition:
                owner = FinancialOwner(config, store, financial, current.publisher)
                owners.append(owner)
                deadline = store.clock.monotonic_ns() + 10_000_000_000
                method = owner.fill if action == "fill" else owner.outcome
                progress: list[str] = []
                asyncio.get_running_loop().call_soon(progress.append, "control yielded")
                pending = asyncio.create_task(method(
                    current.fill.dispatch.key, current.fill.order, evidence, deadline_ns=deadline
                ))
                try:
                    if stop == "cancel":
                        await asyncio.sleep(0)
                        pending.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await pending
                    else:
                        with pytest.raises(TimeoutError):
                            await pending
                    assert progress == ["control yielded"]
                    assert owner.pending
                    assert owner.uncollected
                    assert owner.last_error is None
                    assert not owner.release_ready
                    assert not store._closed
                    assert financial.repository._root is original_root
                    held = owner._native
                    assert held is not None
                    with pytest.raises(RuntimeError, match="UNCOLLECTED"):
                        await method(current.fill.dispatch.key, current.fill.order, evidence,
                                     deadline_ns=deadline)
                    with pytest.raises(TimeoutError):
                        await owner.close(deadline_ns=deadline)
                    assert owner._native is held
                    assert not store._closed
                    release.set()
                    await asyncio.wrap_future(held)
                    assert not owner.pending
                    assert owner.uncollected
                    result = await owner.close(deadline_ns=deadline)
                    assert isinstance(result, (FillTransition, OrderOutcomeTransition))
                    assert owner.release_ready
                    assert await owner.close(deadline_ns=deadline) is None
                    return result
                finally:
                    release.set()
                    held = owner._native
                    if held is not None:
                        await asyncio.wrap_future(held)
                    await owner.close(deadline_ns=deadline)

            try:
                result = asyncio.run(case())
            finally:
                release.set()
                blocked.result(timeout=10)
                for owner in owners:
                    owner._pool.shutdown(wait=True, cancel_futures=False)  # Actual physical reap.
        assert not result.duplicate
        assert result.order.state is (OrderState.PARTIALLY_FILLED if action == "fill" else OrderState.CANCELED)
        assert financial_count(current) == before + 1
        assert len(outbox(current.fill)) == len(events) + 1
        assert fill_count(current.fill) == int(action == "fill")
        assert_current(current)
        assert not store._closed


def test_worker_failure_is_observed_once_and_prevents_new_admission(tmp_path: Path) -> None:
    config = settings(tmp_path, 2000)
    with native_fill_rig(tmp_path / "native") as current:
        before, events = financial_count(current), outbox(current.fill)
        bad = replace(current.fill.order, quantity=current.fill.order.quantity + Decimal(1))
        owners: list[FinancialOwner] = []

        async def case() -> None:
            owner = FinancialOwner(config, current.risk.runtime, current.risk.durable, current.publisher)
            owners.append(owner)
            deadline = current.risk.runtime.clock.monotonic_ns() + 10_000_000_000
            try:
                with pytest.raises(OmsConflictError):
                    await owner.fill(current.fill.dispatch.key, bad, partial(current), deadline_ns=deadline)
                assert owner.last_error == "OmsConflictError"
                assert not owner.uncollected
                with pytest.raises(RuntimeError, match="FAILED"):
                    await owner.fill(current.fill.dispatch.key, current.fill.order,
                                     partial(current), deadline_ns=deadline)
                assert await owner.close(deadline_ns=deadline) is None
                assert await owner.close(deadline_ns=deadline) is None
                assert owner.release_ready
            finally:
                await owner.close(deadline_ns=deadline)

        try:
            asyncio.run(case())
        finally:
            for owner in owners:
                owner._pool.shutdown(wait=True, cancel_futures=False)
        assert financial_count(current) == before
        assert outbox(current.fill) == events
        assert fill_count(current.fill) == 0
        assert_current(current)


def test_expired_deadline_refuses_before_any_job_or_financial_effect(tmp_path: Path) -> None:
    config = settings(tmp_path, 2000)
    with native_fill_rig(tmp_path / "native") as current:
        before = financial_count(current)
        owners: list[FinancialOwner] = []

        async def case() -> None:
            owner = FinancialOwner(config, current.risk.runtime, current.risk.durable, current.publisher)
            owners.append(owner)
            now = current.risk.runtime.clock.monotonic_ns()
            try:
                with pytest.raises(TimeoutError, match="DEADLINE_EXPIRED"):
                    await owner.fill(current.fill.dispatch.key, current.fill.order,
                                     partial(current), deadline_ns=now)
                assert not owner.uncollected
                assert await owner.close(deadline_ns=now) is None
                assert owner.release_ready
            finally:
                await owner.close(deadline_ns=now)

        try:
            asyncio.run(case())
        finally:
            for owner in owners:
                owner._pool.shutdown(wait=True, cancel_futures=False)
        assert financial_count(current) == before
        assert fill_count(current.fill) == 0
        assert_current(current)
'''
path = out / 'files/tests/unit/service/test_financial_owner.py'
path.parent.mkdir(parents=True, exist_ok=True)
assert not path.exists()
path.write_bytes(tests.encode('utf-8'))
print('Deadline API and native integration tests authored cache-only; no execution.')
