"""Builders of the SI6 guard tests: a GuardRuntime fed only through sbox's own reads and frames."""

from dataclasses import dataclass, field
from decimal import Decimal

from tests.safebox import guard_support as gs
from tests.safebox.guard.fakes import (
    FakeVenue,
    binance_extra_frames,
    mark_frame,
    okx_extra_frames,
)
from trader_safebox.consent.permissions import PermissionBook, classify
from trader_safebox.guard.accounting import TIER_BASIS
from trader_safebox.guard.canary import CanaryBook
from trader_safebox.guard.facts import FactsPublisher, Published
from trader_safebox.guard.latches import LatchMachine
from trader_safebox.guard.leverage import LeverageBook
from trader_safebox.guard.market import MarketBook
from trader_safebox.guard.money import Side
from trader_safebox.guard.rules import GuardRequest
from trader_safebox.guard.staleness import CorrectedClock
from trader_safebox.guard.view import (
    GuardRuntime,
    Switches,
    SymbolMeta,
    VenueRuntime,
    parse_equity,
    parse_leverage,
    parse_positions,
)
from trader_safebox.wire import Family, GateEnvelope, MarginMode, Venue

NOW_NS = gs.NOW_NS
NOW_MS = gs.NOW_MS
SYMBOL = gs.SYMBOL
SECOND = 1_000_000_000
D = Decimal


@dataclass
class TestClock:
    __test__ = False
    now_ns: int = NOW_NS

    def corrected(self) -> CorrectedClock:
        return CorrectedClock(local_ns=self.now_ns, exchange_ns=self.now_ns)

    def advance(self, seconds: float) -> None:
        self.now_ns += int(seconds * SECOND)


@dataclass
class Rig:
    runtime: GuardRuntime
    clock: TestClock
    fakes: dict[Venue, FakeVenue]
    publisher: FactsPublisher
    published: list[Published] = field(default_factory=list)

    def feed_marks(self, mark: str = "100", rate: str = "0.0001") -> None:
        event = self.clock.now_ns // 1_000_000 - 100
        for venue in self.fakes:
            frames = [mark_frame(venue, SYMBOL, mark, event, rate)]
            if venue is Venue.BINANCE:
                frames += binance_extra_frames(SYMBOL, mark, event)
            if venue is Venue.OKX:
                frames += okx_extra_frames(SYMBOL, mark, event, rate)
            for frame in frames:
                self.runtime.market.feed(venue, frame, self.clock.now_ns)

    def read_all(self) -> None:
        """Every venue's own reads from its fake (equity, positions, leverage)."""
        for venue, fake in self.fakes.items():
            item = self.runtime.venues[venue]
            now = self.clock.now_ns
            item.equity_read(parse_equity(venue, fake.equity_body()), now)
            item.positions_read(parse_positions(venue, fake.positions_body()), now)
            item.protect_read(dict(item.stops), now)
            for symbol, (value, mode) in parse_leverage(venue, fake.leverage_body()).items():
                self.runtime.leverage.read(venue, symbol, value, now)
                if mode is not None:
                    item.margin_modes[symbol] = mode
            if venue is Venue.KRAKEN:
                # 6.D from sbox's own Kraken reads and its own balances feed, never core's data.
                item.kraken_balances(fake.balances_frame())
                item.kraken_instruments_read(fake.instruments_body())
                item.kraken_fx_read(fake.tickers_body(), now)
                item.kraken_log_read(fake.account_log_body())
                item.kraken_fee_read(fake.executions_body())
                item.kraken_pnl_read(fake.pnl_body())

    def publish(self) -> Published:
        published = self.publisher.publish(self.clock.now_ns)
        self.published.append(published)
        return published

    def envelope(self, *, stop: str = "99", leverage: int = 10, **kw: object) -> GateEnvelope:
        published = self.published[-1] if self.published else self.publish()
        base = gs.envelope(stop=stop, leverage=leverage, **kw)  # type: ignore[arg-type]
        from dataclasses import replace  # noqa: PLC0415 - local to the builder

        return replace(
            base,
            guard_facts_sha256=published.sha256,
            facts_seq=published.facts.facts_seq,
            mark_event_ms=self.clock.now_ns // 1_000_000 - 100,
        )


def rig(
    *venues: Venue,
    live: bool = True,
    leverage: int = 10,
    balance: str = "200",
    unrestored: bool = False,
) -> Rig:
    found = venues or (Venue.BINANCE,)
    clock = TestClock()
    market = MarketBook({v: frozenset({SYMBOL}) for v in found})
    permissions = PermissionBook.boot(dict.fromkeys(found, True), clock.now_ns - 10 * SECOND)
    fakes = {v: FakeVenue(venue=v, balance=D(balance)) for v in found}
    for venue, fake in fakes.items():
        fake.leverage[SYMBOL] = leverage
        fake.pnl[SYMBOL] = "USD"  # sbox's KR-W5 already set USD (KR-W5 tests start without)
        status, body = fake.permission()
        read = classify(
            venue,
            status,
            body,
            key_fingerprint_sha256="a" * 64 if venue is Venue.BINANCE else None,
        )
        assert read.fingerprint is not None
        # This healthy component rig starts with an explicitly approved synthetic identity.
        permissions.baseline(venue, read.fingerprint)
        permissions.observe(venue, read, clock.now_ns - SECOND)
    items = {}
    for venue in found:
        # A clean start is restored from the ledger; an unclean one waits for two full reads.
        item = VenueRuntime(venue=venue, unrestored=unrestored)
        # This fixture's genesis is a new empty bot ledger, rather than missing history.
        item.realized_day_net_usd = D(0)
        item.meta[SYMBOL] = SymbolMeta(
            family=Family.CRYPTO_PERPETUAL,
            coin="BTC",
            instrument=gs.instrument(table=gs.tiers(basis=TIER_BASIS[venue])),
        )
        item.margin_modes[SYMBOL] = MarginMode.ISOLATED
        items[venue] = item
    runtime = GuardRuntime(
        venues=items,
        market=market,
        leverage=LeverageBook(),
        permissions=permissions,
        canary=CanaryBook(),
        ceilings=gs.ceilings(),
        steps=gs.steps_at(found),
        latches=LatchMachine.clear(tuple(Venue)),
        clock=clock.corrected,
        switches=Switches(live_on=live),
    )
    runtime.authorities[gs.AUTH] = gs.authority()
    publisher = FactsPublisher(runtime)
    publisher.attach()
    built = Rig(runtime=runtime, clock=clock, fakes=fakes, publisher=publisher)
    built.feed_marks()
    if not unrestored:
        built.read_all()
    return built


def entry(price: str = "100", size: str = "0.5", side: Side = Side.LONG) -> GuardRequest:
    return gs.entry(price=price, size=size, side=side)
