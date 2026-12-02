"""Genuine clock/provider and financial fixtures for flat virtual genesis.

This shared helper intentionally does not import the Linux-only admin account
factory or production market wiring. Explicit config DTOs below are controlled
constructor scenarios; only the native wiring tests prove loader association.
"""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Any

from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.test_memory_store import _case
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.risk.memory_store import MemoryRiskRepository
from trader.risk.virtual_account import VirtualAccount, VirtualGenesisCommitted
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger, empty_ledger
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    VirtualSeedOrigin,
    VirtualStaticPosition,
)

MS = 1_000_000
SECOND = 1_000_000_000
# The genuine financial fixture evaluates at NOW_UTC_NS. Real twenty-ms
# measurement then leaves genesis just under one second old, never future-dated.
UTC = NOW_UTC_NS - SECOND


class GenesisClock(ManualClock):
    """Actual fixed scalar clock; callbacks expose the real publication races."""

    def __init__(self) -> None:
        super().__init__(UTC, start_monotonic_ns=SECOND)
        self.trace: list[str] = []
        self.forbid = False
        self.callback: Callable[[], None] | None = None

    def _read(self, name: str) -> None:
        assert not self.forbid, "historical observation must not collect a new clock"
        self.trace.append(name)
        callback, self.callback = self.callback, None
        if callback is not None:
            callback()

    def monotonic_ns(self) -> int:
        """Read monotonic time and expose one real callback boundary."""
        self._read("M")
        return super().monotonic_ns()

    def now_utc_ns(self) -> int:
        """Read UTC independently; no simultaneity is asserted."""
        self._read("U")
        return super().now_utc_ns()

    def now_utc(self) -> datetime:
        """Genesis uses explicit integer UTC, never convenience datetime."""
        raise AssertionError("unexpected datetime clock read")


def run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    """Run an actual native coroutine; the parent owns functional execution."""
    return asyncio.run(coroutine)


def config(
    *,
    book: RiskBook = RiskBook.PAPER,
    capital: Decimal = Decimal(10_000),
    static: tuple[VirtualStaticPosition, ...] = (),
) -> VirtualAccountConfig:
    """Explicit scenario configuration, not an authenticated native loader."""
    return VirtualAccountConfig(
        book=book,
        starting_equity_usd=capital,
        origin=VirtualSeedOrigin(
            key="paper.starting_equity_usd",
            version=0,
            source="REGISTRY_DEFAULT",
            row_timestamp_utc_ns=None,
            actor_kind=None,
        ),
        static_positions=static,
    )


@dataclass
class GenesisWorld:
    """One actual native bundle/repository/provider and its pending owner."""

    clock: GenesisClock
    http: ScriptedTransport
    bundle: BinanceClockBundle
    config: VirtualAccountConfig
    other: FamilyCase | None

    @property
    def repo(self) -> MemoryRiskRepository:
        """The same financial repository owned by the fixed clock bundle."""
        return self.bundle.repository

    @property
    def owner(self) -> VirtualAccount:
        """The actual fixed account owner; no owner is donated by a test."""
        result = self.repo.virtual_account(self.config.book)
        assert result is not None
        return result

    def measure(self) -> None:
        """Install a real sample through HTTP parsing and actual owner CAS."""
        run(self.bundle.service.refresh_once())
        assert self.repo.clock_source().capture().snapshot.samples

    def initialize(self) -> VirtualGenesisCommitted:
        """Create the actual one-root genesis after a genuine measurement."""
        self.measure()
        result = self.owner.initialize()
        assert isinstance(result, VirtualGenesisCommitted)
        assert result.duplicate is False
        return result

    def projection(self) -> tuple[object, ...]:
        """Observe all financial maps and configured books, never fake a Root."""
        root = self.repo._capture_root()
        return (
            root.head,
            tuple((book, self.repo.read(book)) for book in root.books),
            tuple(root.receipts.items()),
            tuple(root.contexts.items()),
            root.records,
        )


def pending_world(
    *, other_book: bool = False, static: tuple[VirtualStaticPosition, ...] = ()
) -> GenesisWorld:
    """Build one real pending repository with an optional genuine sibling book."""
    clock = GenesisClock()
    http = ScriptedTransport(clock, uplink_ns=10 * MS, downlink_ns=10 * MS)
    http.respond_time()
    settings = BinanceReadSettings(
        futures_origin="https://genesis.example.invalid",
        clock_policy=ClockOffsetPolicy(sample_count=3),
        sync_clock_on_connect=False,
    )
    chosen = config(static=static)
    other = _case() if other_book else None
    if other is not None:
        other = (
            other[0].model_copy(update={"book": RiskBook.SIMULATION}),
            other[1].model_copy(update={"book": RiskBook.SIMULATION}),
            other[2],
            other[3].model_copy(update={"book": RiskBook.SIMULATION}),
            other[4],
            replace(other[5], reservation_id="genesis-other-book"),
        )
    ledgers: tuple[ReservationLedger, ...] = (empty_ledger(chosen.book),)
    if other is not None:
        ledgers += (empty_ledger(other[0].book),)
    bundle = BinanceClockBundle(
        settings=settings,
        transport=http,
        clock=clock,
        budgets=default_budgets(settings, clock),
        states=() if other is None else (other[3],),
        ledgers=ledgers,
        pending_virtual=(chosen,),
    )
    return GenesisWorld(clock, http, bundle, chosen, other)


def attach_market(world: GenesisWorld) -> Any:
    """Bind real native producers to THIS pending bundle, never a donor source.

    No hub is started and no positive completion is donated. Tests invoke the
    actual Store invalidation terminal to produce a genuine competing Root.
    """
    from tests.unit.marketdata.hubkit import (  # noqa: PLC0415 - optional genuine graph
        ORIGINS,
        FixedJitter,
        LoggingTransport,
        RecordingSink,
        VirtualWaiter,
    )
    from tests.unit.marketdata.support import make_policy, make_settings  # noqa: PLC0415
    from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: PLC0415
    from trader.adapters.binance.stream_names import BinanceStreamCatalog  # noqa: PLC0415
    from trader.admin.ctl.market_source import build_binance_market_source  # noqa: PLC0415
    from trader.marketdata.session import HubConfig, HubParts, MarketHub  # noqa: PLC0415

    source = build_binance_market_source(world.bundle)
    parts = HubParts(
        transport=LoggingTransport(world.clock, []),
        catalog=BinanceStreamCatalog(),
        decoder=BinanceStreamDecoder(),
        rest=world.bundle.metered_rest,
        clock_service=world.bundle.service,
        clock=world.clock,
        waiter=VirtualWaiter(world.clock),
        jitter=FixedJitter(1.0),
        rate_sink=RecordingSink(),
        candles=None,
        source_writer=source.writer,
    )
    hub = MarketHub(
        parts, HubConfig(settings=make_settings(), policy=make_policy(), origins=ORIGINS)
    )
    source.bind(hub)
    return hub
