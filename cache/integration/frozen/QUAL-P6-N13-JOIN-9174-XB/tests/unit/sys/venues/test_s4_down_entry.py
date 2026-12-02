"""A missing private stream must hold entry while protection still runs."""

import asyncio
from dataclasses import replace

import pytest

from tests.unit.sys.venues.mv21_support import VENUES, bounded_run, make_world
from trader.recon.recovery import SafeBoxState, SafeBoxStatus, StartState
from trader.sys.venues.start import VenueStart
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


@pytest.mark.parametrize("book", [RiskBook.LIVE, RiskBook.PAPER, RiskBook.SIMULATION])
def test_s4_down_holds_entries_but_preserves_protection_on_every_venue(book: RiskBook) -> None:
    """Contract-level scripted stream; no live venue or production readiness claim."""
    world = make_world(book=book)
    world.streams[VenueId.BINANCE].up = False
    registry = world.registry()
    start = VenueStart(registry, world.ports())

    async def scenario() -> None:
        try:
            report = await bounded_run(start)
            assert report is not None
            assert report.streams[VenueId.BINANCE] is False
            assert report.states[(book, VenueId.BINANCE)] is StartState.DEGRADED
            assert all(world.ledgers[venue].protected() for venue in VENUES)
            assert start.entry_refusal(book, VenueId.BINANCE) is RiskCode.RECONCILIATION_PENDING
            for venue in VENUES:
                if venue is not VenueId.BINANCE:
                    assert start.entry_refusal(book, venue) is None
        finally:
            await start.close()

    try:
        asyncio.run(scenario())
    finally:
        registry.close()


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_safebox_down_does_not_hold_an_independent_keyless_book(book: RiskBook) -> None:
    """A keyless lane can recover even while the private keyed stream is down."""
    world = make_world(book=book)
    world.streams[VenueId.BINANCE].up = False
    registry = world.registry()
    ports = replace(
        world.ports(box=SafeBoxStatus(SafeBoxState.HALT)),
        keyed_books=frozenset({RiskBook.LIVE}),
    )
    start = VenueStart(registry, ports)

    async def scenario() -> None:
        try:
            report = await bounded_run(start)
            assert report is not None
            assert report.streams[VenueId.BINANCE] is False
            assert all(world.ledgers[venue].protected() for venue in VENUES)
            assert start.entry_refusal(book, VenueId.BINANCE) is None
        finally:
            await start.close()

    try:
        asyncio.run(scenario())
    finally:
        registry.close()
