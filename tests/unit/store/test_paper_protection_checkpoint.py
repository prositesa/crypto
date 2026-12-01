"""Checkpoint DATA controls over actual native matching and an actual Writer.

These tests do not issue a Source actor, create PRIMARY debt or fabricate a
checkpoint/completion receipt. Full producer/replay controls require the current
integrated receiver. Each mutation challenges one join in the DATA checker.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import Intents, order, profile
from tests.unit.sim import core, frame
from trader.adapters.paper.state import capture_engine
from trader.store import Store, core_database_settings
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper_protection as protection
from trader_domain.clock import SystemClock
from trader_domain.exchange_models import AlgoStatus, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_machine import AlgoRecord, AlgoState, PendingOp, TradeRecord, TradeState
from trader_domain.paper_ports import PaperState, native_facts
from trader_domain.risk_intent import WorkingType
from trader_domain.risk_verdict import StopPlan
from trader_domain.venue_models import AlgoRequest, AlgoType, RespType, StpMode

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.paper_ports import PaperEngineRecord, PaperFillFacts
    from trader_domain.venue_core import CoreAlgo

D = Decimal


@dataclass(frozen=True)
class NativeCoverData:
    image: protection._CheckpointImage
    engine: PaperEngineRecord
    fills: tuple[PaperFillFacts, ...]


@pytest.fixture
def physical_writer(tmp_path: Path) -> Iterator[WriterConnection]:
    settings = core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    with Store(SystemClock()) as store:
        yield store.open_writer(settings)


def _native_cover(*, triggered: bool = False) -> NativeCoverData:
    """Original VenueCore actually fills the entry and optionally its stop child."""
    p = profile()
    engine, clock = core(p)
    engine.observe(frame())
    entry = order(p)
    engine.accept(entry)
    engine.advance()
    assert engine.export_state().quantity == D(1)
    key = DispatchKey(entry.dispatch_key.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0)
    stop = AlgoRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=key,
        envelope=None,
        client_id=client_id(key, ClientIdRole.STP, BookLetter.PAPER, p.key.segment, 0),
        side=Side.SELL,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=D(90),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=False,
        close_position=True,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )
    placed = engine.conditional(stop)
    assert placed.status is AlgoStatus.NEW
    if triggered:
        clock.advance_ns(1_000_000)
        engine.observe(
            frame(
                sequence=2,
                now=clock.now_utc_ns(),
                mark="89",
                contract="89",
                bids=(("89", "100"),),
                asks=(("90", "100"),),
            )
        )
        assert engine.export_state().quantity == 0
    record = capture_engine(
        engine,
        book_update_id=2 if triggered else 1,
        mark_event_ms=None,
        captured_utc_ns=clock.now_utc_ns(),
    )
    state = PaperState(
        format_version=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
        scope=p.capabilities.scope,
        engines=(record,),
        contexts=(Intents().context(entry.dispatch_key), Intents().context(key)),
        wire_counter=0,
    )
    _, fills = native_facts(state)
    opening = tuple(row.fill for row in fills if row.fill.client_id == entry.client_id)
    assert sum((row.quantity for row in opening), D(0)) == 1
    actual = record.algos[0]
    algo = AlgoRecord(
        request=stop,
        family=p.family,
        protection_deadline_mono_ns=5_000_000_000,
        trigger_stall_ns=1_000_000_000,
        settle_window_ns=1_000_000,
        entry_client_id=entry.client_id,
        state=AlgoState.TRIGGERED if triggered else AlgoState.ACKED,
        algo_id=actual.algo_id,
        child_order_id=actual.child_order_id,
    )
    trade = TradeRecord(
        trade_id="trd_" + entry.dispatch_key.intent_id.removeprefix("ti_"),
        scope=p.capabilities.scope,
        key=p.key,
        family=p.family,
        state=TradeState.CLOSED if triggered else TradeState.OPEN_PROTECTED,
        entry_client_id=entry.client_id,
        entry_client_ids=(entry.client_id,),
        entry_side=Side.BUY,
        reference_price=D(101),
        stop=StopPlan(
            order_type="STOP_MARKET",
            trigger_price=D(90),
            working_type=WorkingType.MARK_PRICE,
            close_position=True,
            quantity=None,
        ),
        filled_quantity=D(1),
        fill_ids=tuple((row.fill.order_id, row.fill.trade_id) for row in fills),
        first_fill_mono_ns=0,
        protection_deadline_mono_ns=5_000_000_000,
        protection_verified_mono_ns=1,
        last_reconcile_mono_ns=None,
        closing_client_id=None,
        closing_order_id=None,
        entry_to_stop_window_ns=1,
        slippage_bps=None,
        verification_latency_ns=1,
        reduced_quantity=D(1) if triggered else D(0),
    )
    image = protection._CheckpointImage(
        trade, key.intent_id, "FLAT" if triggered else "VERIFIED", algo, (), unsettled=False
    )
    return NativeCoverData(image, record, fills)


def test_actual_native_working_stop_and_complete_fill_position_data(
    physical_writer: WriterConnection,
) -> None:
    case = _native_cover()
    protection._check_cover_position(physical_writer, case.image, case.fills, case.engine)
    protection._check_current_stop(physical_writer, case.image, case.engine)


@pytest.mark.parametrize("mutation", ["missing", "expired", "id", "price", "child"])
def test_historical_verified_does_not_replace_current_saved_stop(
    physical_writer: WriterConnection,
    mutation: str,
) -> None:
    case = _native_cover()
    algo = case.engine.algos[0]
    algos: tuple[CoreAlgo, ...]
    if mutation == "missing":
        algos = ()
    elif mutation == "expired":
        algos = (replace(algo, status=AlgoStatus.EXPIRED),)
    elif mutation == "id":
        algos = (replace(algo, algo_id="different-actual-algo"),)
    elif mutation == "price":
        algos = (replace(algo, request=algo.request.model_copy(update={"trigger_price": D(89)})),)
    else:
        algos = (replace(algo, child_order_id="unprocessed-child"),)
    changed = case.engine.model_copy(update={"algos": algos})
    with pytest.raises(AuditIntegrityError, match="ACTUAL_SAVED_STOP_REQUIRED"):
        protection._check_current_stop(physical_writer, case.image, changed)


@pytest.mark.parametrize(
    "mutation", ["pending", "undercovered", "wrong_intent", "wrong_kind", "renewed", "early"]
)
def test_cover_machine_requires_current_stop_coverage(
    physical_writer: WriterConnection,
    mutation: str,
) -> None:
    case = _native_cover()
    algo = case.image.algo
    assert algo is not None
    if mutation == "pending":
        changed = replace(case.image, algo=replace(algo, pending_op=PendingOp.CANCEL))
        reason = "VERIFIED_CURRENT_STOP_REQUIRED"
    elif mutation == "undercovered":
        request = algo.request.model_copy(
            update={"close_position": False, "reduce_only": True, "quantity": D("0.5")}
        )
        changed = replace(case.image, algo=replace(algo, request=request))
        reason = "CURRENT_STOP_COVERAGE_REQUIRED"
    elif mutation == "wrong_intent":
        changed = replace(case.image, intent_id="ti_" + "1" * 26)
        reason = "CURRENT_STOP_COVERAGE_REQUIRED"
    elif mutation == "wrong_kind":
        request = algo.request.model_copy(update={"algo_type": AlgoType.TAKE_PROFIT_MARKET})
        changed = replace(case.image, algo=replace(algo, request=request))
        reason = "CURRENT_STOP_COVERAGE_REQUIRED"
    elif mutation == "renewed":
        changed = replace(case.image, algo=replace(algo, protection_deadline_mono_ns=6_000_000_000))
        reason = "VERIFIED_CURRENT_STOP_REQUIRED"
    else:
        changed = replace(case.image, trade=replace(case.image.trade, first_fill_mono_ns=2))
        reason = "VERIFIED_CURRENT_STOP_REQUIRED"
    with pytest.raises(AuditIntegrityError, match=reason):
        protection._check_current_stop(physical_writer, changed, case.engine)


@pytest.mark.parametrize("mutation", ["missing_fill", "wrong_position", "wrong_entry_ids"])
def test_complete_position_join_rejects_missing_or_mismatched_fill_data(
    physical_writer: WriterConnection,
    mutation: str,
) -> None:
    case = _native_cover()
    fills, image, engine = case.fills, case.image, case.engine
    if mutation == "missing_fill":
        fills = ()
    elif mutation == "wrong_position":
        engine = engine.model_copy(update={"quantity": D(2)})
    else:
        image = replace(image, trade=replace(image.trade, fill_ids=(("other", "fill"),)))
    with pytest.raises(AuditIntegrityError, match="COMPLETE_POSITION_FILL_JOIN_REQUIRED"):
        protection._check_cover_position(physical_writer, image, fills, engine)


def test_actual_native_stop_child_flattens_and_matches_reducing_fill_data(
    physical_writer: WriterConnection,
) -> None:
    case = _native_cover(triggered=True)
    assert len(case.fills) == 2
    assert case.engine.algos[0].child_order_id == case.fills[1].fill.order_id
    protection._check_cover_position(physical_writer, case.image, case.fills, case.engine)
    protection._check_flat_cover(physical_writer, case.image, case.engine)


def test_flat_label_without_reducing_fills_cannot_close_obligation(
    physical_writer: WriterConnection,
) -> None:
    case = _native_cover()
    changed = replace(
        case.image,
        status="FLAT",
        trade=replace(case.image.trade, state=TradeState.CLOSED, reduced_quantity=D(1)),
    )
    with pytest.raises(AuditIntegrityError, match="COMPLETE_POSITION_FILL_JOIN_REQUIRED"):
        protection._check_cover_position(physical_writer, changed, case.fills, case.engine)


def test_flat_native_position_with_leftover_working_algo_is_not_closed(
    physical_writer: WriterConnection,
) -> None:
    case = _native_cover(triggered=True)
    changed = case.engine.model_copy(
        update={
            "algos": (replace(case.engine.algos[0], status=AlgoStatus.NEW, child_order_id=None),)
        }
    )
    with pytest.raises(AuditIntegrityError, match="ACTUAL_FLAT_CLEANUP_REQUIRED"):
        protection._check_flat_cover(physical_writer, case.image, changed)
