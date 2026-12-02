"""Public synthetic inputs, actual PaperRepository/WriterThread; no risk-root issuer."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path

from tests.unit.domain.market_support import make_record
from tests.unit.sim import NOW
from tests.unit.sim import profile as sim_profile
from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.settings import PaperCapital, PaperSettings
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.wire import Fault, PaperWire
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ClockOffsetEstimator, ManualClock, OffsetSample
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.market_models import BookTop, DataSource, MarkPriceTick, SymbolSnapshot
from trader_domain.market_quality import DataState, GlobalVerdict, RestRttWindow, SymbolVerdict
from trader_domain.order_book import BookState, BookView
from trader_domain.paper_ports import PaperContractPrint, PaperIntentContext
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.venue_models import (
    OrderRequest,
    RespType,
    StpMode,
    VenueCapabilities,
    VenueScope,
)
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey

D = Decimal
DEADLINE = 10**15


def profile() -> VenueProfile:
    base = sim_profile()
    scope = VenueScope(
        book=RiskBook.PAPER, venue_id=base.capabilities.scope.venue_id, segment=base.key.segment
    )
    caps = VenueCapabilities.model_validate(
        {**base.capabilities.model_dump(mode="python"), "scope": scope}, strict=True
    )
    return VenueProfile.model_validate(
        {
            **base.model_dump(mode="python"),
            "key": base.key,
            "capabilities": caps,
            "profile_id": "E15-PUBLIC-SYNTHETIC-V1",
        },
        strict=True,
    )


def order(
    p: VenueProfile,
    *,
    serial: int = 1,
    quantity: str = "1",
    price: str | None = None,
    reduce_only: bool = False,
    side: Side = Side.BUY,
) -> OrderRequest:
    key = DispatchKey("ti_" + "0" * 25 + str(serial), DispatchPurpose.PRIMARY, 0, 0)

    return OrderRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=key,
        envelope=None,
        client_id=client_id(key, ClientIdRole.ENT, BookLetter.PAPER, p.key.segment, 0),
        side=side,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        order_type=OrderKind.MARKET if price is None else OrderKind.LIMIT,
        quantity=D(quantity),
        price=None if price is None else D(price),
        tif=None if price is None else TimeInForce.GTC,
        good_till_date_ms=None,
        reduce_only=reduce_only,
    )


class Inputs:
    """Explicit native test publications; not a market/risk source authority."""

    def __init__(self, p: VenueProfile, clock: ManualClock) -> None:
        self.p, self.clock = p, clock
        self.record = make_record(symbol=p.key.symbol)
        self.book_id = 1
        self.mark = D(100)
        self.asks = ((D(101), D(1)),)
        self.bids: tuple[tuple[Decimal, Decimal], ...] = ((D(99), D(100)),)
        self.received = clock.monotonic_ns()
        self.native_ms = clock.now_utc_ns() // 1_000_000
        self.state = DataState.FRESH

    def symbol(self, symbol: str) -> SymbolSnapshot | None:
        if symbol != self.p.key.symbol:
            return None
        return SymbolSnapshot(
            record=self.record,
            top=BookTop(
                symbol=symbol,
                bid=self.bids[0][0],
                bid_qty=self.bids[0][1],
                ask=self.asks[0][0],
                ask_qty=self.asks[0][1],
                update_id=self.book_id,
                event_ms=self.native_ms,
                tx_ms=self.native_ms,
                source=DataSource.STREAM,
            ),
            top_received_mono_ns=self.received,
            mark=MarkPriceTick(
                symbol=symbol,
                mark=self.mark,
                index=self.mark,
                next_funding_ms=0,
                event_ms=self.native_ms,
                source=DataSource.STREAM,
            ),
            mark_received_mono_ns=self.received,
            book_state=BookState.SYNCED,
            book_last_update_id=self.book_id,
        )

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        return (self.p.key.symbol,) if family is None or family is self.p.family else ()

    def book(self, symbol: str, levels: int | None) -> BookView | None:
        del levels
        if symbol != self.p.key.symbol:
            return None
        return BookView(
            symbol,
            self.book_id,
            self.book_id,
            BookState.SYNCED,
            self.bids,
            self.asks,
            None,
            None,
            None,
            None,
            complete_bid=True,
            complete_ask=True,
        )

    def verdict(self, symbol: str) -> SymbolVerdict:
        return SymbolVerdict(
            symbol=symbol,
            family=self.p.family,
            session_group=self.record.session_group,
            state=self.state,
            own_state=self.state,
            excluded=False,
            provisional=False,
            inputs=(),
            reasons=(),
            gate_open=True,
            ntc_codes=(),
            as_of_mono_ns=self.received,
            book_judged=True,
        )

    def global_verdict(self) -> GlobalVerdict:
        raise AssertionError("this narrow consumer never manufactures or reads a global verdict")

    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        return (
            None
            if key != self.p.key
            else PaperContractPrint(
                key=key, price=D(100), event_ms=self.native_ms, received_mono_ns=self.received
            )
        )

    def publish(self, *, new_book: bool = False) -> None:
        if new_book:
            self.book_id += 1
        self.received = self.clock.monotonic_ns()
        self.native_ms = self.clock.now_utc_ns() // 1_000_000


class Intents:
    def context(self, key: DispatchKey) -> PaperIntentContext:
        return PaperIntentContext(
            dispatch_key=key,
            origin="MANUAL",
            limit_set_hash=None,
            verdict_id=None,
            reservation_id=None,
            strategy_version_id=None,
            decision_id=None,
        )


class Faults:
    def __init__(self, values: tuple[Fault, ...]) -> None:
        self.values = values

    def choose(self, *, seed: int, counter: int, rate: Decimal) -> Fault:
        del seed, rate
        return self.values[counter] if counter < len(self.values) else "NONE"


class Waiter:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock

    async def wait_until(self, deadline_mono_ns: int) -> None:
        self.clock.advance_ns(max(0, deadline_mono_ns - self.clock.monotonic_ns()))


@dataclass
class Rig:
    owner: WriterThread
    repo: PaperRepository
    venue: PaperVenue
    clock: ManualClock
    inputs: Inputs
    settings: PaperSettings
    market: PaperMarket
    wire: PaperWire
    waiter: Waiter

    def restart(self) -> PaperVenue:
        self.owner.close()
        self.owner = WriterThread(self.owner.settings, self.clock)
        self.repo = PaperRepository(self.owner)
        self.venue = PaperVenue(
            self.settings, self.market, self.wire, self.repo, Intents(), self.waiter
        )
        return self.venue


@contextmanager
def rig(
    directory: Path,
    *,
    faults: tuple[Fault, ...] = (),
    collateral: str = "10000",
    rtt_ms: float = 20.0,
) -> Iterator[Rig]:
    directory.mkdir(exist_ok=True)
    clock = ManualClock(NOW)
    p = profile()
    inputs = Inputs(p, clock)
    # Native deterministic estimator, explicitly recorded zero-offset probe.
    exchange = ClockOffsetEstimator(clock)
    exchange.record(OffsetSample(0, 0, 0, NOW, clock.monotonic_ns(), NOW // 1_000_000))
    market = PaperMarket(inputs, clock, exchange, inputs)
    samples = RestRttWindow()
    # The measured REST round trip; 0 is the D-37 parity configuration (latency 0).
    assert samples.add("fapi", clock.monotonic_ns(), rtt_ms)
    wire = PaperWire(samples, Faults(faults))
    waiter = Waiter(clock)
    settings = PaperSettings(
        scope=p.capabilities.scope,
        profiles=(p,),
        capital=(
            PaperCapital(
                key=p.key, wallet=D(100000), isolated_collateral=D(collateral), leverage=10
            ),
        ),
        dual_side_position=False,
        multi_assets_margin=False,
        latency_source="MEASURED_REST_RTT",
        rest_host="fapi",
        rtt_max_age_ns=10**12,
        market_max_age_ns=10**12,
        impact_bps=D(0),
        queue_factor=D(1),
        fault_rate=D("0.002"),
        seed=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
    )
    owner = WriterThread(paper_database_settings(directory, busy_timeout_ms=500), clock)
    repo = PaperRepository(owner)
    value = Rig(
        owner,
        repo,
        PaperVenue(settings, market, wire, repo, Intents(), waiter),
        clock,
        inputs,
        settings,
        market,
        wire,
        waiter,
    )
    try:
        yield value
    finally:
        value.owner.close()
