"""Actual default PRIMARY, protective close, Source STATE FULL and same-file restart.

Only the loopback exchange supplies price DATA. No completed outcome, risk state,
reservation release or protection result is installed by this test.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import FinancialRig, financial_rig, open_position
from tests.unit.paper.test_financial_venue_limits import execute_financial_order
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import STRATEGY_VERSION, make_limits, make_method
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_default_paper_full_path as full
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_operating_recovery as recovery_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from trader.execution.protection import ProtectionStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.risk.memory_store import bound_decision_context
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialUnavailableError,
    _completed_outcome,
    _completed_trade_outcomes,
    _economic_known,
    _initial_entry_share,
    _opening_initial_risk,
)
from trader.sys.service.paper_recovery import NativePaperRecoveryHeldError
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.market_quality import InputKind
from trader_domain.paper_financial import PaperIntentFinancial, encode_financial
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_money import CostTerms, loss_per_unit
from trader_domain.risk_records import plain_object
from trader_domain.risk_sizing import effective_risk_fraction, kelly_terms, reentry_clip
from trader_domain.risk_state import RiskPolicy, StateStatus
from trader_domain.risk_stats import RATIO_QUANTUM
from trader_domain.venue_models import CancelRequest, OrderStore
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.marketdata.events import EventSubscription
    from trader.risk.memory_store import BookSnapshot, CashHoldView
    from trader.store.repos.paper import _NativeFlatHistory
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.market_quality import GlobalVerdict, QualityPolicy
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.risk_inputs import TradeOutcome
    from trader_domain.risk_state import RiskState
    from trader_domain.venue_models import OrderRequest


crossing_peer = market_peer.crossing_peer
__all__ = ["crossing_peer"]


def _next_intent(
    original: TradeIntent, service: NativePaperService, observation: int
) -> TradeIntent:
    assert service.runtime is not None
    document = plain_object(original)
    document["created_utc_ns"] = service.runtime._clock.now_utc_ns()
    document["trigger_ref"] = f"{original.trigger_ref}-observation-{observation}"
    return TradeIntent.model_validate_json(canonical_bytes(document), strict=True)


def _retained_wait_facts(
    execution: NativePaperExecution, cut: PaperFinancialCut
) -> dict[str, object]:
    """Bounded already-retained observations; no read job, new clock or authority."""
    saved = execution._last_market
    states = (saved.transition.state,) if saved is not None else cut.states
    engines = tuple(engine for state in states for engine in state.engines)
    return {
        "native_quantity": [str(engine.quantity) for engine in engines],
        "native_fills": sum(len(engine.fills) for engine in engines),
        "orders": [
            {
                "limit": None if row.request.price is None else str(row.request.price),
                "quantity": str(row.request.quantity),
                "status": row.status.value,
                "executed": str(row.executed_quantity),
                "resting": row.resting,
                "refusal": row.rejection_code,
                "expiry": row.expiry_reason,
                "ready_ns": row.ready_ns,
            }
            for engine in engines
            for row in engine.orders[:4]
        ],
        "frames": [
            None
            if engine.frame is None
            else {
                "bid": str(engine.frame.bids[0].price) if engine.frame.bids else None,
                "ask": str(engine.frame.asks[0].price) if engine.frame.asks else None,
                "mark": str(engine.frame.mark_price),
                "utc_ns": engine.frame.utc_ns,
            }
            for engine in engines
        ],
    }


async def _wait_cut(
    service: NativePaperService,
    subscription: EventSubscription,
    *,
    deadline_ns: int,
    closed: bool,
) -> _NativeFlatHistory:
    runtime = service.runtime
    assert runtime is not None
    paper = runtime._paper
    assert paper is not None
    while True:
        history = await paper.native_flat_history()
        cut = history.financial
        assert cut is not None
        quantity = sum(engine.quantity for state in cut.states for engine in state.engines)
        ready = quantity == 0 and bool(cut.completed_roundtrips) if closed else quantity > 0
        execution = service._execution
        assert execution is not None
        if execution._last_error is not None:
            raise execution._last_error
        # The financial FULL can precede protection and event acknowledgement.
        # The service publishes this MARKET only after its receiver finishes.
        observed = execution._last_market
        if ready and observed is not None:
            acknowledged = sum(engine.quantity for engine in observed.transition.state.engines)
            if acknowledged == quantity:
                return history
        remaining = deadline_ns - runtime._clock.monotonic_ns()
        assert remaining > 0, "actual native fill/close exceeded its original functional deadline"
        try:
            async with asyncio.timeout(remaining / 1_000_000_000):
                await subscription.get()
        except TimeoutError as error:
            try:
                counts = subscription.counters
                error.add_note(
                    "P6_NATIVE_WAIT "
                    + json.dumps(
                        {
                            **_retained_wait_facts(execution, cut),
                            "closed_phase": closed,
                            "dirty": execution._dirty,
                            "observed_dirty": execution._observed_dirty,
                            "market_task_done": execution._market is not None
                            and execution._market.done(),
                            "gate_open": execution._hub.view.verdict("BTCUSDT").gate_open,
                            "events": (counts.published, counts.delivered, counts.dropped),
                        },
                        sort_keys=True,
                    )
                )
            except Exception as diagnostic:  # noqa: BLE001 -- A diagnostic shape error cannot mask the original timeout.
                error.add_note("P6_NATIVE_WAIT_DIAGNOSTIC_FAILED " + type(diagnostic).__name__)
            raise


def _performance(states: tuple[RiskState, ...]) -> tuple[object, ...]:
    return tuple(
        (
            state.scope,
            state.outcomes_seen,
            state.consecutive_losses,
            state.resume_remaining,
            tuple((row.strategy_version_id, row.state) for row in state.kelly),
            state.day.realized_net,
        )
        for state in states
    )


async def _observe_outcome(
    service: NativePaperService, intent: TradeIntent
) -> tuple[TradeOutcome, ...]:
    runtime = service.runtime
    assert runtime is not None
    deadline = runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    await service.evaluate(intent, deadline_ns=deadline)
    financial = service._financial
    assert financial is not None
    result = financial.outcomes(RiskBook.PAPER)
    assert len(result) == 1
    return result


def _assert_original_r(
    service: NativePaperService, outcome: TradeOutcome, key: DispatchKey
) -> None:
    execution = service._execution
    assert execution is not None
    repository = execution._repository
    record = execution._records.record(key)
    assert record is not None
    receipt = _economic_known(repository._capture_root(), record)
    assert receipt.context is not None
    original = bound_decision_context(receipt.context).payload.decision
    approval = receipt.answer.approval
    assert approval is not None
    cut = repository._source.economic_source.validated_originals()[0]
    assert cut.completed_roundtrips is not None
    completed = next(row for row in cut.completed_roundtrips if row.trade_ref == outcome.trade_ref)
    assert len(completed.opening_legs) == 1
    (leg,) = completed.opening_legs
    engine = next(
        engine
        for state in cut.states
        for engine in state.engines
        if engine.profile.key == outcome.key
    )
    fill = next(
        fill
        for ordinal, fill in enumerate(engine.fills, 1)
        if f"PAPERF-{outcome.key.text}-{ordinal}" == leg.fill_id
    )
    planned = (
        Fraction(leg.quantity)
        * (Fraction(fill.price) - Fraction(approval.stop.trigger_price))
        * Fraction(engine.profile.contract_value)
    )
    exact_r = Fraction(outcome.pnl_net) / planned
    assert Fraction(outcome.r_net) <= exact_r < Fraction(outcome.r_net) + Fraction(RATIO_QUANTUM)
    fraction = receipt.answer.verdict.max_loss_fraction
    assert fraction is not None
    share = Fraction(fraction) * Fraction(leg.quantity) / Fraction(approval.quantity)
    assert (
        Fraction(outcome.risk_fraction)
        <= share
        < Fraction(outcome.risk_fraction) + Fraction(RATIO_QUANTUM)
    )
    assert outcome.quantity == completed.peak_quantity
    assert outcome.strategy_version_id == original.intent.strategy_version_id


def _original_hold(snapshot: BookSnapshot, reservation_id: str) -> CashHoldView:
    matches = tuple(row for row in snapshot.cash_holds if row.reservation_id == reservation_id)
    assert len(matches) == 1
    assert matches[0].native_amount > 0
    return matches[0]


async def _restart_performance(
    initial: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    exchange: actor_cases._DeclaredNativeExchange,
    expected: tuple[object, ...],
    outcomes: tuple[TradeOutcome, ...],
    original: TradeIntent,
    opening_hold: CashHoldView,
) -> None:
    rig, streams, settings, store = initial
    await asyncio.to_thread(store.close)
    reopened = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=store.journal_timeout_ms)
    try:
        await asyncio.to_thread(
            reopened.open_writer,
            core_database_settings(
                settings.bootstrap.data_path(), busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ),
            wait_for_dead_holder=True,
        )
        initial = rig, streams, settings, reopened
        with full._one_listed_contract(rig):
            async with full._default_runtime(initial, monkeypatch) as (owner, _public):
                with full._startup_primary_peer(owner, initial, exchange=exchange):
                    runtime = await owner.start_paper()
                    assert runtime is not None
                    service = owner.paper_service_for_admin()
                    assert service is not None
                    before = runtime.require_started_repository().read(RiskBook.PAPER)
                    assert before is not None
                    assert all(row.status is StateStatus.RESTORED for row in before.states)
                    assert _performance(before.states) == expected
                    assert _original_hold(before, opening_hold.reservation_id) == opening_hold
                    actual = await _observe_outcome(service, _next_intent(original, service, 3))
                    assert actual == outcomes
                    after = runtime.require_started_repository().read(RiskBook.PAPER)
                    assert after is not None
                    assert _performance(after.states) == expected
                    assert _original_hold(after, opening_hold.reservation_id) == opening_hold
    finally:
        await asyncio.to_thread(reopened.close)


def test_actual_protective_close_updates_performance_once_across_state_full_and_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: market_peer._CrossingPeer
) -> None:
    _actual_protective_close(tmp_path, monkeypatch, crossing_peer, split_stop=False)


def test_actual_native_stop_matches_two_book_levels_in_one_saved_delivery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: market_peer._CrossingPeer
) -> None:
    _actual_protective_close(tmp_path, monkeypatch, crossing_peer, split_stop=True)


def _split_stop_book(peer: market_peer._CrossingPeer, step: Decimal, entry: OrderRequest) -> None:
    assert peer.crossed is not None
    bids = peer.crossed["bids"]
    assert len(bids) >= 2
    assert step < entry.quantity
    peer.crossed["bids"] = ((bids[0][0], str(step)), *bids[1:])


def _assert_two_level_child(cut: PaperFinancialCut, entry: OrderRequest, step: Decimal) -> None:
    (engine,) = (
        engine
        for state in cut.states
        if state.scope == entry.scope
        for engine in state.engines
        if engine.profile.key == entry.key
    )
    (stop,) = (
        row for row in engine.algos if row.request.dispatch_key.purpose.value == "PROTECT_STOP"
    )
    (child,) = (row for row in engine.orders if row.order_id == stop.child_order_id)
    assert child.request.dispatch_key == stop.request.dispatch_key
    assert child.status.value == "FILLED"
    assert engine.quantity == 0
    first, last = child.fills
    assert first.price > last.price
    assert first.quantity == step
    assert first.quantity + last.quantity == entry.quantity


def _ntc_latency_diagnostic(quality: GlobalVerdict | None, policy: QualityPolicy) -> str:
    """Bounded already-stored facts; this observer is not the decision's input snapshot."""
    if quality is None:
        return "NTC_LATENCY_HELD_QUALITY: STORED_GLOBAL_UNAVAILABLE"
    evidence_names = {
        "samples",
        "minimum",
        "lag_p95_ms",
        "excess_ms",
        "lag_plus_uncertainty_ms",
        "loop_p99_ms",
    }
    rows: list[dict[str, object]] = []
    for row in quality.inputs:
        if row.kind not in (InputKind.LATENCY, InputKind.REST_RTT, InputKind.LOOP_LAG):
            continue
        rows.append(
            {
                "kind": row.kind.value,
                "state": row.state.value,
                "status": row.status.value,
                "reasons": tuple(reason.value for reason in row.reasons),
                "since_mono_ns": row.since_mono_ns,
                "enter_hold_ms": row.enter_hold_ms,
                "evidence": tuple(
                    (name, value) for name, value in row.evidence if name in evidence_names
                ),
                "rtt_observed_ms": tuple(
                    value
                    for name, value in row.evidence
                    if row.kind is InputKind.REST_RTT
                    and name.startswith("rtt_")
                    and name.endswith("_ms")
                ),
            }
        )
    return json.dumps(
        {
            "marker": "NTC_LATENCY_HELD_QUALITY",
            "scope": "LATEST_STORED_AFTER_SUBMIT_NOT_DECISION_BOUND",
            "as_of_mono_ns": quality.as_of_mono_ns,
            "global_state": quality.state.value,
            "global_codes": tuple(code.value for code in quality.ntc_codes),
            "inputs": rows,
            "fail_limits_ms": {
                "lag": policy.max_lag_ms,
                "lag_excess": policy.lag_excess_fail_ms,
                "rest_rtt": policy.rest_rtt_fail_ms,
                "loop_lag": policy.loop_lag_fail_ms,
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _actual_protective_close(  # noqa: PLR0915 -- Keep original native resources, first deadlines and same-file restart in one causal lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    *,
    split_stop: bool,
) -> None:
    # This changes external peer payloads only. The native clock, market parser,
    # financial producer, protection receiver, Source and Writer stay original.
    original_frame = market_peer._CrossingPeer.frame
    close_mark: list[Decimal] = []

    def frame(current: market_peer._CrossingPeer, name: str, raw: str | None) -> str | None:
        wire = original_frame(current, name, raw)
        if wire is None or not close_mark:
            return wire
        document = json.loads(wire)
        data = document["data"]
        if name in {"!markPrice@arr@1s", "!markPrice@arr", "btcusdt@markPrice@1s"}:
            for row in data if isinstance(data, list) else [data]:
                if row["s"] == "BTCUSDT":
                    row["p"] = row["i"] = row["P"] = str(close_mark[0])
        elif name == "btcusdt@kline_1m" and data["k"]["x"] is False:
            candle = data["k"]
            candle["c"] = str(close_mark[0])
            candle["h"] = str(max(Decimal(candle["h"]), close_mark[0]))
            candle["l"] = str(min(Decimal(candle["l"]), close_mark[0]))
        return json.dumps(document)

    monkeypatch.setattr(market_peer._CrossingPeer, "frame", frame)

    async def scenario() -> None:  # noqa: PLR0915 -- One original full lifecycle, with cleanup retained at each resource boundary.
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            assert isinstance(rig.clock, SystemClock)
            peer.serve_rest(rig)
            async with input_cases._offloop_actual_core(tmp_path, rig.clock) as (
                settings,
                store,
                _core,
            ):
                initial = rig, streams, settings, store
                exchange = actor_cases._declared_native_exchange(rig.futures.server_time_ms())
                with full._one_listed_contract(rig):
                    async with full._default_runtime(initial, monkeypatch) as (owner, _public):
                        with full._startup_primary_peer(owner, initial, exchange=exchange):
                            runtime = await owner.start_paper()
                            assert runtime is not None
                            service = owner.paper_service_for_admin()
                            assert service is not None
                            execution = service._execution
                            assert execution is not None
                            from tests.unit.service.test_default_paper_execution import (  # noqa: PLC0415 -- Existing actual Service intent helper, no Source replacement.
                                _actual_new_intent,
                            )

                            risk_fraction = "0.0012" if split_stop else "0.0003"
                            intent = _actual_new_intent(execution, risk_fraction=risk_fraction)
                            settings_deadline = (
                                rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            prepared = await owner.prepare_paper_settings(
                                intent, deadline_ns=settings_deadline
                            )
                            assert prepared.verdict is SettingsVerdict.READY
                            assert prepared.code is None
                            assert "LEVERAGE" in {op.value for op in prepared.writes}
                            deadline = (
                                rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            report = await owner.submit_paper(intent, deadline_ns=deadline)
                            assert report.code is None, _ntc_latency_diagnostic(
                                _public.hub._store.stored_global_verdict(), _public.hub._policy
                            )
                            assert report.order_state is OrderState.ACKED, report
                            key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                            record = execution._records.order(key)
                            assert record is not None
                            assert record.client_id == report.client_id
                            assert record.order_id is not None
                            held = execution._intake.latest(intent)
                            assert held is not None
                            assert held.answer is not None
                            approval = held.answer.approval
                            assert approval is not None
                            assert approval.entry_price is not None
                            assert approval.reservation_id is not None
                            opening = runtime.require_started_repository().read(RiskBook.PAPER)
                            assert opening is not None
                            opening_hold = _original_hold(opening, approval.reservation_id)
                            subscription = execution._hub.subscribe_events(
                                # TOP/MARK are change-only snapshots. HEALTH is the
                                # existing periodic publisher event that can follow
                                # the original asynchronous financial FULL completion.
                                (MarketEventKind.TOP, MarketEventKind.MARK, MarketEventKind.HEALTH),
                                (intent.symbol,),
                                3,
                                FeedPolicy.CONFLATE_BY_KEY,
                            )
                            try:
                                fill_deadline = (
                                    rig.clock.monotonic_ns()
                                    + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                                )
                                saved = execution._plans._owned().venue._saved
                                assert saved is not None
                                native_order = next(
                                    row
                                    for engine in saved.transition.state.engines
                                    for row in engine.orders
                                    if row.request.dispatch_key == key
                                )
                                assert native_order.status is OrderStatus.NEW
                                limit = native_order.request.price
                                assert limit is not None
                                assert limit <= approval.entry_price
                                # The plan may tighten the approval's risk operand.
                                # Cross the actual saved order's price, as the existing
                                # native market-delivery witness does.
                                bid, ask = crossing_peer.arm(limit, approval.price_tick)
                                assert bid < ask < limit
                                opened = await _wait_cut(
                                    service, subscription, deadline_ns=fill_deadline, closed=False
                                )
                                assert opened.financial is not None
                                assert opened.financial.completed_roundtrips == ()
                                desk = runtime.require_native_protection()._owner.desk
                                assert any(
                                    cover.status is ProtectionStatus.VERIFIED
                                    for cover in desk.covers()
                                )
                                assert crossing_peer.crossed is not None
                                crossing_peer.original = crossing_peer.crossed
                                crossing_peer.crossed = None
                                close_deadline = (
                                    rig.clock.monotonic_ns()
                                    + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                                )
                                crossing_peer.arm(approval.stop.trigger_price, approval.price_tick)
                                if split_stop:
                                    _split_stop_book(
                                        crossing_peer, approval.quantity_step, native_order.request
                                    )
                                close_mark.append(
                                    approval.stop.trigger_price - 2 * approval.price_tick
                                )
                                closed = await _wait_cut(
                                    service, subscription, deadline_ns=close_deadline, closed=True
                                )
                                assert closed.financial is not None
                                assert len(closed.financial.completed_roundtrips or ()) == 1
                                if split_stop:
                                    _assert_two_level_child(
                                        closed.financial,
                                        native_order.request,
                                        approval.quantity_step,
                                    )
                                    return
                                repository = runtime.require_started_repository()
                                actual_root = repository._capture_root()
                                machine = repository.machine_snapshot()
                                # Refusal-only DATA, never installed in the actual owner.
                                missing = replace(actual_root, receipts=MappingProxyType({}))
                                with pytest.raises(
                                    NativePaperFinancialUnavailableError,
                                    match="ORIGINAL_APPROVAL_RECEIPT_REQUIRED",
                                ):
                                    _completed_trade_outcomes(missing, closed.financial, machine)
                                with pytest.raises(
                                    NativePaperRecoveryHeldError,
                                    match="COMPLETE_ROUNDTRIP_HISTORY_REQUIRED",
                                ):
                                    _completed_trade_outcomes(
                                        actual_root,
                                        closed.financial.model_copy(
                                            update={"completed_roundtrips": None}
                                        ),
                                        machine,
                                    )
                                assert repository._capture_root() is actual_root
                                outcomes = await _observe_outcome(
                                    service, _next_intent(intent, service, 1)
                                )
                                assert outcomes[0].is_loss
                                _assert_original_r(service, outcomes[0], key)
                                snapshot = runtime.require_started_repository().read(RiskBook.PAPER)
                                assert snapshot is not None
                                expected = _performance(snapshot.states)
                                for state in snapshot.states:
                                    assert state.consecutive_losses == 1
                                    assert state.outcomes_seen == (outcomes[0].trade_ref,)
                                    assert state.kelly[0].state.trades == 1
                                    venue = state.scope.venue
                                    if venue is VenueId.BINANCE:
                                        assert state.day.realized_net.fraction == sum(
                                            row.net_usd_terms.fraction()
                                            for row in closed.financial.realized_closes or ()
                                        )
                                assert (
                                    await _observe_outcome(
                                        service, _next_intent(intent, service, 2)
                                    )
                                    == outcomes
                                )
                                repeated = runtime.require_started_repository().read(RiskBook.PAPER)
                                assert repeated is not None
                                assert _performance(repeated.states) == expected
                                assert (
                                    _original_hold(repeated, approval.reservation_id)
                                    == opening_hold
                                )
                            finally:
                                subscription.close()
                await _restart_performance(
                    initial, monkeypatch, exchange, expected, outcomes, intent, opening_hold
                )

    run_async(scenario())


def _calculated_outcomes(
    f: FinancialRig,
    stops: dict[DispatchKey, Decimal],
    entry_plans: dict[DispatchKey, tuple[Decimal, Decimal]],
) -> tuple[TradeOutcome, ...]:
    """Calculation-only operands: real native fills and explicit original plan DATA.

    This is not an original admitted receipt or a Source/FULL claim. The genuine
    Service test above separately verifies those owners and the same R formula.
    """
    cut = f.account().capture()
    assert cut.completed_roundtrips is not None
    profile = f.r.settings.profiles[0]
    spec = make_spec(tick=profile.price_tick)
    return tuple(
        _completed_outcome(
            row,
            sum(
                (
                    _opening_initial_risk(cut, row, leg, spec, stops[leg.dispatch_key])
                    for leg in row.opening_legs
                ),
                Fraction(0),
            ),
            _initial_entry_share(row, *entry_plans[row.opening_legs[0].dispatch_key]),
            STRATEGY_VERSION,
        )
        for row in cut.completed_roundtrips
    )


def _assert_initial_reentry_contract(outcome: TradeOutcome) -> None:
    clip = reentry_clip(
        (outcome,), key=outcome.key, now_utc_ns=outcome.closed_utc_ns, method=make_method()
    )
    assert clip is not None
    assert clip.quantity == 1
    assert clip.risk_fraction == Decimal("0.000112")
    effective = effective_risk_fraction(
        requested=Decimal("0.0005"),
        kelly_cap=Decimal("0.01"),
        per_trade_cap=Decimal("0.01"),
        multipliers=(),
        reentry_cap=clip.risk_fraction,
    )
    assert effective.fraction == clip.risk_fraction
    costs = CostTerms(
        entry_fee_rate=Decimal("0.0005"),
        exit_fee_rate=Decimal("0.0005"),
        funding_rate=Decimal(0),
        funding_intervals=3,
        slippage_k=Decimal(2),
    )
    wider_loss = loss_per_unit(
        side=outcome.direction,
        entry_price=Decimal(101),
        stop_price=Decimal(80),
        stop_slippage=Decimal("0.05"),
        costs=costs,
        contract_size=None,
    )
    # At a wider stop and a different equity, RK-54 still bounds both
    # actual loss budget and peak size by the losing entry's own contract.
    quantity = min(
        Fraction(clip.quantity),
        Fraction(20000) * Fraction(effective.fraction) / Fraction(wider_loss),
    )
    assert quantity < Fraction("0.11")
    assert quantity * Fraction(wider_loss) <= Fraction("2.24")


async def _open_partial_initial(f: FinancialRig) -> OrderRequest:
    first = order(f.r.settings.profiles[0], quantity="2", price="101")
    await execute_financial_order(f, first)
    opened = f.account().capture()
    assert opened.states[0].engines[0].quantity == 1
    assert opened.states[0].engines[0].orders[0].status is OrderStatus.PARTIALLY_FILLED
    cancel_key = DispatchKey(first.dispatch_key.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
    f.source.terms[cancel_key] = PaperIntentFinancial(
        dispatch_key=cancel_key, is_fast=False, declared_stop=None
    )
    cancellation = CancelRequest(
        scope=first.scope,
        key=first.key,
        dispatch_key=cancel_key,
        client_id=first.client_id,
        venue_order_id=None,
        store=OrderStore.ORDER,
    )
    canceled = await f.r.venue.cancel_order(
        DispatchToken(cancel_key), cancellation, deadline_ns=DEADLINE
    )
    assert canceled.snapshot is not None
    assert canceled.snapshot.status is OrderStatus.CANCELED
    return first


def test_actual_partial_before_add_uses_each_initial_leg_risk_and_peak_reentry_size(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "initial-risk-add") as f:
            first = await _open_partial_initial(f)
            partial = order(
                f.r.settings.profiles[0],
                serial=2,
                quantity="0.75",
                reduce_only=True,
                side=Side.SELL,
            )
            await execute_financial_order(f, partial)
            assert f.account().capture().states[0].engines[0].quantity == Decimal("0.25")
            f.restart()
            f.r.inputs.bids, f.r.inputs.asks = (
                ((Decimal(101), Decimal(100)),),
                ((Decimal(102), Decimal(100)),),
            )
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            added = order(f.r.settings.profiles[0], serial=3, quantity="0.75")
            f.source.declare(added)
            f.source.terms[added.dispatch_key] = PaperIntentFinancial(
                dispatch_key=added.dispatch_key, is_fast=False, declared_stop=Decimal(95)
            )
            await f.r.venue.submit_order(
                DispatchToken(added.dispatch_key), added, deadline_ns=DEADLINE
            )
            f.r.inputs.publish()
            await f.r.venue.refresh()
            assert f.account().capture().states[0].engines[0].quantity == 1
            final = order(f.r.settings.profiles[0], serial=4, reduce_only=True, side=Side.SELL)
            await execute_financial_order(f, final)
            cut = f.account().capture()
            assert cut.completed_roundtrips is not None
            (row,) = cut.completed_roundtrips
            assert row.quantity == Decimal("1.75")
            assert row.peak_quantity == 1
            spec = make_spec(tick=f.r.settings.profiles[0].price_tick)
            first_leg, add_leg = row.opening_legs
            assert _opening_initial_risk(cut, row, first_leg, spec, Decimal(90)) == 11
            assert _opening_initial_risk(cut, row, add_leg, spec, Decimal(95)) == Fraction("5.25")
            # Original sealed plan DATA already includes costs/slippage. The ADD's
            # different entry equity and whole-position plan cannot replace it.
            first_fraction = Decimal("22.4000001") / Decimal(100000)
            add_fraction = Decimal(10) / Decimal(20000)
            plans = {
                first.dispatch_key: (first_fraction, Decimal(2)),
                added.dispatch_key: (add_fraction, Decimal("0.75")),
            }
            (outcome,) = _calculated_outcomes(
                f,
                {first.dispatch_key: Decimal(90), added.dispatch_key: Decimal(95)},
                plans,
            )
            assert outcome.quantity == 1
            assert outcome.risk_fraction == Decimal("0.000112")
            assert outcome.risk_fraction != Decimal("0.0001625")  # historical R sum / first equity
            assert outcome.risk_fraction != first_fraction  # unfilled half of the original order
            exact_r = row.net_usd_terms.fraction() / Fraction("16.25")
            assert (
                Fraction(outcome.r_net)
                <= exact_r
                < Fraction(outcome.r_net) + Fraction(RATIO_QUANTUM)
            )
            _assert_initial_reentry_contract(outcome)
            with pytest.raises(
                NativePaperRecoveryHeldError, match="POSITIVE_ORIGINAL_ENTRY_RISK_REQUIRED"
            ):
                _initial_entry_share(row, None, Decimal(2))
            with pytest.raises(
                NativePaperRecoveryHeldError, match="ORIGINAL_PEAK_HOLDING_REQUIRED"
            ):
                _completed_outcome(
                    row.model_copy(update={"peak_quantity": None}),
                    Fraction("16.25"),
                    Fraction("0.000112"),
                    STRATEGY_VERSION,
                )
            saved = encode_financial(cut)
            f.restart()
            assert encode_financial(f.account().capture()) == saved

    run_async(scenario())


def test_actual_partial_then_late_fill_uses_actual_fill_prices_and_only_executed_quantity(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "initial-risk-late") as f:
            f.r.inputs.asks = ((Decimal(101), Decimal("0.4")),)
            f.r.inputs.publish(new_book=True)
            first = order(f.r.settings.profiles[0], price="102")
            await execute_financial_order(f, first)
            assert f.account().capture().states[0].engines[0].quantity == Decimal("0.4")
            assert f.account().capture().completed_roundtrips == ()
            f.restart()
            f.r.inputs.asks = ((Decimal(100), Decimal("0.6")),)
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            assert f.account().capture().states[0].engines[0].quantity == 1
            engine = f.account().capture().states[0].engines[0]
            assert engine.frame is not None
            assert engine.frame.asks[0].price == Decimal(100)
            # Resting maker fills retain their order's quoted price; the first
            # immediate fill consumed the better actual ask. Both are original
            # native fill facts, not the approval's worst-entry price.
            assert tuple((fill.price, fill.maker) for fill in engine.fills) == (
                (Decimal(101), False),
                (Decimal(102), True),
            )
            final = order(f.r.settings.profiles[0], serial=2, reduce_only=True, side=Side.SELL)
            await execute_financial_order(f, final)
            cut = f.account().capture()
            assert cut.completed_roundtrips is not None
            (row,) = cut.completed_roundtrips
            assert tuple(leg.quantity for leg in row.opening_legs) == (
                Decimal("0.4"),
                Decimal("0.6"),
            )
            spec = make_spec(tick=f.r.settings.profiles[0].price_tick)
            amounts = tuple(
                _opening_initial_risk(cut, row, leg, spec, Decimal(90)) for leg in row.opening_legs
            )
            assert amounts == (Fraction("4.4"), Fraction("7.2"))
            (outcome,) = _calculated_outcomes(
                f,
                {first.dispatch_key: Decimal(90)},
                {first.dispatch_key: (Decimal("0.000112"), Decimal(1))},
            )
            assert outcome.risk_fraction == Decimal("0.000112")
            exact_r = row.net_usd_terms.fraction() / Fraction("11.6")
            assert (
                Fraction(outcome.r_net)
                <= exact_r
                < Fraction(outcome.r_net) + Fraction(RATIO_QUANTUM)
            )
            with pytest.raises(NativePaperRecoveryHeldError, match="POSITIVE_INITIAL_STOP_RISK"):
                _opening_initial_risk(cut, row, row.opening_legs[0], spec, Decimal(101))

    run_async(scenario())


def test_native_kelly_current_tightening_applies_without_new_close_and_cannot_step_up(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "kelly-current") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            states = recovery_cases._calculation_baselines(f)
            first = await open_position(f)
            await recovery_cases._close_at(f, serial=2, bid="103")
            f.r.inputs.bids = ((Decimal(99), Decimal(100)),)
            f.r.inputs.asks = ((Decimal(101), Decimal(100)),)
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            second = order(f.r.settings.profiles[0], serial=3)
            await execute_financial_order(f, second)
            await recovery_cases._close_at(f, serial=4, bid="103")
            outcomes = _calculated_outcomes(
                f,
                {first.dispatch_key: Decimal(90), second.dispatch_key: Decimal(90)},
                {
                    first.dispatch_key: (Decimal("0.000112"), Decimal(1)),
                    second.dispatch_key: (Decimal("0.000112"), Decimal(1)),
                },
            )
            assert len(outcomes) == 2
            assert all(row.r_net > 0 for row in outcomes)
            terms = replace(kelly_terms(make_limits(), make_method()), n_min=2)
            states = recovery_cases._calculation_observe(
                f, states, RiskPolicy(), outcomes=outcomes, kelly_terms=terms
            )
            assert all(state.kelly[0].state.trades == 2 for state in states)
            tightened = replace(terms, max_fraction=Decimal("0.001"))
            states = recovery_cases._calculation_observe(
                f, states, RiskPolicy(), outcomes=outcomes, kelly_terms=tightened
            )
            assert all(state.kelly[0].state.cap == Decimal("0.001") for state in states)
            await recovery_cases._next_day(f, terms.step_up_period_s * 1_000_000_000)
            repeated = recovery_cases._calculation_observe(
                f, states, RiskPolicy(), outcomes=outcomes, kelly_terms=terms
            )
            for before, after in zip(states, repeated, strict=True):
                assert after.kelly == before.kelly
                assert after.outcomes_seen == before.outcomes_seen
                assert after.consecutive_losses == before.consecutive_losses

    run_async(scenario())
