"""Legacy actual PAPER request parity and declared BACKTEST L0 request DATA.

The PAPER node reuses the original real service/Risk/Writer/FULL scenario. Its
oracle is the inline builder preserved from Root3fe, not another factory call.
The BACKTEST inputs are validated model DATA, without approval or runtime credit.
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.risk.support import make_intent
from tests.unit.service import test_paper_management_origin as original_cases
from trader.execution.protection import Cover, ProtectionError, book_letter
from trader.store.repos.paper_protection import PaperProtectionOrigin
from trader.sys.service.paper_protection import NativePaperProtection
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.exec_plan import plan_management_order
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin
from trader_domain.manage_eval import management_intent
from trader_domain.manage_vocab import (
    STYLE_OF,
    ManageAction,
    ManagementIntentState,
    ManageReason,
    ManageStep,
)
from trader_domain.management_command import ManagementRequest
from trader_domain.risk_intent import IntentAction, IntentOrigin, RiskBook, TradeIntent
from trader_domain.venue_models import OrderRequest, OrderType, RespType, StpMode, Tif, VenueScope
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.service.native_paper_market_peer import _CrossingPeer

crossing_peer = original_cases.crossing_peer


def _backtest_case(action: ManageAction) -> tuple[OrderRequest, TradeIntent, ManageStep]:
    """Explicit BACKTEST genesis model operands, never relabelled PAPER state."""
    entry = make_intent(book=RiskBook.BACKTEST, origin=IntentOrigin.MANUAL)
    assert entry.action is IntentAction.ENTER_LONG
    assert entry.entry_price is not None
    assert entry.time_in_force is not None
    assert entry.protection is not None
    assert entry.protection.stop is not None
    scope = VenueScope(book=entry.book, venue_id=venue_of(entry.venue), segment=entry.venue)
    key = DispatchKey(entry.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    envelope = GateEnvelope(
        origin=GateOrigin.MANUAL,
        effect=GateEffect.RISK_INCREASING,
        reference_symbol=entry.reference_symbol,
        authority_ref=None,
        authority_kind=None,
        declared_stop=entry.protection.stop.trigger_price,
        worst_entry_price=entry.entry_price,
        target_leverage=None,
        margin_type=None,
        ceiling_set_sha256="a" * 64,
        guard_facts_sha256="b" * 64,
        facts_seq=1,
        mark_event_ms=entry.created_utc_ns // 1_000_000,
        bracket_sha256="c" * 64,
    )
    original = OrderRequest(
        scope=scope,
        key=entry.instrument_key,
        dispatch_key=key,
        envelope=envelope,
        client_id=client_id(key, ClientIdRole.MAN, BookLetter.BACKTEST, entry.venue, 0),
        side=Side.BUY,
        stp=StpMode.EXPIRE_TAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.LIMIT,
        quantity=Decimal(10),
        price=entry.entry_price,
        tif=Tif(entry.time_in_force.value),
        good_till_date_ms=None,
        reduce_only=False,
    )
    state = ManagementIntentState(
        quantity=original.quantity, stop=entry.protection.stop.trigger_price, state_ver=0
    )
    step = ManageStep(
        action=action,
        reason=ManageReason.REVIEW_INVALIDATED,
        category=None,
        style=STYLE_OF[action],
        stop=None,
        quantity=None
        if action is ManageAction.CANCEL_ENTRY
        else Decimal(2)
        if action is ManageAction.REDUCE
        else state.quantity,
        activate_price=None,
        callback_rate=None,
    )
    intent = management_intent(
        entry,
        trade_ref="trd_01JA0000000000000000000000",
        entry_client_id=original.client_id,
        state=state,
        step=step,
        trigger_ref="declared-backtest-management-order",
        now_ns=entry.created_utc_ns + 1,
    )
    return original, intent, step


def _plan(
    original: OrderRequest, intent: TradeIntent, step: ManageStep, *, side: Side = Side.BUY
) -> OrderRequest:
    return plan_management_order(
        original_request=original,
        intent=intent,
        step=step,
        scope=original.scope,
        key=original.key,
        entry_side=side,
    )


@pytest.mark.parametrize("action", [ManageAction.CLOSE, ManageAction.REDUCE])
def test_backtest_raw_reducing_plan_preserves_original_inputs(action: ManageAction) -> None:
    original, intent, step = _backtest_case(action)
    assert original.envelope is not None
    before = (
        canonical_bytes(original.model_dump(mode="json")),
        canonical_bytes(intent.model_dump(mode="json")),
    )
    request = _plan(original, intent, step)
    purpose = (
        DispatchPurpose.MANAGEMENT_CLOSE
        if action is ManageAction.CLOSE
        else DispatchPurpose.MANAGEMENT_REDUCE
    )
    role = ClientIdRole.CLS if action is ManageAction.CLOSE else ClientIdRole.RED
    assert request.dispatch_key == DispatchKey(intent.intent_id, purpose, 0, 0)
    assert request.client_id.startswith(role.value + BookLetter.BACKTEST.value)
    assert request.scope == original.scope
    assert request.key == original.key
    assert request.quantity == step.quantity
    assert request.side is Side.SELL
    assert request.reduce_only
    assert request.stp is StpMode.EXPIRE_MAKER
    assert request.resp_type is RespType.RESULT
    assert request.order_type is OrderType.MARKET
    assert request.price is None
    assert request.tif is None
    assert request.good_till_date_ms is None
    assert request.envelope is not None
    assert request.envelope.origin is GateOrigin.SYSTEM
    assert request.envelope.effect is GateEffect.RISK_REDUCING
    assert request.envelope.authority_ref is None
    assert request.envelope.worst_entry_price is None
    assert request.envelope.guard_facts_sha256 == original.envelope.guard_facts_sha256
    assert before == (
        canonical_bytes(original.model_dump(mode="json")),
        canonical_bytes(intent.model_dump(mode="json")),
    )
    with pytest.raises(ProtectionError, match="PROTECTION_BOOK_REFUSED"):
        book_letter(RiskBook.BACKTEST)


def test_reducing_plan_rejects_closed_inputs_without_required_action_facts() -> None:
    original, intent, step = _backtest_case(ManageAction.CLOSE)
    without_envelope = original.model_copy(update={"envelope": None})
    with pytest.raises(ValueError, match="MANAGEMENT_ORDER_FACTS_REQUIRED"):
        _plan(without_envelope, intent, step)
    with pytest.raises(ValueError, match="MANAGEMENT_ORDER_FACTS_REQUIRED"):
        _plan(original, intent, step, side=Side.UNKNOWN)
    cancelled, cancel_intent, cancel_step = _backtest_case(ManageAction.CANCEL_ENTRY)
    with pytest.raises(ValueError, match="MANAGEMENT_ORDER_FACTS_REQUIRED"):
        _plan(cancelled, cancel_intent, cancel_step)
    _other, _intent, reduce_step = _backtest_case(ManageAction.REDUCE)
    with pytest.raises(ValueError, match="MANAGEMENT_ORDER_ACTION_MISMATCH"):
        _plan(original, intent, reduce_step)
    with pytest.raises(ValueError, match="quantity must be above zero"):
        replace(step, quantity=Decimal(0))


def _legacy_request(
    command: ManagementRequest, origin: PaperProtectionOrigin, cover: Cover
) -> OrderRequest:
    """The original Root3fe inline request builder over the actual PAPER operands."""
    assert command.step.quantity is not None
    assert origin.request.envelope is not None
    purpose, role = (
        (DispatchPurpose.MANAGEMENT_CLOSE, ClientIdRole.CLS)
        if command.step.action is ManageAction.CLOSE
        else (DispatchPurpose.MANAGEMENT_REDUCE, ClientIdRole.RED)
    )
    key = DispatchKey(command.intent.intent_id, purpose, 0, 0)
    return OrderRequest(
        scope=cover.trade.scope,
        key=cover.trade.key,
        dispatch_key=key,
        envelope=replace(
            origin.request.envelope,
            origin=GateOrigin.SYSTEM,
            effect=GateEffect.RISK_REDUCING,
            authority_ref=None,
            authority_kind=None,
            worst_entry_price=None,
            target_leverage=None,
            margin_type=None,
        ),
        client_id=client_id(
            key, role, book_letter(cover.trade.scope.book), cover.trade.key.segment, 0
        ),
        side=Side.SELL if cover.trade.entry_side is Side.BUY else Side.BUY,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.MARKET,
        quantity=command.step.quantity,
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )


@contextmanager
def _observe_original_paper_request() -> Iterator[list[OrderRequest]]:
    monitor = sys.monitoring
    tool = next(index for index in range(6) if monitor.get_tool(index) is None)
    code = NativePaperProtection._run_management.__code__
    local = monitor.get_local_events(tool, code)
    observed: list[OrderRequest] = []

    def returned(actual: object, _offset: int, _result: object) -> None:
        if actual is not code:
            return
        fields = sys._getframe(1).f_locals
        request = fields.get("request")
        if request is None:
            return
        command, origin, cover = fields["command"], fields["origin"], fields["cover"]
        assert isinstance(command, ManagementRequest)
        assert isinstance(origin, PaperProtectionOrigin)
        assert isinstance(cover, Cover)
        assert isinstance(request, OrderRequest)
        expected = _legacy_request(command, origin, cover)
        assert canonical_bytes(request.model_dump(mode="json")) == canonical_bytes(
            expected.model_dump(mode="json")
        )
        observed.append(request)

    monitor.use_tool_id(tool, "actual-paper-management-order-parity")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield observed
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)


def test_actual_paper_request_matches_original_inline_builder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    with _observe_original_paper_request() as observed:
        original_cases.test_original_ai_primary_reaches_ordinary_management_writer(
            tmp_path, monkeypatch, crossing_peer, capfd
        )
    assert observed
    assert all(request.scope.book is RiskBook.PAPER for request in observed)
