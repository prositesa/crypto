"""Real VenueCore fills and original TP planner DATA at the progress boundary.

Saved coordinates and request envelopes are declared unit DATA, never submitted
to a native Source/Guard. No Paper FULL, production hook or acceptance is claimed.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.test_emergency_requests import envelope
from tests.unit.paper import Intents, order, profile
from tests.unit.position.support import make_profile, r_target
from tests.unit.position.test_manager_runtime import _Clock, _trade
from tests.unit.service import test_management_runtime as owner_cases
from tests.unit.sim import core, frame
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.state import capture_engine
from trader.execution.engine import request_id
from trader.positions.native_journal import MANAGEMENT_STATE_ACTION
from trader.store.audit_db import AuditLog
from trader.sys.service.management_fill_progress import (
    PaperFillProgressUnavailableError,
    PaperManagementFillCut,
    PaperTakeProfitBindingV1,
    take_profit_binding_bytes,
    take_profit_binding_from_bytes,
)
from trader_domain.binance_write import build_write_request
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import OrderKind, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import TradeFillEvidence, TradeRecord, TradeState, trade_step
from trader_domain.guard_wire import GateOrigin, WriteRequest, encode
from trader_domain.manage_eval import tp_ladder
from trader_domain.paper_ports import PaperSaved, PaperState, PaperTransition, native_facts
from trader_domain.risk_intent import RiskBook, WorkingType
from trader_domain.risk_verdict import StopPlan
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path

    from trader.positions.manager import ManagedTrade, ManagementOpeningFillCut, ManagementRecord
    from trader.sys.service.management_runtime import NativeManagementRuntime
    from trader_domain.manage_vocab import TpSlice
    from trader_domain.venue_models import OrderRequest

D = Decimal


def _dispatch(request: OrderRequest, trade_ref: str) -> DispatchRecord:
    endpoint = next(
        row
        for row in WRITE_TABLE
        if row.segment is request.scope.segment and row.operation is WriteOperation.ORDER_NEW
    )
    declared = request.model_copy(update={"envelope": envelope()})
    if request.dispatch_key.purpose is DispatchPurpose.PRIMARY:
        # Original entry request/nonce DATA; no financial envelope is invented
        # or submitted to Source/Guard by this native-fill classification fixture.
        raw = encode(
            WriteRequest(
                request_id=request_id(request.dispatch_key),
                venue=request.scope.venue_id,
                segment=request.scope.segment.value,
                endpoint_id=endpoint.endpoint_id,
                params={
                    "symbol": request.key.symbol,
                    "side": request.side.value,
                    "quantity": str(request.quantity),
                    "type": request.order_type.value,
                    "price": str(request.price),
                    "timeInForce": request.tif.value if request.tif else "GTC",
                    "newClientOrderId": request.client_id,
                    "positionSide": "BOTH",
                    "reduceOnly": "false",
                },
                client_id=request.client_id,
                intent_id=request.dispatch_key.intent_id,
                envelope=None,
            )
        )
    else:
        raw = encode(
            build_write_request(
                WriteOperation.ORDER_NEW,
                declared,
                endpoint_id=endpoint.endpoint_id,
                request_id=request_id(request.dispatch_key),
                client_id=request.client_id,
                envelope=declared.envelope,
            )
        )
    return DispatchRecord(
        key=request.dispatch_key,
        scope=request.scope,
        instrument=request.key,
        family=profile().family,
        kind=OrderKind.ORDER,
        client_id=request.client_id,
        canonical_request=raw,
        request_hash=sha256(raw).hexdigest(),
        side=request.side,
        quantity=request.quantity,
        reduce_only=request.reduce_only,
        origin=GateOrigin.SYSTEM,
        trade_id=trade_ref,
        safety_exit=False,
        journal_source="DB",
        recv_window_ms=3000,
        horizon_local_ns=1,
        gate_request_sha256=sha256(raw).hexdigest(),
        tx2_boot_id="MODEL-not-issued",
        sign_ts_ms=None,
    )


def _native_cut(*, partial: bool = False) -> tuple[ManagedTrade, PaperManagementFillCut, TpSlice]:
    """Native entry, real planner slice, native opposite fills, then original E2 trade_step."""
    p = profile()
    venue, clock = core(p)
    venue.observe(frame(now=clock.now_utc_ns(), asks=(("101", "2"),)))
    entry = order(p, quantity="2", price="101")
    venue.accept(entry)
    base = _trade()
    stop = StopPlan(
        order_type="STOP_MARKET",
        trigger_price=D(98),
        working_type=WorkingType.MARK_PRICE,
        close_position=True,
        quantity=None,
    )
    native = TradeRecord(
        trade_id=base.trade_ref,
        scope=entry.scope,
        key=entry.key,
        family=p.family,
        state=TradeState.PENDING_ENTRY,
        entry_client_id=entry.client_id,
        entry_client_ids=(entry.client_id,),
        entry_side=entry.side,
        reference_price=D(101),
        stop=stop,
        filled_quantity=D(0),
        fill_ids=(),
        first_fill_mono_ns=None,
        protection_deadline_mono_ns=1,
        protection_verified_mono_ns=None,
        last_reconcile_mono_ns=None,
        closing_client_id=None,
        closing_order_id=None,
        entry_to_stop_window_ns=None,
        slippage_bps=None,
        verification_latency_ns=None,
    )
    frozen = make_profile(entry_price=D(101), quantity=D(2), take_profits=(r_target("1", "0.5"),))
    managed = replace(
        base,
        entry=base.entry.model_copy(
            update={
                "intent_id": entry.dispatch_key.intent_id,
                "book": entry.scope.book,
                "created_utc_ns": clock.now_utc_ns() - 1,
            }
        ),
        profile=frozen,
        fill_ns=clock.now_utc_ns(),
        entry_client_id=entry.client_id,
    )
    (target,) = tp_ladder(frozen, managed.filters, atr=D(1), quantity=D(2), filled=0)
    key = DispatchKey(entry.dispatch_key.intent_id, DispatchPurpose.PROTECT_TP, 0, 0)
    tp = order(
        p,
        serial=2,
        quantity=str(target.quantity),
        price=str(target.price),
        side=Side.SELL,
        reduce_only=True,
    ).model_copy(
        update={
            "dispatch_key": key,
            "client_id": client_id(key, ClientIdRole.TKP, BookLetter.PAPER, p.key.segment, 0),
        }
    )
    clock.advance_ns(NS_PER_MS)
    venue.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            bids=((str(target.price + 1), "0.5" if partial else "2"),),
        )
    )
    venue.accept(tp)
    state = PaperState(
        format_version=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
        scope=entry.scope,
        engines=(
            capture_engine(
                venue, book_update_id=2, mark_event_ms=None, captured_utc_ns=clock.now_utc_ns()
            ),
        ),
        contexts=(Intents().context(entry.dispatch_key), Intents().context(tp.dispatch_key)),
        wire_counter=0,
    )
    orders, fills = native_facts(state)
    native, _effects = trade_step(
        native, TradeFillEvidence(tuple(fact.fill for fact in fills), clock.monotonic_ns())
    )
    transition = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="MODEL-cut",
        operation="MARKET",
        input_digest="MODEL-not-FULL",
        expected_revision=0,
        utc_ns=clock.now_utc_ns(),
        state=state,
        orders=orders,
        fills=fills,
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    saved = PaperSaved(
        transition=transition, revision=1, sequence=1, audit_sequence=1, event_id="MODEL-cut:1"
    )
    dispatch = _dispatch(tp, managed.trade_ref)
    binding = PaperTakeProfitBindingV1(
        key=key,
        request_hash=dispatch.request_hash,
        target=target,
        prior_through=0,
        price_parameter="price",
    )
    return (
        managed,
        PaperManagementFillCut(
            saved=saved, trade=native, dispatches=(dispatch,), take_profits=(binding,)
        ),
        target,
    )


@pytest.mark.parametrize("partial", [False, True])
def test_actual_native_tp_fills_retain_original_slice_and_baseline(partial: bool) -> None:
    managed, captured, target = _native_cut(partial=partial)
    cut, completed = captured.opening(managed)
    assert cut.open_quantity == captured.trade.open_quantity
    assert cut.filled_quantity == D(2)
    assert cut.cursor.cumulative_quantity == (D("0.5") if partial else target.quantity)
    assert completed == (None if partial else target)
    assert len(captured.trade.fill_ids) == len(captured.saved.transition.fills)
    binding = captured.take_profits[0]
    assert take_profit_binding_from_bytes(take_profit_binding_bytes(binding)) == binding


@pytest.mark.parametrize(
    "fault", ["missing_tp", "hash", "price", "through", "foreign", "missing_fill"]
)
def test_actual_cut_refuses_missing_or_changed_original_join(fault: str) -> None:
    managed, captured, _target = _native_cut()
    binding = captured.take_profits[0]
    if fault == "missing_tp":
        captured = replace(captured, take_profits=())
    elif fault in {"hash", "price", "through"}:
        update = (
            {"request_hash": "1" * 64}
            if fault == "hash"
            else {"target": replace(binding.target, price=binding.target.price + 1)}
            if fault == "price"
            else {"prior_through": binding.target.through}
        )
        captured = replace(captured, take_profits=(binding.model_copy(update=update),))
    elif fault == "foreign":
        captured = replace(captured, trade=replace(captured.trade, trade_id="trd_foreign"))
    else:
        captured = replace(
            captured,
            trade=replace(
                captured.trade,
                fill_ids=(*captured.trade.fill_ids, ("missing-order", "missing-fill")),
            ),
        )
    if fault in {"foreign", "missing_fill"}:
        with pytest.raises(PaperFillProgressUnavailableError, match="PAPER_MANAGEMENT"):
            captured.opening(managed)
    else:
        cut, completed = captured.opening(managed)
        assert cut.open_quantity == captured.trade.open_quantity
        assert cut.cursor.cumulative_quantity == captured.trade.reduced_quantity
        assert cut.cursor.unresolved_take_profits == (captured.dispatches[0].request_hash,)
        assert completed is None


def test_same_native_cut_opens_and_replays_through_actual_core_full(tmp_path: Path) -> None:
    async def scenario() -> None:
        managed, captured, target = _native_cut()
        cut, completed = captured.opening(managed)
        clock = ManualClock(managed.fill_ns)
        async with owner_cases._runtime(tmp_path, clock) as (owner, _store, _writer):
            runtime, _port = owner_cases._logical(owner)
            # The corrected clock fixture must observe this real fill time.
            corrected = _Clock()
            corrected.now = managed.fill_ns + NS_PER_MS
            runtime._manager._clock = corrected
            opened = await runtime.open(
                managed,
                journal_deadline_ns=owner_cases.WAIT_NS,
                opening_fills=cut,
                take_profit=completed,
            )
            assert opened.state.quantity == captured.trade.open_quantity
            assert opened.state.tp_filled == target.through
            assert (
                await captured.deliver(
                    runtime, trade_ref=managed.trade_ref, journal_deadline_ns=owner_cases.WAIT_NS
                )
                == opened
            )
            await runtime.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("explicit_none", [False, True])
def test_legacy_open_keeps_original_underlying_call_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, explicit_none: bool
) -> None:
    async def scenario() -> None:
        async with owner_cases._runtime(tmp_path, ManualClock(0)) as (owner, _store, _writer):
            runtime, _port = owner_cases._logical(owner)
            original = runtime._manager.open
            calls: list[tuple[ManagedTrade, int]] = []

            async def legacy(trade: ManagedTrade, *, journal_deadline_ns: int) -> ManagementRecord:
                # This actual pre-extension signature intentionally accepts no new kwargs.
                calls.append((trade, journal_deadline_ns))
                return await original(trade, journal_deadline_ns=journal_deadline_ns)

            monkeypatch.setattr(runtime._manager, "open", legacy)
            trade = _trade()
            if explicit_none:
                opened = await runtime.open(
                    trade,
                    journal_deadline_ns=owner_cases.WAIT_NS,
                    opening_fills=None,
                    take_profit=None,
                )
            else:
                opened = await runtime.open(trade, journal_deadline_ns=owner_cases.WAIT_NS)
            assert calls == [(trade, owner_cases.WAIT_NS)]
            assert opened.external_fills is None
            await runtime.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("during", ["snapshot", "external"])
def test_cancelled_fill_delivery_collects_its_original_observation_before_redelivery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, during: str
) -> None:
    async def scenario() -> None:
        managed, captured, _target = _native_cut()
        cut, target = captured.opening(managed)
        async with owner_cases._runtime(tmp_path, ManualClock(managed.fill_ns)) as (
            owner,
            _store,
            writer,
        ):
            runtime, _port = owner_cases._logical(owner)
            corrected = _Clock()
            corrected.now = managed.fill_ns + NS_PER_MS
            runtime._manager._clock = corrected
            opened = await runtime.open(
                managed,
                journal_deadline_ns=owner_cases.WAIT_NS,
                opening_fills=cut,
                take_profit=target,
            )
            pause = owner_cases._Pause(
                monkeypatch, writer, "after", skip=0 if during == "snapshot" else 1
            )
            delivery = asyncio.create_task(
                captured.deliver(
                    runtime, trade_ref=managed.trade_ref, journal_deadline_ns=owner_cases.WAIT_NS
                )
            )
            try:
                await pause.started()
                original = runtime._observation_job
                assert original is not None
                delivery.cancel()
                pause.release.set()
                with pytest.raises(asyncio.CancelledError):
                    await delivery
                assert not original.cancelled()
                assert not runtime.uncollected
                assert (
                    await captured.deliver(
                        runtime,
                        trade_ref=managed.trade_ref,
                        journal_deadline_ns=owner_cases.WAIT_NS,
                    )
                    == opened
                )
            finally:
                pause.release.set()
                await asyncio.gather(delivery, return_exceptions=True)
                await runtime.close()

    asyncio.run(scenario())


def _at_original_fill(runtime: NativeManagementRuntime, fill_ns: int) -> None:
    corrected = _Clock()
    corrected.now = fill_ns + NS_PER_MS
    runtime._manager._clock = corrected


def _optional_full_failure(monkeypatch: pytest.MonkeyPatch, physical_fails: bool) -> RuntimeError:
    """Fail after the real INSERT, once, so actual Writer rollback remains observable."""
    failure = owner_cases._CallbackError("original fill FULL failed after INSERT")
    append = AuditLog.append_pending
    fail_once = physical_fails

    def append_original(self: AuditLog, *args: object, **kwargs: object) -> object:
        nonlocal fail_once
        result = append(self, *args, **kwargs)  # type: ignore[arg-type]
        if args and args[0] == MANAGEMENT_STATE_ACTION and fail_once:
            fail_once = False
            raise failure
        return result

    monkeypatch.setattr(AuditLog, "append_pending", append_original)
    return failure


def _observe_original_joins[T](
    monkeypatch: pytest.MonkeyPatch,
    original: asyncio.Task[T],
    delivery: object,
    shared: object | None = None,
) -> tuple[asyncio.Event, asyncio.Event, asyncio.Event]:
    """Observe exact actual shielding calls without changing their original Futures."""
    shield = asyncio.shield
    first_join, repeated_join, shared_join = asyncio.Event(), asyncio.Event(), asyncio.Event()
    joins = 0

    def observed_shield[U](awaitable: Awaitable[U]) -> asyncio.Future[U]:
        nonlocal joins
        result = shield(awaitable)
        if awaitable is original:
            if asyncio.current_task() is shared:
                shared_join.set()
            elif asyncio.current_task() is delivery:
                joins += 1
                if joins == 1:
                    first_join.set()
                elif joins == 2:
                    repeated_join.set()
        return result

    monkeypatch.setattr(asyncio, "shield", observed_shield)
    return first_join, repeated_join, shared_join


def _observe_external_starts(
    monkeypatch: pytest.MonkeyPatch,
    runtime: NativeManagementRuntime,
) -> list[asyncio.Task[ManagementRecord] | None]:
    original = runtime._manager.observe_external_fills
    starts: list[asyncio.Task[ManagementRecord] | None] = []

    async def observe(
        trade_ref: str,
        cut: ManagementOpeningFillCut,
        *,
        take_profit: TpSlice | None = None,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        starts.append(asyncio.current_task())
        return await original(
            trade_ref, cut, take_profit=take_profit, journal_deadline_ns=journal_deadline_ns
        )

    monkeypatch.setattr(runtime._manager, "observe_external_fills", observe)
    return starts


def _observe_captured_retirements(
    monkeypatch: pytest.MonkeyPatch,
    runtime: NativeManagementRuntime,
    captured: asyncio.Task[ManagementRecord],
) -> list[asyncio.Task[ManagementRecord] | None]:
    original = runtime._retire_observation
    observers: list[asyncio.Task[ManagementRecord] | None] = []

    def retire(job: asyncio.Task[ManagementRecord], key: tuple[object, ...] | None) -> None:
        if job is captured:
            observers.append(asyncio.current_task())
        original(job, key)

    monkeypatch.setattr(runtime, "_retire_observation", retire)
    return observers


@pytest.mark.parametrize("physical_fails", [False, True])
def test_repeated_cancel_waits_for_original_fill_full_and_preserves_physical_error(  # noqa: PLR0915 -- Two actual observers, repeated cancellation and FULL/rollback share one lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, physical_fails: bool
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep both real observers and the original physical outcome together.
        managed, captured, _target = _native_cut()
        baseline, _missing = replace(captured, take_profits=()).opening(managed)
        clock = ManualClock(managed.fill_ns)
        async with owner_cases._runtime(tmp_path, clock) as (
            owner,
            _store,
            writer,
        ):
            runtime, _port = owner_cases._logical(owner)
            _at_original_fill(runtime, managed.fill_ns)
            opened = await runtime.open(
                managed, journal_deadline_ns=owner_cases.WAIT_NS, opening_fills=baseline
            )
            failure = _optional_full_failure(monkeypatch, physical_fails)
            starts = _observe_external_starts(monkeypatch, runtime)
            shared: asyncio.Task[ManagementRecord] | None = None
            # Snapshot/read precede the actual semantic/debt-only FULL callback.
            pause = owner_cases._Pause(monkeypatch, writer, "before", skip=2)
            delivery = asyncio.create_task(
                captured.deliver(
                    runtime, trade_ref=managed.trade_ref, journal_deadline_ns=owner_cases.WAIT_NS
                )
            )
            try:
                await pause.started()
                original = runtime._observation_job
                assert original is not None
                retirements = _observe_captured_retirements(monkeypatch, runtime, original)
                actual_cut, target = captured.opening(managed)
                shared = asyncio.create_task(
                    runtime.observe_external_fills(
                        managed.trade_ref,
                        actual_cut,
                        take_profit=target,
                        journal_deadline_ns=owner_cases.WAIT_NS,
                    )
                )
                first_join, repeated_join, shared_join = _observe_original_joins(
                    monkeypatch, original, delivery, shared
                )
                # B has joined the SAME original child before A is cancelled.
                await asyncio.wait_for(shared_join.wait(), owner_cases.WAIT_S)
                delivery.cancel("first caller cancellation")
                await asyncio.wait_for(first_join.wait(), owner_cases.WAIT_S)
                delivery.cancel("second caller cancellation")
                await asyncio.wait_for(repeated_join.wait(), owner_cases.WAIT_S)
                assert not delivery.done()
                assert not original.cancelled()
                assert owner.pending
                # Both observers joined while admitted. Completion collection must
                # still use the original result after its DB wait bound expires.
                clock.advance_ns(owner_cases.WAIT_NS)
                assert clock.monotonic_ns() == owner_cases.WAIT_NS
                pause.release.set()
                if physical_fails:
                    with pytest.raises(type(failure)) as shared_failure:
                        await shared
                    assert shared_failure.value is failure
                    with pytest.raises(BaseExceptionGroup) as observed:
                        await delivery
                    assert len(observed.value.exceptions) == 2
                    cancellation, physical = observed.value.exceptions
                    assert isinstance(cancellation, asyncio.CancelledError)
                    assert str(cancellation) == "first caller cancellation"
                    assert physical is failure
                    saved = await runtime.snapshot_async(
                        managed.trade_ref, journal_deadline_ns=2 * owner_cases.WAIT_NS
                    )
                    assert saved == opened
                else:
                    shared_result = await shared
                    assert shared_result.remaining_quantity == opened.remaining_quantity
                    with pytest.raises(asyncio.CancelledError, match="first caller"):
                        await delivery
                assert starts == [original]
                assert retirements == [shared, delivery]
                assert not runtime.uncollected
                assert not owner.uncollected
                # A fresh observer has no foreign BUSY and cannot reapply quantity.
                actual = await captured.deliver(
                    runtime,
                    trade_ref=managed.trade_ref,
                    journal_deadline_ns=2 * owner_cases.WAIT_NS,
                )
                assert actual.remaining_quantity == opened.remaining_quantity
                assert actual.state.tp_filled == captured.take_profits[0].target.through
                assert actual.external_fills is not None
                assert actual.external_fills.unresolved_take_profits == ()
            finally:
                pause.release.set()
                jobs = (delivery,) if shared is None else (delivery, shared)
                await asyncio.gather(*jobs, return_exceptions=True)
                await runtime.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["missing_entry", "book", "nonce", "request_quantity"])
def test_entry_cumulative_requires_original_native_dispatch_lineage(fault: str) -> None:
    managed, captured, _target = _native_cut(partial=True)
    entry = next(row for row in captured.dispatches if row.key.purpose is DispatchPurpose.PRIMARY)
    if fault == "missing_entry":
        captured = replace(
            captured, dispatches=tuple(row for row in captured.dispatches if row is not entry)
        )
    elif fault == "book":
        managed = replace(
            managed, entry=managed.entry.model_copy(update={"book": RiskBook.SIMULATION})
        )
    elif fault == "nonce":
        other = next(
            row for row in captured.dispatches if row.key.purpose is DispatchPurpose.PROTECT_TP
        )
        assert other.client_id is not None
        managed = replace(managed, entry_client_id=other.client_id)
    else:
        assert entry.quantity is not None
        changed = replace(entry, quantity=entry.quantity + D(1))
        captured = replace(
            captured,
            dispatches=tuple(changed if row is entry else row for row in captured.dispatches),
        )
    with pytest.raises(PaperFillProgressUnavailableError, match=r"ENTRY|TRADE_CUT"):
        captured.opening(managed)
