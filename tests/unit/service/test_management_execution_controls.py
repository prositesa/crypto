"""Native Writer ownership and native terminal-fill DATA controls.

The terminal reader control uses an actual VenueCore fill/expiry and declared
command/dispatch DATA. It submits no DATA record to a native Source, Gate or
Risk owner and creates no approval. The full native PAPER chain is tested by
test_paper_management_origin.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.test_emergency_requests import envelope as declared_envelope
from tests.unit.paper import order, profile
from tests.unit.position.test_manager_runtime import _runtime as model_runtime
from tests.unit.position.test_manager_runtime import _trade
from tests.unit.risk.support import TRADE_ID
from tests.unit.service import test_management_runtime as owner_cases
from tests.unit.sim import core, frame
from tests.unit.store import test_paper_protection_checkpoint as native_cases
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.engine import request_id
from trader.positions.manager import DispatchState, PendingAction
from trader.sys.service.management_execution import NativePaperManagementExecution
from trader.sys.service.paper_protection import _drain_management_original
from trader.sys.service.paper_protection_source import management_position_matches
from trader_domain.binance_write import build_write_request
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderKind, OrderStatus, Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import GateOrigin, encode
from trader_domain.manage_eval import management_intent, start_state
from trader_domain.manage_vocab import (
    REASON_CATEGORY,
    STYLE_OF,
    ManageAction,
    ManageReason,
    ManageStep,
)
from trader_domain.management_command import ManagementRequest
from trader_domain.paper_ports import project_order
from trader_domain.venue_models import StpMode
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.exec_machine import TradeRecord


class _ActionError(RuntimeError):
    pass


@pytest.mark.parametrize("failed", [False, True])
def test_child_retirement_preserves_foreign_original_core_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failed: bool
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1_700_000_000_000_000_000)
        async with owner_cases._runtime(tmp_path, clock) as (owner, _store, writer):
            pause = owner_cases._Pause(monkeypatch, writer, "after")
            observer = asyncio.create_task(
                owner.read_state(TRADE_ID, deadline_ns=owner_cases.WAIT_NS)
            )
            try:
                await pause.started()
                original_job, original_key = owner._job, owner._key
                assert original_job is not None
                assert not original_job.done()

                async def child() -> None:
                    try:
                        if failed:
                            raise _ActionError("original child failure")
                    finally:
                        await _drain_management_original(owner)

                if failed:
                    with pytest.raises(_ActionError, match="original child failure"):
                        await asyncio.create_task(child())
                else:
                    await asyncio.create_task(child())
                assert owner._job is original_job
                assert owner._key == original_key
                assert owner._caller is observer
                assert owner.uncollected
                pause.release.set()
                assert await observer is None
                assert not owner.uncollected
            finally:
                pause.release.set()
                if not observer.done():
                    await observer

    asyncio.run(scenario())


def _declared_close(
    *, trade_ref: str | None = None, quantity: Decimal | None = None
) -> ManagementRequest:
    """Pure existing normal-command producer over explicitly synthetic known-entry DATA."""
    trade = _trade()
    if trade_ref is not None:
        trade = replace(trade, trade_ref=trade_ref)
    state = start_state(trade.profile, fill_ns=trade.fill_ns)
    if quantity is not None:
        state = replace(state, quantity=quantity)
    step = ManageStep(
        action=ManageAction.CLOSE,
        reason=ManageReason.PLAN_INVALIDATED,
        category=REASON_CATEGORY[ManageReason.PLAN_INVALIDATED],
        style=STYLE_OF[ManageAction.CLOSE],
        stop=None,
        quantity=state.quantity,
        activate_price=None,
        callback_rate=None,
    )
    intent = management_intent(
        trade.entry,
        trade_ref=trade.trade_ref,
        entry_client_id=trade.entry_client_id,
        state=state,
        step=step,
        trigger_ref="declared-terminal-control",
        now_ns=trade.fill_ns,
    )
    assert intent.decision_id is not None
    return ManagementRequest(
        intent=intent,
        state_ver=state.state_ver,
        step=step,
        event_ref=intent.trigger_ref,
        created_ns=intent.created_utc_ns,
        parent_decision_id=intent.decision_id,
        decision_step=0,
    )


@pytest.mark.parametrize("changed", ["metadata", "quantity", "owner", "stop", "ambiguous"])
def test_handoff_compares_actual_ownership_quantity_stop_without_clock_metadata(
    changed: str,
) -> None:
    """Native matching supplies trade DATA; no altered row enters a Source/Writer."""
    trade = native_cases._native_cover().image.trade
    command = _declared_close(trade_ref=trade.trade_id, quantity=trade.open_quantity)
    current: tuple[TradeRecord, ...] = (trade,)
    if changed == "metadata":
        current = (replace(trade, protection_verified_mono_ns=2, last_reconcile_mono_ns=2),)
    elif changed == "quantity":
        current = (replace(trade, reduced_quantity=Decimal("0.5")),)
    elif changed == "owner":
        current = (replace(trade, trade_id="trd_" + "0" * 25 + "2"),)
    elif changed == "stop":
        current = (
            replace(trade, stop=trade.stop.model_copy(update={"trigger_price": Decimal(95)})),
        )
    else:
        current = (trade, trade)
    assert management_position_matches(command, (trade,), current) is (changed == "metadata")


@pytest.mark.parametrize(
    "observed_status",
    [OrderStatus.EXPIRED, OrderStatus.CANCELED, OrderStatus.EXPIRED_IN_MATCH, OrderStatus.UNKNOWN],
)
def test_actual_partial_market_expiry_retires_only_actual_fill_and_remaining_stays_open(
    observed_status: OrderStatus,
) -> None:
    command = _declared_close()
    p = profile()
    venue, clock = core(p)
    venue.observe(frame())
    venue.accept(order(p, quantity="10"))
    assert venue.export_state().quantity == 10
    clock.advance_ns(1_000_000)
    venue.observe(frame(sequence=2, now=clock.now_utc_ns(), bids=(("99", "3"),)))
    key = DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
    request = order(p, serial=2, quantity="10", side=Side.SELL, reduce_only=True).model_copy(
        update={
            "stp": StpMode.EXPIRE_MAKER,
            "dispatch_key": key,
            "client_id": client_id(key, ClientIdRole.CLS, BookLetter.PAPER, p.key.segment, 0),
        }
    )
    actual = venue.accept(request)
    assert actual.status is OrderStatus.EXPIRED
    assert actual.executed_quantity == 3
    assert venue.export_state().quantity == 7
    row = next(
        row
        for row in WRITE_TABLE
        if row.segment is request.scope.segment and row.operation is WriteOperation.ORDER_NEW
    )
    wire_request = request.model_copy(update={"envelope": declared_envelope()})
    wire = encode(
        build_write_request(
            WriteOperation.ORDER_NEW,
            wire_request,
            endpoint_id=row.endpoint_id,
            request_id=request_id(key),
            client_id=request.client_id,
            envelope=wire_request.envelope,
        )
    )
    record = DispatchRecord(
        key=key,
        scope=request.scope,
        instrument=request.key,
        family=p.family,
        kind=OrderKind.ORDER,
        client_id=request.client_id,
        canonical_request=wire,
        request_hash=sha256(wire).hexdigest(),
        side=request.side,
        quantity=request.quantity,
        reduce_only=True,
        origin=GateOrigin.SYSTEM,
        trade_id=command.intent.trade_ref,
        safety_exit=False,
        journal_source="DB",
        recv_window_ms=3000,
        horizon_local_ns=1,
        gate_request_sha256=sha256(wire).hexdigest(),
        tx2_boot_id="MODEL-not-issued",
        sign_ts_ms=None,
    )
    native = project_order(p, actual)
    # The native expiry/cumulative fill above is real. Other terminal/unknown
    # status spellings are explicit reader DATA controls, never issued to Source.
    observed = native.model_copy(update={"status": observed_status})
    progress = NativePaperManagementExecution._order_progress(command, observed, record, 1)
    assert progress.cumulative_filled == Decimal(3)
    if observed_status is OrderStatus.UNKNOWN:
        assert progress.state is DispatchState.UNKNOWN
        return
    assert progress.state is DispatchState.REJECTED

    async def apply() -> None:
        manager, *_ports = model_runtime()
        opened = await manager.open(_trade())
        pending = replace(opened, pending=(PendingAction(command=command),))
        result = manager._applied(pending, progress)
        assert result.remaining_quantity == 7
        assert not result.closed
        assert not result.pending
        assert result.completed_ids == (command.intent.intent_id,)
        assert manager._applied(result, progress) is result

    asyncio.run(apply())
