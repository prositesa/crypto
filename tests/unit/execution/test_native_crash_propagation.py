"""Original Engine/Desk error flow with explicit SIM/MODEL failure ports.

No native Source, financial receipt, private read or exchange authority is made.
The original SliceReservation/LedgerSlices arithmetic and actual Engine methods
are used; deliberate port errors test propagation and retained uncertainty only.
"""

from __future__ import annotations

import asyncio
import sys
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_execution_tools as cases
from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from tests.unit.execution.test_native_trade_close import _held, _original_close
from trader.execution.engine import ExecStatus, ExecutionReport
from trader.execution.protection import ProtectionError, _native_recon_cover_image, _stop_probe
from trader.execution.tools import SliceReservation
from trader.risk.slices import LedgerSlices
from trader_domain.exec_machine import TradeAction, TradeCommandEvidence, trade_step

if TYPE_CHECKING:
    from types import CodeType

    from trader.execution.engine import SliceAdmission, SliceSender, TwapPort, TwapResult
    from trader.execution.protection import ProtectionDesk
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import TradeRecord
    from trader_domain.exec_plan import TwapSlice
    from trader_domain.risk_codes import RiskCode
    from trader_domain.risk_intent import RiskBook
    from trader_domain.risk_verdict import ApprovedOrderIntent


def failure(kind: str) -> BaseException | None:
    return {
        "success": None,
        "none": None,
        "normal": RuntimeError("MODEL ordinary failure"),
        "cancel": asyncio.CancelledError("MODEL observer cancelled"),
        "exit": SystemExit("MODEL process exit"),
        "interrupt": KeyboardInterrupt("MODEL process interrupt"),
    }[kind]


class CheckpointOwner:
    """Failure injection only; never a native checkpoint/receipt issuer."""

    def __init__(self) -> None:
        self.error: BaseException | None = None
        self.calls = 0

    async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
        assert desk.cover(trade_id).trade.trade_id == trade_id
        self.calls += 1
        await asyncio.sleep(0)
        if self.error is not None:
            raise self.error

    async def checkpoint_adjustment(
        self,
        desk: ProtectionDesk,
        before: TradeRecord,
        evidence: TradeCommandEvidence,
        moved: TradeRecord,
        *,
        deadline_ns: int,
    ) -> None:
        assert desk.cover(before.trade_id).trade is before
        assert trade_step(before, evidence)[0] == moved
        assert deadline_ns > desk._clock.monotonic_ns()
        self.calls += 1
        await asyncio.sleep(0)
        if self.error is not None:
            raise self.error


@pytest.mark.parametrize("target", ["protection", "adjustment"])
@pytest.mark.parametrize("kind", ["success", "normal", "cancel", "exit", "interrupt"])
def test_original_checkpoint_retains_every_failure_without_catching_process_crashes(
    target: str,
    kind: str,
) -> None:
    rig = filled_rig()
    owner = CheckpointOwner()
    rig.desk._bind_native_checkpoint(owner)

    async def scenario() -> None:
        await rig.desk.protect(rig.binding, rig.fills)
        cover = rig.desk.cover(TRADE_ID)
        image = _native_recon_cover_image(cover)
        assert not bool(rig.desk._checkpoint_failed)
        owner.error = failure(kind)
        before_calls = owner.calls

        async def checkpoint() -> None:
            if target == "protection":
                await rig.desk._checkpoint(cover)
            else:
                assert cover.algo is not None
                evidence = TradeCommandEvidence(
                    TradeAction.ADJUST,
                    _stop_probe(cover.algo.request, cover.trade.stop.trigger_price + Decimal(5)),
                    rig.clock.monotonic_ns(),
                    None,
                )
                moved, _effects = trade_step(cover.trade, evidence)
                await rig.desk._checkpoint_adjustment(
                    cover.trade,
                    evidence,
                    moved,
                    deadline_ns=rig.clock.monotonic_ns() + rig.keys.replace_max_gap_ms * 1_000_000,
                )

        if owner.error is None:
            await checkpoint()
            assert not rig.desk._checkpoint_failed
        else:
            with pytest.raises(type(owner.error)) as raised:
                await checkpoint()
            assert raised.value is owner.error
            assert rig.desk._checkpoint_failed
            with pytest.raises(ProtectionError, match="PROTECTION_CHECKPOINT_UNCONFIRMED"):
                await checkpoint()
        assert owner.calls == before_calls + 1
        assert _native_recon_cover_image(cover) == image

    asyncio.run(scenario())


def test_real_cancelled_lock_waiter_never_releases_another_original_holder() -> None:
    rig = filled_rig()

    async def scenario() -> None:
        owner, cover, _evidence, _chain = await _original_close(rig)
        lock = rig.desk._locks[TRADE_ID]
        await lock.acquire()
        waiting = asyncio.Event()
        worker: asyncio.Task[object] | None = None
        code = asyncio.Lock.acquire.__code__

        def acquiring(actual_code: CodeType, _offset: int) -> None:
            assert actual_code is code
            if asyncio.current_task() is worker:
                waiting.set()

        available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
        assert available
        tool = available[0]
        sys.monitoring.use_tool_id(tool, "original-lock-wait-cancellation")
        try:
            sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, acquiring)
            sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
            worker = asyncio.create_task(rig.desk._prepare_native_recon_absence(owner, cover))
            await asyncio.wait_for(waiting.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert not worker.done()
            assert lock.locked()
            worker.cancel()
            with pytest.raises(asyncio.CancelledError):
                await worker
            assert lock.locked()
            assert TRADE_ID not in rig.desk._native_recon_prepared
        finally:
            sys.monitoring.set_local_events(tool, code, 0)
            sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
            sys.monitoring.free_tool_id(tool)
            if worker is not None and not worker.done():
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
            lock.release()
        assert sys.monitoring.get_tool(tool) is None
        assert not lock.locked()

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["neutral", "single", "group", "chain"])
@pytest.mark.parametrize("error_kind", ["normal", "cancel", "exit", "interrupt"])
def test_original_native_preparation_releases_actual_acquired_lock_on_every_crash(
    kind: str,
    error_kind: str,
) -> None:
    rig = filled_rig()
    error = failure(error_kind)
    assert error is not None

    async def scenario() -> None:
        code = _native_recon_cover_image.__code__
        invoked = 0

        def interrupted(actual_code: CodeType, _offset: int) -> None:
            nonlocal invoked
            assert actual_code is code
            assert rig.desk._locks[TRADE_ID].locked()
            assert TRADE_ID not in rig.desk._native_recon_prepared
            invoked += 1
            raise error

        available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
        assert available
        tool = available[0]
        sys.monitoring.use_tool_id(tool, "original-preparation-crash-control")
        try:
            sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, interrupted)
            sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
            with pytest.raises(type(error)) as raised:
                async with _held(rig, kind):
                    raise AssertionError("injected crash must precede registration/yield")
            assert raised.value is error
        finally:
            sys.monitoring.set_local_events(tool, code, 0)
            sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
            sys.monitoring.free_tool_id(tool)
        assert sys.monitoring.get_tool(tool) is None
        assert invoked == 1
        assert TRADE_ID not in rig.desk._native_recon_prepared
        assert TRADE_ID not in rig.desk._native_recon_closes
        assert not rig.desk._locks[TRADE_ID].locked()
        async with rig.desk._locks[TRADE_ID]:
            assert rig.desk._locks[TRADE_ID].locked()

    asyncio.run(scenario())


def test_original_missing_adjustment_owner_keeps_sticky_checkpoint_debt() -> None:
    rig = filled_rig()

    class ProtectionOnly:
        async def checkpoint_protection(self, desk: ProtectionDesk, trade_id: str) -> None:
            assert desk is rig.desk
            assert trade_id == TRADE_ID

    rig.desk._bind_native_checkpoint(ProtectionOnly())

    async def scenario() -> None:
        await rig.desk.protect(rig.binding, rig.fills)
        cover = rig.desk.cover(TRADE_ID)
        assert cover.algo is not None
        image = _native_recon_cover_image(cover)
        evidence = TradeCommandEvidence(
            TradeAction.ADJUST,
            _stop_probe(cover.algo.request, cover.trade.stop.trigger_price + Decimal(5)),
            rig.clock.monotonic_ns(),
            None,
        )
        moved, _effects = trade_step(cover.trade, evidence)
        with pytest.raises(ProtectionError, match="PROTECTION_ADJUSTMENT_CHECKPOINT_REQUIRED"):
            await rig.desk._checkpoint_adjustment(
                cover.trade,
                evidence,
                moved,
                deadline_ns=rig.clock.monotonic_ns() + rig.keys.replace_max_gap_ms * 1_000_000,
            )
        assert rig.desk._checkpoint_failed
        assert _native_recon_cover_image(cover) == image

    asyncio.run(scenario())


class CleanupLedger(LedgerSlices):
    """Original SIM ledger owner; only asynchronous END's error is controlled."""

    error: BaseException | None = None
    ends = 0

    async def open_async(self, first: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
        assert deadline_ns > 0
        return super().open(first)

    async def commit_async(self, record: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
        assert deadline_ns > 0
        return super().commit(record)

    async def release_async(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        return super().release(record, filled)

    async def end_async(self, book: RiskBook, intent_id: str) -> RiskCode | None:
        self.ends += 1
        await asyncio.sleep(0)
        if self.error is not None:
            raise self.error
        return super().end(book, intent_id)


class RunFailure:
    """MODEL no-send run failure; the original Engine owns cleanup."""

    def __init__(self, error: BaseException) -> None:
        self.error = error

    async def run(
        self,
        sender: SliceSender,
        approved: ApprovedOrderIntent,
        slices: tuple[TwapSlice, ...],
        *,
        first: ExecutionReport,
        handoff_ns: int,
        reservation: SliceAdmission,
    ) -> TwapResult:
        assert sender is not None
        assert reservation is not None
        assert first.intent_id == approved.intent_id
        assert handoff_ns > 0
        assert slices == ()
        await asyncio.sleep(0)
        raise self.error


@pytest.mark.parametrize("original_kind", ["normal", "cancel"])
@pytest.mark.parametrize("cleanup_kind", ["none", "normal", "cancel", "exit", "interrupt"])
def test_original_engine_twap_cleanup_preserves_ordinary_failure_but_not_process_crash(
    original_kind: str,
    cleanup_kind: str,
) -> None:
    approved, rows = cases.slice_rows(3281)
    repository = cases.native(cases.reservation_ledger(approved))
    cases.bind_entry(repository, rows[0])
    ledger = CleanupLedger(repository, cases.Rows())
    held = SliceReservation(approved=approved, first=rows[0], port=ledger)
    tool_rig = cases.rig()
    intent, answer = cases.answered(3281)
    engine = tool_rig.engine(intent, answer)
    original, cleanup = failure(original_kind), failure(cleanup_kind)
    assert original is not None
    ledger.error = cleanup
    engine._twap = cast("TwapPort", RunFailure(original))
    engine._reservations[approved.intent_id] = held

    async def scenario() -> None:
        assert await held.open_async(deadline_ns=123456) is None
        before = repository.read(approved.book)
        first = ExecutionReport(
            approved.intent_id, ExecStatus.RECORDED, client_id=rows[0].client_id
        )
        expected = cleanup if isinstance(cleanup, SystemExit | KeyboardInterrupt) else original
        with pytest.raises(type(expected)) as raised:
            await engine._schedule(approved, (), first, 1)
        assert raised.value is expected
        assert ledger.ends == 1
        assert approved.intent_id not in engine._reservations
        if cleanup is not None:
            assert repository.read(approved.book) == before
        if isinstance(cleanup, Exception | asyncio.CancelledError):
            assert original.__cause__ is cleanup
            assert any(
                "TWAP END observation remains unresolved" in note for note in original.__notes__
            )
        elif cleanup is not None:
            assert raised.value is cleanup
            assert cleanup.__context__ is original

    asyncio.run(scenario())
