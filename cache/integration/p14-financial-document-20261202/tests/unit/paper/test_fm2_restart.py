"""FM2 queue fills and their original audit survive a real repository close/reopen."""

import asyncio
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import DEADLINE, Intents, Rig, order, rig
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.venue import PaperVenue
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.paper_ports import (
    PaperEngineRecord,
    PaperSaved,
    decode_state,
    decode_transition,
    encode_state,
    encode_transition,
)
from trader_domain.paper_queue import QueuePolicy, QueueProfile
from trader_domain.venue_core import CoreTrade
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile


def _configure(r: Rig, profile: QueueProfile) -> VenueProfile:
    """Select v2 before GENESIS; the v1 fixture and its shared source stay unchanged."""
    assert r.repo.latest(r.settings.scope) is None
    original = r.settings.profiles[0]
    assert original.quantity_step == Decimal("0.001")
    configured = VenueProfile.model_validate(
        {
            **dict(original),
            "maker_queue": QueuePolicy(profile, Decimal(1), Decimal("0.001")),
        },
        strict=True,
    )
    r.settings = PaperSettings.model_validate(
        {
            **dict(r.settings),
            "profiles": (configured,),
            "fill_model_version": 2,
            "impact_bps": Decimal(0),
            "queue_factor": Decimal(1),
        },
        strict=True,
    )
    r.inputs.p = configured
    r.inputs.bids = ((Decimal(99), Decimal(1)),)
    r.venue = PaperVenue(r.settings, r.market, r.wire, r.repo, Intents(), r.waiter)
    return configured


def _latest(r: Rig) -> PaperSaved:
    saved = r.repo.latest(r.settings.scope)
    assert saved is not None
    return saved


def _assert_base_partial(saved: PaperSaved) -> PaperEngineRecord:
    engine = saved.transition.state.engines[0]
    assert saved.transition.state.fill_model_version == 2
    assert engine.profile.maker_queue == QueuePolicy("BASE", Decimal(1), Decimal("0.001"))
    assert engine.quantity == Decimal("0.5")
    assert engine.entry_price == 99
    assert engine.orders[0].status is OrderStatus.PARTIALLY_FILLED
    assert engine.orders[0].executed_quantity == Decimal("0.5")
    assert len(engine.fills) == len(engine.fill_audits) == 1
    fill = engine.fills[0]
    assert (fill.quantity, fill.price, fill.maker, fill.model_version) == (
        Decimal("0.5"),
        Decimal(99),
        True,
        2,
    )
    # Half a unit at 99, charged the fixture's 0.0002 maker fee.
    assert fill.commission == Decimal("0.0099")
    assert engine.wallet == Decimal("99999.9901")
    assert engine.collateral == Decimal("9999.9901")
    queue = engine.maker_queues[0].state
    assert queue.remaining_quantity == Decimal("0.5")
    assert queue.ahead_quantity == 0
    assert queue.trade_sequence == engine.trade_sequence == 1
    audit = engine.fill_audits[0]
    assert audit.source_event_ref == "public:BTCUSDT:agg:1"
    assert audit.profile == "BASE"
    assert audit.reason == "QUEUE_FILL"
    assert (audit.ahead_before, audit.ahead_after) == (Decimal(1), Decimal(0))
    assert audit.quantity == Decimal("0.5")
    assert audit.trade_sequence == 1
    return engine


def test_base_partial_queue_fill_reopens_and_exact_replay_does_not_fill_twice(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "fm2-base") as r:
            profile = _configure(r, "BASE")
            request = order(profile, price="99")
            response = await r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            assert response.outcome.data_trustworthy
            assert response.snapshot is not None
            assert response.snapshot.executed_quantity == 0
            r.inputs.publish()
            await r.venue.refresh()
            queued = _latest(r).transition.state.engines[0]
            assert len(queued.maker_queues) == 1
            assert queued.maker_queues[0].state.ahead_quantity == 1

            first_print = CoreTrade(
                sequence=1,
                event_utc_ns=r.clock.now_utc_ns(),
                price=Decimal(99),
                quantity=Decimal("1.5"),
                aggressor=Side.SELL,
                source_event_ref="public:BTCUSDT:agg:1",
            )
            partial = await r.venue.observe_trade(profile.key, first_print)
            assert _latest(r) == partial
            engine = _assert_base_partial(partial)

            restarted = r.restart()
            reopened = _latest(r)
            assert reopened == partial
            assert reopened.transition.state.engines[0] == engine

            # A new quote touches the limit but supplies no aggressor print.
            r.inputs.bids = ((Decimal(98), Decimal(1)),)
            r.inputs.asks = ((Decimal(99), Decimal(1)),)
            r.inputs.publish(new_book=True)
            touched = await restarted.refresh()
            assert touched.transition.state.engines[0].quantity == Decimal("0.5")
            assert len(touched.transition.state.engines[0].fills) == 1

            before_duplicate = _latest(r)
            await restarted.observe_trade(profile.key, first_print)
            assert _latest(r) == before_duplicate

            second_print = CoreTrade(
                sequence=2,
                event_utc_ns=r.clock.now_utc_ns(),
                price=Decimal(99),
                quantity=Decimal("0.5"),
                aggressor=Side.SELL,
                source_event_ref="public:BTCUSDT:agg:2",
            )
            completed = await restarted.observe_trade(profile.key, second_print)
            final = completed.transition.state.engines[0]
            assert final.quantity == 1
            assert final.orders[0].status is OrderStatus.FILLED
            assert final.orders[0].executed_quantity == 1
            assert final.maker_queues == ()
            assert len(final.fills) == len(final.fill_audits) == 2
            assert final.wallet == Decimal("99999.9802")
            assert final.collateral == Decimal("9999.9802")
            assert final.fill_audits[1].source_event_ref == "public:BTCUSDT:agg:2"
            assert final.trade_sequence == 2
            r.restart()
            assert _latest(r) == completed

    asyncio.run(scenario())


def test_stress_at_price_print_does_not_fill_but_trade_through_survives_reopen(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "fm2-stress") as r:
            profile = _configure(r, "STRESS")
            request = order(profile, price="99")
            response = await r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            assert response.outcome.data_trustworthy
            r.inputs.publish()
            await r.venue.refresh()
            at_price = await r.venue.observe_trade(
                profile.key,
                CoreTrade(
                    sequence=1,
                    event_utc_ns=r.clock.now_utc_ns(),
                    price=Decimal(99),
                    quantity=Decimal("1.5"),
                    aggressor=Side.SELL,
                    source_event_ref="public:BTCUSDT:stress:1",
                ),
            )
            engine = at_price.transition.state.engines[0]
            assert engine.quantity == 0
            assert engine.fills == ()
            assert engine.fill_audits == ()
            assert engine.wallet == 100000
            assert engine.maker_queues[0].state.ahead_quantity == 0
            assert engine.maker_queues[0].state.remaining_quantity == 1
            restarted = r.restart()
            assert _latest(r) == at_price

            through = await restarted.observe_trade(
                profile.key,
                CoreTrade(
                    sequence=2,
                    event_utc_ns=r.clock.now_utc_ns(),
                    price=Decimal("98.99"),
                    quantity=Decimal("0.001"),
                    aggressor=Side.SELL,
                    source_event_ref="public:BTCUSDT:stress:2",
                ),
            )
            final = through.transition.state.engines[0]
            # Rule A fills the resting order at its limit after a print strictly through it.
            assert final.quantity == 1
            assert final.orders[0].status is OrderStatus.FILLED
            assert final.maker_queues == ()
            assert len(final.fills) == len(final.fill_audits) == 1
            assert final.fills[0].price == 99
            assert final.fills[0].commission == Decimal("0.0198")
            assert final.wallet == Decimal("99999.9802")
            assert final.fill_audits[0].profile == "STRESS"
            assert final.fill_audits[0].reason == "TRADE_THROUGH"
            assert final.fill_audits[0].source_event_ref == "public:BTCUSDT:stress:2"
            r.restart()
            assert _latest(r) == through

    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["LEGACY", "BASE"])
def test_absent_matched_mark_preserves_native_old_state_and_transition_bytes(
    tmp_path: Path,
    mode: Literal["LEGACY", "BASE"],
) -> None:
    async def scenario() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            with rig(tmp_path / ("mark-compat-" + mode)) as r:
                p = _configure(r, "BASE") if mode == "BASE" else r.settings.profiles[0]
                request = order(p)
                deadline = r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                await r.venue.submit_order(
                    DispatchToken(request.dispatch_key), request, deadline_ns=deadline
                )
                r.inputs.publish()
                await r.venue.refresh()
                await r.venue.funding(
                    p.key, "compat:original-funding", Decimal("0.001"), utc_ns=r.clock.now_utc_ns()
                )
                before = _latest(r)
                engine = before.transition.state.engines[0]
                assert len(engine.fills) == 1
                assert len(engine.income) == 1
                # Old v1/T2 has no mark-only T0/T1 provenance key, in either
                # the global fill/income list or the order's nested fill list.
                state_bytes = encode_state(before.transition.state)
                transition_bytes = encode_transition(before.transition)
                assert b'"mark_state"' not in state_bytes
                assert b'"mark_state"' not in transition_bytes
                assert encode_state(decode_state(state_bytes)) == state_bytes
                assert encode_transition(decode_transition(transition_bytes)) == transition_bytes
                r.restart()
                assert _latest(r) == before

    asyncio.run(scenario())
