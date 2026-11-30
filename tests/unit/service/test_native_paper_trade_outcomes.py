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
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_default_paper_full_path as full
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.risk.memory_store import bound_decision_context
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialUnavailableError,
    _completed_trade_outcomes,
    _economic_known,
)
from trader.sys.service.paper_recovery import NativePaperRecoveryHeldError
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_book import RiskScope, equity_for_sizing
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.risk_state import StateStatus
from trader_domain.risk_stats import RATIO_QUANTUM
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.marketdata.events import EventSubscription
    from trader.store.repos.paper import _NativeFlatHistory
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.risk_inputs import TradeOutcome
    from trader_domain.risk_state import RiskState


crossing_peer = market_peer.crossing_peer
__all__ = ["crossing_peer"]


def _next_intent(original: TradeIntent, service: NativePaperService, leg: int) -> TradeIntent:
    assert service.runtime is not None
    document = plain_object(original)
    document["created_utc_ns"] = service.runtime._clock.now_utc_ns()
    document["leg"] = leg
    return TradeIntent.model_validate_json(canonical_bytes(document), strict=True)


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
        if ready:
            return history
        execution = service._execution
        assert execution is not None
        if execution._last_error is not None:
            raise execution._last_error
        remaining = deadline_ns - runtime._clock.monotonic_ns()
        assert remaining > 0, "actual native fill/close exceeded its original functional deadline"
        async with asyncio.timeout(remaining / 1_000_000_000):
            await subscription.get()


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
    base = equity_for_sizing(
        original.inputs, RiskScope.of_venue(outcome.key.venue), original.policy.book_terms.restore()
    )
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
    share = planned / Fraction(base)
    assert share <= Fraction(outcome.risk_fraction) < share + Fraction(RATIO_QUANTUM)
    assert outcome.quantity == completed.peak_quantity
    assert outcome.strategy_version_id == original.intent.strategy_version_id


async def _restart_performance(
    initial: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    exchange: actor_cases._DeclaredNativeExchange,
    expected: tuple[object, ...],
    outcomes: tuple[TradeOutcome, ...],
    original: TradeIntent,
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
                    actual = await _observe_outcome(service, _next_intent(original, service, 3))
                    assert actual == outcomes
                    after = runtime.require_started_repository().read(RiskBook.PAPER)
                    assert after is not None
                    assert _performance(after.states) == expected
    finally:
        await asyncio.to_thread(reopened.close)


def test_actual_protective_close_updates_performance_once_across_state_full_and_restart(  # noqa: PLR0915 -- Keep original native resources, first deadlines and same-file restart in one causal lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: market_peer._CrossingPeer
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

                            intent = _actual_new_intent(execution, risk_fraction="0.0003")
                            deadline = (
                                rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                            )
                            report = await owner.submit_paper(intent, deadline_ns=deadline)
                            assert report.code is None
                            key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                            record = execution._records.order(key)
                            assert record is not None
                            held = execution._intake.latest(intent)
                            assert held is not None
                            assert held.answer is not None
                            approval = held.answer.approval
                            assert approval is not None
                            assert approval.entry_price is not None
                            subscription = execution._hub.subscribe_events(
                                (MarketEventKind.TOP, MarketEventKind.MARK),
                                (intent.symbol,),
                                1,
                                FeedPolicy.CONFLATE_BY_KEY,
                            )
                            try:
                                fill_deadline = (
                                    rig.clock.monotonic_ns()
                                    + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                                )
                                crossing_peer.arm(approval.entry_price, approval.price_tick)
                                opened = await _wait_cut(
                                    service, subscription, deadline_ns=fill_deadline, closed=False
                                )
                                assert opened.financial is not None
                                assert opened.financial.completed_roundtrips == ()
                                # Let the actual receiver finish the protection operation
                                # before asking the external peer to cross its stop.
                                await execution._financial.quiesce_economic()
                                assert crossing_peer.crossed is not None
                                crossing_peer.original = crossing_peer.crossed
                                crossing_peer.crossed = None
                                close_deadline = (
                                    rig.clock.monotonic_ns()
                                    + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                                )
                                crossing_peer.arm(approval.stop.trigger_price, approval.price_tick)
                                close_mark.append(
                                    approval.stop.trigger_price - 2 * approval.price_tick
                                )
                                closed = await _wait_cut(
                                    service, subscription, deadline_ns=close_deadline, closed=True
                                )
                                assert closed.financial is not None
                                assert len(closed.financial.completed_roundtrips or ()) == 1
                                await execution._financial.quiesce_economic()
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
                            finally:
                                subscription.close()
                await _restart_performance(
                    initial, monkeypatch, exchange, expected, outcomes, intent
                )

    run_async(scenario())
