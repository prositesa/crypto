"""Public SIM book/print ports; native virtual DATA grants no Risk or LIVE authority."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.sim import NOW, frame, order, profile, simulation
from tests.unit.sim.test_venue_core_fm2 import fm2_profile, trade
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import OrderStatus, TimeInForce
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from trader.adapters.sim.exchange import SimCall
    from trader_domain.venue_core import CoreSnapshot
    from trader_domain.venue_profile import VenueProfile

WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def _bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def _exchange(p: VenueProfile) -> SimExchange:
    return SimExchange(
        SimSettings(
            scope=p.capabilities.scope,
            profiles=(p,),
            capital=(
                SimCapital(
                    key=p.key,
                    wallet=Decimal(100000),
                    isolated_collateral=Decimal(10000),
                    leverage=10,
                ),
            ),
            dual_side_position=False,
            multi_assets_margin=False,
            closed_client_id_reusable=False,
        ),
        ManualClock(NOW),
        FaultScript(()),
    )


def _deadline(exchange: SimExchange) -> int:
    return exchange.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _state(
    exchange: SimExchange, p: VenueProfile
) -> tuple[int, int, CoreSnapshot, tuple[SimCall, ...]]:
    return (
        exchange.clock.now_utc_ns(),
        exchange.clock.monotonic_ns(),
        exchange.cores[p.key].export_state(),
        tuple(exchange.log),
    )


def test_public_print_retains_original_book_sequence_availability_fees_and_fill_audit() -> None:
    async def scenario() -> None:
        p = fm2_profile()
        exchange = _exchange(p)
        exchange.observe(p.key, frame(bids=(("99", "3"),)), book_sequence=500)
        request = order(p, quantity="2", price="99", tif=TimeInForce.GTX)
        deadline_ns = _deadline(exchange)
        accepted = await exchange.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=deadline_ns
        )
        assert accepted.snapshot is not None
        assert accepted.snapshot.executed_quantity == 0
        available_ns = NOW + NS_PER_MS
        exchange.observe_trade(p.key, trade(7), available_ns=available_ns)
        result = await exchange.order_by_client_id(
            p.key, request.client_id, deadline_ns=deadline_ns
        )
        assert result.snapshot is not None
        assert result.snapshot.status is OrderStatus.PARTIALLY_FILLED
        assert result.snapshot.executed_quantity == 1
        fills = await exchange.fills_since(p.key, 0, until_ms=None, deadline_ns=deadline_ns)
        assert fills.snapshot is not None
        (fill,) = fills.snapshot
        assert fill.quantity == 1
        assert fill.price == 99
        assert fill.commission == Decimal("0.0198")
        assert fill.client_id == request.client_id
        state = exchange.cores[p.key].export_state()
        assert state.wallet == Decimal("99999.9802")
        assert state.quantity == 1
        assert state.book_sequence == 500
        assert state.trade_sequence == 7
        assert state.fills[0].model_version == 2
        (audit,) = state.fill_audits
        assert audit.book_sequence == 500
        assert audit.trade_sequence == 7
        assert audit.source_event_ref == "original:7"
        assert audit.utc_ns == available_ns
        assert exchange.clock.now_utc_ns() == available_ns
        assert exchange.clock.monotonic_ns() == NS_PER_MS

    asyncio.run(_bounded(scenario()))


@pytest.mark.parametrize(
    ("refused", "message"),
    [
        ("missing_book", "requires its original book sequence"),
        ("duplicate_book", "book sequence did not advance"),
        ("stale_book", "book sequence did not advance"),
        ("duplicate_frame", "frame sequence must advance"),
        ("bad_lot", "native quantity step"),
    ],
)
def test_refused_public_book_cannot_advance_pending_ioc_clock_or_money(
    refused: str, message: str
) -> None:
    async def scenario() -> None:
        # Latency is explicit subject DATA; the order is due before the refused input.
        p = fm2_profile(latency_ns=100)
        exchange = _exchange(p)
        exchange.observe(p.key, frame(), book_sequence=500)
        request = order(p, price="101", tif=TimeInForce.IOC)
        deadline_ns = _deadline(exchange)
        accepted = await exchange.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=deadline_ns
        )
        assert accepted.snapshot is not None
        assert accepted.snapshot.executed_quantity == 0
        before = _state(exchange, p)
        at = NOW + 200
        supplied = frame(
            sequence=1 if refused == "duplicate_frame" else 2,
            now=at,
            bids=(("99", "0.0005" if refused == "bad_lot" else "100"),),
            asks=(("105", "100"),),
        )
        sequence = {"missing_book": None, "duplicate_book": 500, "stale_book": 499}.get(
            refused, 501
        )
        with pytest.raises(ValueError, match=message):
            exchange.observe(p.key, supplied, book_sequence=sequence)
        assert _state(exchange, p) == before
        exchange.observe(
            p.key, frame(sequence=2, now=at, asks=(("105", "100"),)), book_sequence=501
        )
        result = await exchange.order_by_client_id(
            p.key, request.client_id, deadline_ns=deadline_ns
        )
        assert result.snapshot is not None
        assert result.snapshot.status is OrderStatus.FILLED
        assert result.snapshot.executed_quantity == 1
        state = exchange.cores[p.key].export_state()
        (fill,) = state.fills
        assert fill.utc_ns == NOW + 100
        assert fill.price == 101  # The original book at readiness, before the later 105 ask.
        assert state.wallet == Decimal("99999.9495")
        assert state.book_sequence == 501
        assert exchange.clock.now_utc_ns() == at

    asyncio.run(_bounded(scenario()))


@pytest.mark.parametrize("refused", ["duplicate_print", "availability_before_event"])
def test_refused_public_print_cannot_fill_pending_ioc_or_advance_cash_and_time(
    refused: str,
) -> None:
    async def scenario() -> None:
        p = fm2_profile(latency_ns=100)
        exchange = _exchange(p)
        exchange.observe(p.key, frame(), book_sequence=500)
        exchange.observe_trade(p.key, trade(72), available_ns=NOW)
        request = order(p, price="101", tif=TimeInForce.IOC)
        deadline_ns = _deadline(exchange)
        accepted = await exchange.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=deadline_ns
        )
        assert accepted.snapshot is not None
        assert accepted.snapshot.executed_quantity == 0
        before = _state(exchange, p)
        event = trade(
            72 if refused == "duplicate_print" else 73,
            event_utc_ns=NOW + (200 if refused == "duplicate_print" else 201),
        )
        message = (
            "trade sequence did not advance" if refused == "duplicate_print" else "availability"
        )
        with pytest.raises(ValueError, match=message):
            exchange.observe_trade(p.key, event, available_ns=NOW + 200)
        assert _state(exchange, p) == before
        exchange.observe_trade(p.key, trade(73, event_utc_ns=NOW + 200), available_ns=NOW + 200)
        result = await exchange.order_by_client_id(
            p.key, request.client_id, deadline_ns=deadline_ns
        )
        assert result.snapshot is not None
        assert result.snapshot.executed_quantity == 1
        state = exchange.cores[p.key].export_state()
        assert state.wallet == Decimal("99999.9495")
        assert state.fills[0].utc_ns == NOW + 100
        assert state.trade_sequence == 73
        assert exchange.clock.now_utc_ns() == NOW + 200

    asyncio.run(_bounded(scenario()))


def test_legacy_observation_default_retains_original_pending_fill_and_no_fm2_facts() -> None:
    async def scenario() -> None:
        exchange, p = simulation(supplied_profile=profile(latency_ns=100))
        request = order(p, price="101", tif=TimeInForce.IOC)
        deadline_ns = _deadline(exchange)
        accepted = await exchange.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=deadline_ns
        )
        assert accepted.snapshot is not None
        assert accepted.snapshot.executed_quantity == 0
        exchange.observe(p.key, frame(sequence=2, now=NOW + 200, asks=(("105", "100"),)))
        result = await exchange.order_by_client_id(
            p.key, request.client_id, deadline_ns=deadline_ns
        )
        assert result.snapshot is not None
        assert result.snapshot.executed_quantity == 1
        state = exchange.cores[p.key].export_state()
        assert state.wallet == Decimal("99999.9495")
        assert state.fills[0].utc_ns == NOW + 100
        assert state.fills[0].model_version == 1
        assert state.book_sequence is None
        assert state.trade_sequence is None
        assert state.fill_audits == ()

    asyncio.run(_bounded(scenario()))
