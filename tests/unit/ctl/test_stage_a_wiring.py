"""Native Stage A acquisition on the real clock, HTTP parsers and owned producers.

Synthetic HTTP replies cross the existing transport seam. No test donates a
CoinSeries, BarClock, mapping, account observation or owned market frame.
Reservation coverage means a real committed reservation, not held positions.
"""

import asyncio
import json
import subprocess
import sys
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from types import FunctionType, MappingProxyType
from typing import TYPE_CHECKING, Any

import pytest

import trader.admin.ctl.market_source as market_native
import trader.marketdata.candle_store as candle_native
from tests.contract.stream.fakes import FakeStreamTransport
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_paper_guard_wiring import _on_return
from tests.unit.marketdata.candlekit import make_history_settings
from tests.unit.marketdata.hubkit import ORIGINS, FixedJitter, RecordingSink
from tests.unit.marketdata.support import make_policy, make_settings
from tests.unit.risk.family_support import family_case, family_spec
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.test_memory_store import _case, _unit
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl import virtual_account as native
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.admin.ctl.market_source import BinanceMarketSource, build_binance_market_source
from trader.marketdata.candle_store import CandleStore
from trader.marketdata.history import SeriesState
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk import paper_config as custody
from trader.risk.inputs import NativeStageA, NativeStageAUnavailable
from trader.risk.market_source import OwnedMarketController, _market_blocked
from trader.risk.memory_store import Committed
from trader.risk.paper_config import PaperConfigurationOwner
from trader_domain.candles import HistoryFrame, HistoryTier, Timeframe, plan_history
from trader_domain.clock import NS_PER_MS, OffsetBracketObservation, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.guard_wire import GuardFacts
from trader_domain.market_source import (
    MarketSeriesSource,
    MarketSourcePublishStatus,
    _series_with_contract_price,
    _SourceFamily,
)
from trader_domain.paper_config import PaperConfigCloseReason
from trader_domain.risk_evaluate import derive_inputs, evaluate
from trader_domain.risk_inputs import SeriesCompleteness
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_stats import VolQuality, clusters
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator
    from types import CodeType

    from trader.marketdata.history import HistoryReport
    from trader_domain.risk_inputs import AccountState, FeeRates
    from trader_domain.risk_limits import RiskMethod

D = Decimal
USD = ContractVenue.USD_M
BTC = InstrumentKey(USD, "BTCUSDT")
ETH = InstrumentKey(USD, "ETHUSDT")
COIN_BTC = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
RELEASE = "a" * 64


@dataclass
class _NativeHttp:
    """Script the wire only; all local time comes from the original SystemClock."""

    clock: SystemClock
    requests: list[HttpRequest] = field(default_factory=list)
    closed: bool = False
    short_history: bool = False
    coin_m: bool = False
    listing_changed: bool = False
    mark_price: str = "100"

    async def send(self, request: HttpRequest, _deadlines: Deadlines) -> HttpResponse:
        assert not any(name.lower() == "x-mbx-apikey" for name, _ in request.headers)
        self.requests.append(request)
        if request.path == "/fapi/v1/time":
            return response({"serverTime": self.clock.now_utc_ns() // NS_PER_MS})
        if request.path in {"/fapi/v1/exchangeInfo", "/dapi/v1/exchangeInfo"}:
            inverse = request.path.startswith("/dapi/")
            label = "dapi" if inverse else "fapi"
            document = json.loads(raw_body(f"exchange_info_{label}.json"))
            wanted = {COIN_BTC.symbol} if inverse else {BTC.symbol, ETH.symbol}
            document["symbols"] = [item for item in document["symbols"] if item["symbol"] in wanted]
            assert len(document["symbols"]) == len(wanted)
            if self.listing_changed and not inverse:
                next(item for item in document["symbols"] if item["symbol"] == BTC.symbol)[
                    "status"
                ] = "PENDING_TRADING"
            return response(document)
        if request.path in {"/fapi/v1/premiumIndex", "/dapi/v1/premiumIndex"}:
            now_ms = self.clock.now_utc_ns() // NS_PER_MS
            prices = (
                ((COIN_BTC.symbol, "100"),)
                if request.path.startswith("/dapi/")
                else ((BTC.symbol, self.mark_price), (ETH.symbol, "50"))
            )
            return response(
                [
                    {
                        "symbol": symbol,
                        "markPrice": price,
                        "indexPrice": price,
                        "estimatedSettlePrice": price,
                        "lastFundingRate": "0.0001",
                        "interestRate": "0.0001",
                        "nextFundingTime": now_ms + 28_800_000,
                        "time": now_ms,
                    }
                    for symbol, price in prices
                ]
            )
        assert request.path in {"/fapi/v1/klines", "/dapi/v1/klines"}
        query = query_of(request)
        timeframe = Timeframe(query["interval"])
        step = timeframe.milliseconds
        end = int(query["endTime"])
        last = (end + 1) // step * step - step
        now_ms = self.clock.now_utc_ns() // NS_PER_MS
        newest = now_ms // step * step - step
        count = 25 if self.short_history else 400 if timeframe is Timeframe.D1 else 2160
        oldest = newest - (count - 1) * step
        first = max(oldest, last - (int(query["limit"]) - 1) * step)
        price = D(50 if query["symbol"] == ETH.symbol else 100)
        rows = []
        for opened in range(first, last + step, step):
            sequence = opened // step
            close = price + D((0, 1, -1, 2)[sequence % 4]) / D(100)
            opening = price + D((0, 1, -1, 2)[(sequence - 1) % 4]) / D(100)
            rows.append(
                [
                    opened,
                    str(opening),
                    str(max(opening, close) + D(".01")),
                    str(min(opening, close) - D(".01")),
                    str(close),
                    "1",
                    opened + step - 1,
                    str(price),
                    2,
                    "0.5",
                    str(price / D(2)),
                    "0",
                ]
            )
        return response(rows)

    async def aclose(self) -> None:
        self.closed = True


@dataclass
class _World:
    runtime: native.VirtualAccountRuntime
    http: _NativeHttp
    streams: FakeStreamTransport
    source: BinanceMarketSource
    hub: MarketHub

    @property
    def repository(self) -> Any:
        return self.runtime.clock_bundle.repository

    def intent(
        self,
        symbol: str = BTC.symbol,
        *,
        venue: ContractVenue = USD,
        reference: str | None = None,
    ) -> TradeIntent:
        original = _case()[0]
        return TradeIntent.model_validate(
            {
                **original.model_dump(mode="json"),
                "symbol": symbol,
                "venue": venue.value,
                "reference_symbol": reference or symbol,
                "created_utc_ns": self.runtime.clock_bundle._clock.now_utc_ns(),
            }
        )


def _history_failure_context(bundle: Any) -> dict[str, Any]:
    """Observe original local state only after a history preparation refusal."""
    return {
        "market_diagnostics_after_failure": bundle.market.diagnostics(),
        "clock_estimate_after_failure": bundle.service.estimate(),
        "pool_snapshots_after_failure": tuple(
            (host, pool.snapshot()) for host, pool in bundle._budgets.items()
        ),
    }


def _configuration_failure_context(error: custody.PaperConfigurationUnavailable) -> object:
    """Read only the exact native _prepare bracket already retained by its traceback."""
    trace = error.__traceback__
    while trace is not None:
        frame = trace.tb_frame
        if (
            frame.f_globals.get("__name__") == custody.__name__
            and frame.f_code.co_name == "_prepare"
        ):
            observed = frame.f_locals.get("observed")
            if type(observed) is OffsetBracketObservation:
                return {
                    "selected_sample_index_at_failure": observed.selected_sample_index,
                    "selection_stable_at_failure": observed.selection_stable,
                    "state_reasons_stable_at_failure": observed.state_reasons_stable,
                    "before_estimate_at_failure": observed.before.estimate,
                    "after_estimate_at_failure": observed.after.estimate,
                }
        trace = trace.tb_next
    return "native _prepare bracket not retained in this original traceback"


def _fresh_history_plan(tier: HistoryTier, bundle: Any, clock: SystemClock) -> Any:
    estimate = bundle.service.estimate()
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    observed = clock.read_bracket()
    fresh_now_ms = (observed.host_utc_ns + estimate.offset_ns) // NS_PER_MS
    fresh_uncertainty_ms = -(-estimate.uncertainty_ns // NS_PER_MS)
    return plan_history((tier,), fresh_now_ms, uncertainty_ms=fresh_uncertainty_ms)


@contextmanager
def _original_history_raises() -> (
    "Iterator[list[tuple[str, int, tuple[str, ...], tuple[int, int] | None]]]"
):
    """Retain native ValueError DATA and the last later branch in that exact code."""
    filenames = (
        CandleStore.add_history.__code__.co_filename,
        BinanceMarketSource._source_complete.__code__.co_filename,
    )
    rows: list[tuple[str, int, tuple[str, ...], tuple[int, int] | None]] = []
    local_events: dict[CodeType, int] = {}
    last_branch: dict[CodeType, tuple[int, int]] = {}
    monitor = sys.monitoring
    emit = print
    represent = repr
    output_failure = suppress(BaseException)
    branch_names = ("BRANCH_LEFT", "BRANCH_RIGHT")
    branch_left: object = getattr(monitor.events, branch_names[0])
    branch_right: object = getattr(monitor.events, branch_names[1])
    integer = int
    assert type(branch_left) is integer
    assert type(branch_right) is integer
    branches = branch_left | branch_right
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    monitor.use_tool_id(tool, "original-candle-history-raises")
    events = monitor.get_events(tool)

    def branched(code: "CodeType", offset: int, destination: int) -> None:
        if code in local_events:
            last_branch[code] = (offset, destination)

    def raised(code: "CodeType", offset: int, error: BaseException) -> None:
        if (
            len(rows) < 32
            and code.co_filename in filenames
            and type(error) is ValueError
            and all(type(value) is str for value in error.args)
        ):
            rows.append((code.co_qualname, offset, error.args, last_branch.pop(code, None)))
            if code not in local_events and len(local_events) < 8:
                local_events[code] = monitor.get_local_events(tool, code)
                monitor.set_local_events(tool, code, local_events[code] | branches)

    previous: list[tuple[int, Callable[..., object] | None]] = []
    try:
        for event, callback in (
            (monitor.events.RAISE, raised),
            (branch_left, branched),
            (branch_right, branched),
        ):
            previous.append((event, monitor.register_callback(tool, event, callback)))
        monitor.set_events(tool, events | monitor.events.RAISE)
        yield rows
    finally:
        monitor.set_events(tool, events)
        for code, original in local_events.items():
            monitor.set_local_events(tool, code, original)
            assert monitor.get_local_events(tool, code) == original
        for event, saved_callback in previous:
            monitor.register_callback(tool, event, saved_callback)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before
        with output_failure:
            emit("CANDLE_HISTORY_RAISE_ROWS", represent(rows))


async def _observed_original_history(
    work: "Awaitable[HistoryReport]",
) -> "tuple[HistoryReport, tuple[tuple[str, int, tuple[str, ...], tuple[int, int] | None], ...]]":
    """Await the same original history coroutine once inside the detached DATA observer."""
    with _original_history_raises() as rows:
        report = await work
    return report, tuple(rows)


def _world(*, history: bool = True, short_history: bool = False, coin_m: bool = False) -> _World:
    clock = SystemClock()
    http = _NativeHttp(clock, short_history=short_history, coin_m=coin_m)
    try:
        runtime = asyncio.run(
            native.build_virtual_account_runtime(
                bootstrap=valid_bootstrap(),
                rows=(),
                transport=http,
                clock=clock,
                budgets=default_budgets(
                    BinanceReadSettings(futures_origin="https://stage-a.example.invalid"), clock
                ),
                book=RiskBook.PAPER,
            )
        )
    except custody.PaperConfigurationUnavailable as error:
        error.add_note(repr(_configuration_failure_context(error)))
        raise
    bundle = runtime.clock_bundle
    source = build_binance_market_source(bundle)
    streams = FakeStreamTransport(clock)
    hub = MarketHub(
        HubParts(
            transport=streams,
            catalog=BinanceStreamCatalog(),
            decoder=BinanceStreamDecoder(),
            rest=bundle.metered_rest,
            clock_service=bundle.service,
            source_writer=source.writer,
            clock=clock,
            waiter=AsyncioWaiter(clock),
            jitter=FixedJitter(),
            rate_sink=RecordingSink(),
        ),
        HubConfig(
            settings=make_settings(),
            policy=make_policy(),
            origins=ORIGINS,
            history=make_history_settings(min_days=90) if history else None,
        ),
    )
    source.bind(hub)

    async def load() -> None:
        assert await hub._universe.read_once(USD)
        assert await hub._fallback.poll_once(USD)
        if coin_m:
            assert await hub._universe.read_once(ContractVenue.COIN_M)
            assert await hub._fallback.poll_once(ContractVenue.COIN_M)
        if history:
            assert hub._candle_store is not None
            assert hub._candle_keeper is not None
            estimate = bundle.service.estimate()
            assert estimate.offset_ns is not None
            assert estimate.uncertainty_ns is not None
            observed = clock.read_bracket()
            now_ms = (observed.host_utc_ns + estimate.offset_ns) // NS_PER_MS
            uncertainty_ms = -(-estimate.uncertainty_ns // NS_PER_MS)
            symbols = (BTC.symbol, ETH.symbol, *((COIN_BTC.symbol,) if coin_m else ()))
            watched = hub.watch(symbols)
            assert watched.added == symbols
            assert hub._candle_store.tracked == tuple(sorted(symbols))
            tier = HistoryTier(
                "native Stage A test",
                symbols,
                (HistoryFrame(Timeframe.H1, 5), HistoryFrame(Timeframe.D1)),
            )
            plan = plan_history((tier,), now_ms, uncertainty_ms=uncertainty_ms)
            venues = dict.fromkeys(symbols, USD)
            if coin_m:
                venues[COIN_BTC.symbol] = ContractVenue.COIN_M

            for _ in range(2):
                report, history_raises = await _observed_original_history(
                    hub._candle_keeper._bootstrap.run(plan, venues)
                )
                assert report.complete, (report, _history_failure_context(bundle), history_raises)
                assert report.pages_fetched > 0
                assert report.bars_rejected == report.beyond_end == 0
                refreshed = _fresh_history_plan(tier, bundle, clock)
                if refreshed.pages[0].end_ms == plan.pages[0].end_ms:
                    break
                plan = refreshed
            else:
                raise AssertionError("native history did not settle at a bar boundary")

    asyncio.run(load())
    assert not hub.running
    assert hub.live_tasks == 0
    assert streams.connect_attempts == 0
    assert not http.closed
    return _World(runtime, http, streams, source, hub)


def test_native_stage_a_uses_same_bundle_originals_and_fresh_coverage_observation() -> None:
    world = _world()
    repository = world.repository
    before = repository._capture_root()
    native_rows = before.market.observations.series
    assert native_rows[BTC, Timeframe.H1].original_observed_mono_ns is not None
    readings = []

    def observe(_frame: Any, reading: Any) -> None:
        readings.append(reading)

    with _on_return(SystemClock.read_bracket, observe):
        sample = world.source.collect_stage_a(world.intent())
    assert isinstance(sample, NativeStageA)
    assert repository._capture_root() is before
    assert tuple(item.key for item in sample.series) == (BTC,)
    assert tuple(item.key for item in sample.decision_bars) == (BTC,)
    assert sample.instrument_references == ((BTC, BTC),)
    assert tuple(item.key for item in sample.mappings) == (BTC,)
    assert sample.timeframe is Timeframe.H1
    assert sample.now_utc_ns // NS_PER_MS == sample.bar_clock.exchange_now_ms
    assert len(readings) == 3
    # The first bracket compiles chronology. The second follows the actual
    # coverage observation and supplies the clock consumed by the statistics.
    initial = readings[1]
    projected = before.clock.snapshot.project_bracket(
        host_utc_ns=initial.host_utc_ns,
        monotonic_before_ns=initial.monotonic_before_ns,
        monotonic_after_ns=initial.monotonic_after_ns,
    )
    selected = projected.selected_sample_index
    assert selected is not None
    uncertainty = projected.after.estimate.uncertainty_ns
    assert uncertainty is not None
    offset = before.clock.snapshot.samples[selected].offset_ns
    assert sample.now_utc_ns == initial.host_utc_ns + offset
    assert sample.bar_clock.uncertainty_ms == -(-uncertainty // NS_PER_MS)
    original = sample.series[0]
    assert original.bars_1h == native_rows[BTC, Timeframe.H1].closed
    assert original.bars_1d == native_rows[BTC, Timeframe.D1].closed
    completeness = original.completeness_1h
    assert completeness is not None
    assert completeness.complete
    _assert_original_candle_time(world, sample, native_rows[BTC, Timeframe.H1])
    assert len(original.bars_1h) == 2160
    assert len(original.bars_1d) == 400
    assert sample.derived == derive_inputs(
        sample.series,
        decision_bars={row.key: row.bars for row in sample.decision_bars},
        timeframe=sample.timeframe,
        clock=sample.bar_clock,
        method=sample.method,
    )
    derived = sample.derived.instrument(BTC)
    assert derived is not None
    assert derived.volatility.quality is VolQuality.OK
    assert derived.atr.quality is VolQuality.OK
    configuration = world.runtime.configuration
    assert configuration is not None
    activation = configuration.capture().activation
    assert activation is not None
    assert sample.method == activation.payload.risk_selection.method
    assert world.streams.sessions == []
    assert {request.path for request in world.http.requests} == {
        "/fapi/v1/time",
        "/fapi/v1/exchangeInfo",
        "/fapi/v1/premiumIndex",
        "/fapi/v1/klines",
    }


@pytest.mark.parametrize("failure", ["clock", "config", "source", "unknown"])
def test_native_stage_a_refuses_actual_unavailable_governing_sources(failure: str) -> None:
    world = _world()
    intent = world.intent()
    if failure == "clock":
        world.repository.clock_source().invalidate()
    elif failure == "config":
        assert world.runtime.configuration is not None
        world.runtime.configuration.close(PaperConfigCloseReason.SOURCE_CHANGED)
    elif failure == "source":
        world.hub.set_candle_source(None)
    else:
        intent = world.intent("UNKNOWNUSDT")
    root = world.repository._capture_root()
    with pytest.raises(NativeStageAUnavailable):
        world.source.collect_stage_a(intent)
    assert world.repository._capture_root() is root
    assert world.streams.connect_attempts == 0


@pytest.mark.parametrize("short", [False, True], ids=("absent", "insufficient"))
def test_native_stage_a_cannot_fill_absent_or_short_original_history(short: bool) -> None:
    world = _world(history=short, short_history=short)
    before = world.repository._capture_root()
    with pytest.raises(NativeStageAUnavailable):
        world.source.collect_stage_a(world.intent())
    assert world.repository._capture_root() is before


@pytest.mark.parametrize("race", ["clock", "market", "config", "financial"])
def test_native_stage_a_rejects_real_publication_after_derivation(race: str) -> None:
    world = _world()
    winners = []

    def publish(_frame: Any, _returned: Any) -> None:
        if race == "clock":
            world.repository.clock_source().invalidate()
        elif race == "market":
            world.hub.set_candle_source(None)
        elif race == "config":
            assert world.runtime.configuration is not None
            world.runtime.configuration.close(PaperConfigCloseReason.SOURCE_CHANGED)
        else:
            prior._publish_actual_reducing_audit(world.repository)
        winners.append(world.repository._capture_root())

    with _on_return(derive_inputs, publish), pytest.raises(NativeStageAUnavailable):
        world.source.collect_stage_a(world.intent())
    assert len(winners) == 1
    assert world.repository._capture_root() is winners[0]


def _assert_only_restamped(later: "AccountState | None", account: "AccountState") -> None:
    """Follows D3 (R11-C3): a later read is restamped; everything else is unchanged."""
    assert later is not None
    assert later.as_of_utc_ns >= account.as_of_utc_ns
    assert later.model_copy(update={"as_of_utc_ns": account.as_of_utc_ns}) == account


def test_native_stage_a_collects_candidate_and_genuine_retained_reservation_keys() -> None:
    world = _world()
    repository = world.repository
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    guard_owner = world.runtime.guard
    assert guard_owner is not None
    # Follows D3 (R11-C3): the current root's guard facts are read before the account.
    facts, origin = guard_owner.snapshot()
    assert origin.book is RiskBook.PAPER
    account = world.runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    assert account.positions == ()
    assert account.working_entries == ()
    # Rebuild only the known synthetic evaluation fixture at this real genesis
    # epoch; no native market/clock observation is restamped or donated.
    configuration = world.runtime.configuration
    assert configuration is not None
    activation = configuration.capture().activation
    assert activation is not None
    guard_activation = guard_owner.capture().activation
    assert guard_activation is not None
    assert guard_activation.payload.origin.book is RiskBook.PAPER
    guard_payload = guard_activation.payload
    original_t = activation.final_time.activation_utc_ns
    now = -(-max(account.as_of_utc_ns, original_t, facts.as_of_ns) // NS_PER_MS) * NS_PER_MS
    case = retimed_entry_case(_case(), now_utc_ns=now)
    state = next(item for item in snapshot.states if item.scope == case[3].scope)
    fees: list[FeeRates] = []
    for original in case[1].fees:
        selected = configuration.fee_rates(original.key)
        assert selected is not None
        assert selected.as_of_utc_ns == original_t
        fees.append(selected)
    risk_selected = configuration.risk_selection()
    assert risk_selected is not None
    # Retain these explicit synthetic derived economics only after proving the
    # actual selected registry method and configured limits equal their inputs.
    assert risk_selected.method == case[5].method
    assert risk_selected.method.ewma_lambda.hex() == case[5].method.ewma_lambda.hex()
    assert risk_selected.configured_limits == case[2]
    controls = risk_selected.controls
    assert case[5].gate_policy is not None
    policy = replace(
        case[5],
        book_terms=replace(case[5].book_terms, max_account_age_ns=controls.account_max_age_ns),
        intent_ttl_ns=controls.intent_ttl_ns,
        verdict_max_age_ns=controls.execution_verdict_max_age_ns,
        max_guard_age_ns=controls.facts_max_age_ns,
        authority_margin_ns=controls.authority_margin_ns,
        fence_margin=controls.fence_margin,
        funding_intervals=risk_selected.method.funding_intervals,
        ceiling=guard_payload.profile.ceilings,
        guard=facts,
        guard_origin=origin,
        paper_fee_selection=activation.payload.selection,
        paper_fee_effective_at_utc_ns=original_t,
        gate_policy=replace(
            case[5].gate_policy,
            fee_max_age_ns=None,
            instrument_max_age_ns=controls.instrument_max_age_ns,
            depth_snapshot_max_age_ns=controls.depth_snapshot_max_age_ns,
        ),
    )
    bound = (
        case[0],
        case[1].model_copy(update={"accounts": (account,), "fees": tuple(fees)}),
        risk_selected.configured_limits,
        state,
        case[4],
        policy,
    )
    committed = repository.commit(_unit(repository, bound))
    assert isinstance(committed, Committed)
    assert not committed.duplicate
    sample = world.source.collect_stage_a(world.intent(ETH.symbol))
    assert {item.key for item in sample.series} == {BTC, ETH}
    assert {item.key for item in sample.decision_bars} == {BTC, ETH}
    assert set(sample.instrument_references) == {(BTC, BTC), (ETH, ETH)}
    retained = repository.read(RiskBook.PAPER)
    assert retained is not None
    assert retained.ledger.items
    _assert_only_restamped(world.runtime.account.account(RiskBook.PAPER, VenueId.BINANCE), account)


def test_native_nonreference_instrument_keeps_own_decision_bars_and_one_coin_series() -> None:
    world = _world(coin_m=True)
    sample = world.source.collect_stage_a(
        world.intent(COIN_BTC.symbol, venue=COIN_BTC.segment, reference=BTC.symbol)
    )
    assert tuple(item.key for item in sample.series) == (BTC,)
    assert {item.key for item in sample.decision_bars} == {BTC, COIN_BTC}
    assert sample.instrument_references == ((COIN_BTC, BTC),)
    assert tuple(item.key for item in sample.mappings) == (COIN_BTC,)
    assert sample.mappings[0].reference_symbol == BTC.symbol
    assert sample.derived.cvar_model.scenarios.coins == ("BTC",)
    actual, reference = sample.derived.instrument(COIN_BTC), sample.derived.instrument(BTC)
    assert actual is not None
    assert reference is not None
    assert actual.volatility == reference.volatility
    assert actual.atr.quality is VolQuality.OK
    assert sample.derived == derive_inputs(
        sample.series,
        decision_bars={row.key: row.bars for row in sample.decision_bars},
        timeframe=sample.timeframe,
        clock=sample.bar_clock,
        method=sample.method,
        instrument_references=dict(sample.instrument_references),
    )


def test_existing_native_listing_closure_blocks_collection_until_actual_composite_repair() -> None:
    world = _world()
    before = world.repository._capture_root()
    world.http.listing_changed = True

    async def change() -> None:
        listing = await world.runtime.clock_bundle.metered_rest.fetch_listing(USD)
        # The actual low-level producer is negative-only. It cannot repair the
        # full native listing association without the real refresher composite.
        world.hub._store.set_listing(listing)

    asyncio.run(change())
    closed = world.repository._capture_root()
    assert closed is not before
    assert closed.market.observations.listings[USD] is before.market.observations.listings[USD]
    with pytest.raises(NativeStageAUnavailable, match="listing source is closed"):
        world.source.collect_stage_a(world.intent())
    assert world.repository._capture_root() is closed
    world.http.listing_changed = False
    assert asyncio.run(world.hub._universe.read_once(USD))
    repaired = world.repository._capture_root()
    assert repaired is not closed
    sample = world.source.collect_stage_a(world.intent())
    assert tuple(row.key for row in sample.series) == (BTC,)
    assert world.repository._capture_root() is repaired


def test_world_replans_history_when_initial_plan_is_stale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_plan = plan_history
    calls: list[int] = []

    def stale_initial_plan(
        tiers: tuple[HistoryTier, ...], now_ms: int, *, uncertainty_ms: int = 0
    ) -> Any:
        calls.append(now_ms)
        age_ms = 7_200_000 if len(calls) == 1 else 0
        return original_plan(tiers, now_ms - age_ms, uncertainty_ms=uncertainty_ms)

    monkeypatch.setattr("tests.unit.ctl.test_stage_a_wiring.plan_history", stale_initial_plan)
    world = _world()
    assert len(calls) >= 2
    sample = world.source.collect_stage_a(world.intent())
    store = world.hub._candle_store
    assert store is not None
    coverage = store.coverage(BTC.symbol, Timeframe.H1)
    assert coverage is not None
    assert coverage.last_open_ms == sample.bar_clock.last_closed(Timeframe.H1)


def test_actual_stale_handler_completion_retains_native_series_but_blocks_collection() -> None:
    world = _world()
    original = world.hub._owned_kline_handler
    assert original is not None
    original_root = world.repository._capture_root()
    injected: list[str] = []

    def publish(frame: Any, _closed: Any) -> None:
        if (
            not injected
            and frame.f_locals["family"] is _SourceFamily.CANDLE_BINDING
            and frame.f_locals["key"] == ("HANDLER",)
        ):
            injected.append("native source binding")
            # An unrelated actual publication makes the in-progress handler
            # completion stale. The original abort retains its HANDLER fence.
            world.hub.set_candle_source(world.hub.candles)

    with _on_return(OwnedMarketController._close, publish):
        world.hub.set_kline_handler(original)
    assert injected == ["native source binding"]
    frame = world.source.reader.capture()
    assert frame is not None
    assert frame.series_source is MarketSeriesSource.NATIVE
    before = world.repository._capture_root()
    assert before.market.observations.series is original_root.market.observations.series
    assert _market_blocked(before.market, _SourceFamily.CANDLE_BINDING, ("HANDLER",))
    assert not _market_blocked(before.market, _SourceFamily.CANDLE_BINDING, ("SOURCE",))
    assert all(
        not _market_blocked(before.market, _SourceFamily.SERIES, (key.symbol, timeframe.value))
        for key, timeframe in before.market.observations.series
    )
    with pytest.raises(NativeStageAUnavailable, match="native candle series is closed"):
        world.source.collect_stage_a(world.intent())
    assert world.repository._capture_root() is before


@pytest.mark.parametrize("scope", ["instance", "class"])
@pytest.mark.parametrize("reader", ["_series", "venue_of", "coverage", "series_facts", "closed"])
def test_native_stage_a_refuses_changed_original_readers_before_any_donor_call(
    scope: str,
    reader: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    before = world.repository._capture_root()
    called = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(reader)
        raise AssertionError("a replaced reader must never supply native authority")

    owner = world.source if reader == "_series" else world.hub._candle_store
    kind = BinanceMarketSource if reader == "_series" else CandleStore
    assert owner is not None
    monkeypatch.setattr(owner if scope == "instance" else kind, reader, donor)
    with pytest.raises(NativeStageAUnavailable):
        world.source.collect_stage_a(world.intent())
    assert called == []
    assert world.repository._capture_root() is before


def _context(sample: NativeStageA) -> DecisionContextV2:
    case = family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))
    inputs = case[1].model_copy(
        update={"now_utc_ns": sample.now_utc_ns, "coin_mappings": sample.mappings}
    )
    terms = replace(
        case[5].book_terms,
        stress_moves=sample.derived.stress_moves,
        clusters=clusters(sample.derived.cvar_model.matrix, threshold=sample.method.cluster_rho),
    )
    policy = replace(case[5], method=sample.method, book_terms=terms)
    values = (case[0], inputs, case[2], case[3], sample.derived, policy)
    answer = evaluate(*values)
    assert policy.guard is None or type(policy.guard) is GuardFacts
    return DecisionContextV2.capture(
        *values,
        original_ceiling=policy.ceiling,
        original_guard=policy.guard,
        expected_answer=answer,
        release_sha256=RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=sample.now_utc_ns,
    )


def test_native_stage_a_retains_originals_for_anchored_historical_context_without_reads() -> None:
    world = _world()
    sample = world.source.collect_stage_a(world.intent())
    context = _context(sample)
    record = context.cited_record().to_json().encode("ascii")
    before = world.repository._capture_root()
    requests = tuple(world.http.requests)
    with prior._no_new_loader_or_clock_reads():
        captured = sample.capture_context(
            context.to_bytes(),
            expected_context_hash=context.context_hash,
            expected_release_sha256=RELEASE,
            expected_record_bytes=record,
        )
    assert captured.series == sample.series
    assert captured.decision_bars == sample.decision_bars
    assert captured.bar_clock == sample.bar_clock
    assert world.repository._capture_root() is before
    assert tuple(world.http.requests) == requests
    with pytest.raises(ValueError, match="external context reference"):
        sample.capture_context(
            context.to_bytes(),
            expected_context_hash="b" * 64,
            expected_release_sha256=RELEASE,
            expected_record_bytes=record,
        )


def _original_configured_risk_read_body() -> FunctionType:
    """Observe the original public body, excluding its shared owner wrapper code."""
    held = PaperConfigurationOwner.risk_selection
    assert isinstance(held, FunctionType)
    closure = dict(zip(held.__code__.co_freevars, held.__closure__ or (), strict=True))
    original = closure["method"].cell_contents
    assert isinstance(original, FunctionType)
    assert original.__name__ == "risk_selection"
    return original


def _actual_configured_methods(
    world: _World,
) -> "tuple[PaperConfigurationOwner, RiskMethod, RiskMethod]":
    owner = world.runtime.configuration
    assert owner is not None
    binding = owner._binding
    assert binding is not None
    virtual = world.repository._capture_root().books[RiskBook.PAPER].virtual
    assert virtual is not None
    assert type(virtual.config) is custody._ConfigActive
    registered = binding.risk_selection.method
    active = virtual.config.activation.payload.risk_selection.method
    assert registered is not active
    return owner, registered, active


def test_native_stage_a_consumes_two_original_class_reads_without_another_method_factory() -> None:
    world = _world()
    owner, registered, _active = _actual_configured_methods(world)
    original = PaperConfigurationOwner.risk_selection(owner)
    assert original is not None
    root = world.repository._capture_root()
    requests = tuple(world.http.requests)
    observed: list[Any] = []

    def capture(frame: Any, result: Any) -> None:
        assert frame.f_locals["self"] is owner
        assert result is not None
        observed.append(result)

    with _on_return(_original_configured_risk_read_body(), capture):
        sample = world.source.collect_stage_a(world.intent())
    assert len(observed) == 2
    assert sample.method is observed[0].method
    assert sample.method is not registered
    assert sample.method == original.method
    assert sample.method.sigma_floor_crypto.as_tuple() == registered.sigma_floor_crypto.as_tuple()
    assert sample.method.ewma_lambda.hex() == registered.ewma_lambda.hex()
    assert observed[1].method == original.method
    assert tuple(world.http.requests) == requests
    assert world.repository._capture_root() is root
    assert world.streams.connect_attempts == 0


@pytest.mark.parametrize("attack", ["integer", "decimal-representation"])
def test_native_stage_a_cannot_accept_equally_changed_original_and_active_methods(
    attack: str,
) -> None:
    world = _world()
    owner, registered, active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    root = world.repository._capture_root()
    changed: list[tuple[dict[str, Any], str, Any]] = []
    try:
        for method in (registered, active):
            raw = vars(method)
            name = "kelly_recent_trades" if attack == "integer" else "sigma_floor_crypto"
            original = raw[name]
            changed.append((raw, name, original))
            raw[name] = (
                original + 1
                if attack == "integer"
                else prior._equal_decimal_with_extra_zero(original)
            )
        # The old consumer's ordinary equality still sees matching methods.
        assert registered == active
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert world.repository._capture_root() is root
    finally:
        for raw, name, original in reversed(changed):
            raw[name] = original
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    assert world.repository._capture_root() is root


@pytest.mark.parametrize("source", ["registered", "active"])
@pytest.mark.parametrize("timing", ["after-configuration", "after-derive"])
def test_native_stage_a_rechecks_private_configured_source_after_heavy_work(
    source: str, timing: str
) -> None:
    world = _world()
    owner, registered, active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    method = registered if source == "registered" else active
    raw = vars(method)
    original = raw["kelly_recent_trades"]
    root = world.repository._capture_root()
    changed: list[bool] = []

    def mutate(_frame: Any, _result: Any) -> None:
        if changed:
            return
        raw["kelly_recent_trades"] = original + 1
        changed.append(True)

    observed = market_native._configuration if timing == "after-configuration" else derive_inputs
    try:
        with _on_return(observed, mutate), pytest.raises(NativeStageAUnavailable) as refusal:
            world.source.collect_stage_a(world.intent())
        assert changed == [True], (
            type(refusal.value).__name__,
            str(refusal.value),
            type(refusal.value.__cause__).__name__,
            str(refusal.value.__cause__),
        )
        assert world.repository._capture_root() is root
    finally:
        raw["kelly_recent_trades"] = original
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    assert world.repository._capture_root() is root


def test_native_stage_a_final_method_comparison_keeps_decimal_representation() -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    root = world.repository._capture_root()
    changed: list[tuple[dict[str, Any], Decimal]] = []

    def mutate(frame: Any, _result: Any) -> None:
        consumed = frame.f_locals["method"]
        original = consumed.sigma_floor_crypto
        assert changed == []
        changed.append((vars(consumed), original))
        consumed.__dict__["sigma_floor_crypto"] = prior._equal_decimal_with_extra_zero(original)
        assert consumed == baseline.method

    try:
        with _on_return(derive_inputs, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert len(changed) == 1
        assert world.repository._capture_root() is root
    finally:
        for raw, original in changed:
            raw["sigma_floor_crypto"] = original
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


@pytest.mark.parametrize("name", ["risk_selection", "_read_risk_selection", "_fee_current"])
def test_native_stage_a_rejects_actual_owner_instance_shadow_without_donor_call(name: str) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    outward = PaperConfigurationOwner.risk_selection(owner)
    assert outward is not None
    assert name not in vars(owner)
    root = world.repository._capture_root()
    called: list[bool] = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        return outward

    vars(owner)[name] = donor
    try:
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        del vars(owner)[name]
    assert PaperConfigurationOwner.risk_selection(owner) == outward


def test_native_stage_a_refuses_changed_class_getter_without_donor_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    outward = PaperConfigurationOwner.risk_selection(owner)
    assert outward is not None
    root = world.repository._capture_root()
    called: list[bool] = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        return outward

    with monkeypatch.context() as mutation:
        mutation.setattr(PaperConfigurationOwner, "risk_selection", donor)
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
    assert called == []
    assert world.repository._capture_root() is root
    assert PaperConfigurationOwner.risk_selection(owner) == outward


@pytest.mark.parametrize("association", ["fixed-owner-index", "owner-repository"])
def test_native_stage_a_rejects_foreign_genuine_configuration_owner_before_read(
    association: str,
) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    args, _transport = prior._args()
    other = asyncio.run(native.build_virtual_account_runtime(**args))
    foreign = other.configuration
    assert foreign is not None
    assert PaperConfigurationOwner.risk_selection(foreign) is not None
    repository = world.repository
    root = repository._capture_root()
    original_index = repository._paper_configurations
    observed: list[bool] = []

    def capture(_frame: Any, _result: Any) -> None:
        observed.append(True)

    try:
        if association == "fixed-owner-index":
            repository._paper_configurations = other.clock_bundle.repository._paper_configurations
        else:
            owner._repository = other.clock_bundle.repository
        with (
            _on_return(_original_configured_risk_read_body(), capture),
            pytest.raises(NativeStageAUnavailable),
        ):
            world.source.collect_stage_a(world.intent())
        assert observed == []
        assert repository._capture_root() is root
    finally:
        repository._paper_configurations = original_index
        owner._repository = repository
    assert PaperConfigurationOwner.risk_selection(owner) is not None


def test_native_stage_a_normalizes_existing_owner_storage_preflight_without_descriptor_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    root = world.repository._capture_root()
    called: list[bool] = []

    def donor(_owner: object) -> object:
        called.append(True)
        raise AssertionError("native preflight must reject before descriptor dispatch")

    with monkeypatch.context() as mutation:
        mutation.setattr(PaperConfigurationOwner, "_repository", property(donor), raising=False)
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
    assert called == []
    assert world.repository._capture_root() is root
    assert PaperConfigurationOwner.risk_selection(owner) is not None


def test_native_stage_a_keeps_original_final_reader_when_module_alias_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    owner, registered, _active = _actual_configured_methods(world)
    outward = PaperConfigurationOwner.risk_selection(owner)
    assert outward is not None
    binding = owner._binding
    assert binding is not None
    settings = binding.loader_result
    raw, original = vars(registered), registered.kelly_recent_trades
    root = world.repository._capture_root()
    called: list[bool] = []
    changed: list[bool] = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        return outward.method, settings

    def mutate(_frame: Any, _result: Any) -> None:
        assert changed == []
        raw["kelly_recent_trades"] = original + 1
        changed.append(True)
        monkeypatch.setattr(market_native, "_configuration", donor)

    try:
        with _on_return(derive_inputs, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert changed == [True]
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        raw["kelly_recent_trades"] = original
    assert PaperConfigurationOwner.risk_selection(owner) == outward


def _callback_key(text: str, called: list[str]) -> str:
    class ForeignKey(str):
        __slots__ = ()

        def __hash__(self) -> int:
            called.append("hash")
            return str.__hash__(self)

        def __eq__(self, other: object) -> bool:
            called.append("equality")
            return str.__eq__(self, other) is True

    return ForeignKey(text)


def test_native_stage_a_refuses_consumed_method_key_before_hash_or_equality_callbacks() -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    root = world.repository._capture_root()
    changed: list[tuple[Any, dict[str, Any]]] = []
    called: list[str] = []

    def mutate(frame: Any, _result: Any) -> None:
        consumed = frame.f_locals["method"]
        original = vars(consumed)
        altered = dict(original)
        value = altered.pop("sigma_floor_crypto")
        altered[_callback_key("sigma_floor_crypto", called)] = value
        changed.append((consumed, original))
        object.__setattr__(consumed, "__dict__", altered)
        called.clear()  # Key insertion belongs to setup, before the guarded comparison.

    try:
        with _on_return(derive_inputs, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert len(changed) == 1
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        for consumed, original in changed:
            object.__setattr__(consumed, "__dict__", original)
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


def test_native_stage_a_refuses_owner_storage_key_before_hash_or_equality_callbacks() -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    root = world.repository._capture_root()
    original = vars(owner)
    changed = dict(original)
    called: list[str] = []
    value = changed.pop("_repository")
    changed[_callback_key("_repository", called)] = value
    object.__setattr__(owner, "__dict__", changed)
    called.clear()
    try:
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        object.__setattr__(owner, "__dict__", original)
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


def test_native_stage_a_refuses_native_proxy_registry_key_before_hash_or_equality_callbacks() -> (
    None
):
    """Actual dict-backed native proxy boundary, not arbitrary foreign mapping internals."""
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    repository = world.repository
    root = repository._capture_root()
    original = repository._paper_configurations
    changed: dict[Any, Any] = dict(original)
    called: list[str] = []
    value = changed.pop(RiskBook.PAPER)
    changed[_callback_key(RiskBook.PAPER.value, called)] = value
    repository._paper_configurations = MappingProxyType(changed)
    called.clear()
    try:
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert called == []
        assert repository._capture_root() is root
    finally:
        repository._paper_configurations = original
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


@pytest.mark.parametrize("slot", ["virtual-config", "active-registration"])
def test_native_stage_a_refuses_changed_association_slot_without_descriptor_dispatch(
    slot: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    root = world.repository._capture_root()
    virtual = root.books[RiskBook.PAPER].virtual
    assert virtual is not None
    kind, name = (
        (type(virtual), "config")
        if slot == "virtual-config"
        else (type(virtual.config), "registration")
    )
    called: list[bool] = []

    def donor(_original: object) -> object:
        called.append(True)
        raise AssertionError("actual C-slot identity must be checked before descriptor dispatch")

    with monkeypatch.context() as mutation:
        mutation.setattr(kind, name, property(donor))
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
    assert called == []
    assert world.repository._capture_root() is root
    assert PaperConfigurationOwner.risk_selection(owner) is not None


def _assert_original_candle_time(world: _World, sample: NativeStageA, published: object) -> None:
    store = world.hub._candle_store
    assert store is not None
    publication = store.series_observation_publication(BTC.symbol, Timeframe.H1)
    assert publication is not None
    assert publication[3] is published
    coverage = sample.series[0].completeness_1h
    assert coverage is not None
    assert coverage.as_of_utc_ns == publication[2]
    assert coverage.as_of_utc_ns <= sample.now_utc_ns


def test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication() -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    before = world.repository._capture_root()
    original = store.series_observation_publication(BTC.symbol, Timeframe.H1)
    assert original is not None
    first = world.source.collect_stage_a(world.intent())
    first_coverage = first.series[0].completeness_1h
    assert first_coverage is not None
    assert first_coverage.as_of_utc_ns == original[2]
    asyncio.run(world.runtime.clock_bundle.service.refresh_once())
    after = world.repository._capture_root()
    assert after.clock is not before.clock
    assert after.market.observations.series[BTC, Timeframe.H1] is original[3]
    reads = len(world.http.requests)
    second = world.source.collect_stage_a(world.intent())
    second_coverage = second.series[0].completeness_1h
    assert second_coverage is not None
    assert second_coverage.as_of_utc_ns == first_coverage.as_of_utc_ns
    assert store.series_observation_publication(BTC.symbol, Timeframe.H1) == original
    assert len(world.http.requests) == reads
    assert world.repository._capture_root() is after


@pytest.mark.parametrize("damage", ["future", "reversed", "utc", "clock", "series"])
def test_native_stage_a_refuses_model_candle_observation_damage_and_restores_the_original(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    before = world.repository._capture_root()
    frame = store._symbols[BTC.symbol].frames[Timeframe.H1]
    held = frame.observation
    assert held is not None
    assert held[2] is not None
    body, reading, mapping = held
    assert mapping is not None
    snapshot, corrected, published = mapping
    if damage == "future":
        reading = replace(
            reading, monotonic_after_ns=world.runtime.clock_bundle._clock.monotonic_ns() + 10**9
        )
    elif damage == "reversed":
        reading = replace(reading, monotonic_before_ns=reading.monotonic_after_ns + 1)
    elif damage == "utc":
        corrected += 1
    elif damage == "clock":
        snapshot = replace(snapshot, invalidated=True, samples=())
    else:
        published = before.market.observations.series[ETH, Timeframe.H1]
    with monkeypatch.context() as patch:
        patch.setattr(frame, "observation", (body, reading, (snapshot, corrected, published)))
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert world.repository._capture_root() is before
    original = world.source.collect_stage_a(world.intent())
    coverage = original.series[0].completeness_1h
    assert coverage is not None
    assert coverage.as_of_utc_ns == held[2][1]
    assert world.repository._capture_root() is before


def test_native_bound_clock_cannot_be_renominated_by_fresh_observation_collector_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    before = world.repository._capture_root()
    reading = store.series_observation(BTC.symbol, Timeframe.H1)
    assert reading is not None

    def donor(_clock: object) -> int:
        raise AssertionError("CANDLE_RENOMINATED_CLOCK_DONOR_RAN")

    with monkeypatch.context() as patch:
        patch.setattr(SystemClock.monotonic_ns, "__code__", donor.__code__)
        fresh_data = candle_native._series_clock_origin(world.runtime.clock_bundle._clock)
        patch.setattr(store, "_observation_clock", fresh_data)
        with pytest.raises(ValueError, match="CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED"):
            store.series_observation(BTC.symbol, Timeframe.H1)
        assert world.repository._capture_root() is before
    restored = world.source.collect_stage_a(world.intent())
    coverage = restored.series[0].completeness_1h
    assert coverage is not None
    assert coverage.as_of_utc_ns <= restored.now_utc_ns
    assert store.series_observation(BTC.symbol, Timeframe.H1) is reading
    assert world.repository._capture_root() is before


def test_actual_scalar_copier_model_retains_the_genuine_published_candle_history_and_time() -> None:
    world = _world()
    keeper = world.hub._candle_keeper
    assert keeper is not None
    tier = HistoryTier("original M1 history", (BTC.symbol,), (HistoryFrame(Timeframe.M1),))
    actual_clock = world.runtime.clock_bundle._clock
    assert isinstance(actual_clock, SystemClock)
    plan = _fresh_history_plan(tier, world.runtime.clock_bundle, actual_clock)
    report = asyncio.run(keeper._bootstrap.run(plan, {BTC.symbol: USD}))
    assert report.complete
    before = world.repository._capture_root()
    original = before.market.observations.series[BTC, Timeframe.M1]
    # Only a DATA projection by the actual scalar copier; no fabricated Source installation.
    copied = _series_with_contract_price(original, None)
    assert copied is not original
    assert copied.closed is original.closed
    assert copied.original_observed_mono_ns is original.original_observed_mono_ns
    assert market_native._same_candle_publication(original, copied)
    assert not market_native._same_candle_publication(
        original, before.market.observations.series[ETH, Timeframe.H1]
    )
    assert world.repository._capture_root() is before


@pytest.mark.parametrize("reader", ["observation", "publication"])
@pytest.mark.parametrize("damage", ["alias", "code"])
def test_native_candle_original_readers_refuse_alias_and_same_function_code_donation(
    reader: str, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    before = world.repository._capture_root()
    name = (
        "_STAGE_A_OBSERVATION_NATIVE"
        if reader == "observation"
        else "_STAGE_A_OBSERVATION_PUBLICATION"
    )
    original = getattr(market_native, name)
    assert type(original) is FunctionType

    def donor(_store: object, _symbol: str, _timeframe: Timeframe) -> None:
        raise AssertionError("CANDLE_SOURCE_READER_DONOR_RAN")

    with monkeypatch.context() as patch:
        if damage == "alias":
            patch.setattr(market_native, name, donor)
        else:
            patch.setattr(original, "__code__", donor.__code__)
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert world.repository._capture_root() is before
    restored = world.source.collect_stage_a(world.intent())
    assert restored.series[0].completeness_1h is not None
    assert world.repository._capture_root() is before


# Genuine original published Source reads; hostile changes below are labelled DATA MODELs.
def test_original_completeness_accessor_reads_published_utc_without_clock_or_source_work() -> None:
    world = _world()
    root = world.repository._capture_root()
    store = world.hub._candle_store
    assert store is not None
    publication = store.series_observation_publication(BTC.symbol, Timeframe.H1)
    assert publication is not None
    calls: list[object] = []
    requests = tuple(world.http.requests)

    def observed(_frame: Any, result: object) -> None:
        calls.append(result)

    with (
        _on_return(SystemClock.read_bracket, observed),
        _on_return(SystemClock.monotonic_ns, observed),
        _on_return(SystemClock.now_utc_ns, observed),
        _on_return(market_native._collect_native_stage_a, observed),
    ):
        result = world.source.series_completeness(BTC, Timeframe.H1)
    assert result is not None
    row = root.market.observations.series[BTC, Timeframe.H1]
    assert result.as_of_utc_ns == publication[2]
    assert result.bar_count == row.count
    assert result.first_open_ms == row.first_open_ms
    assert result.last_open_ms == row.last_open_ms
    assert result.gap_count == len(row.gaps)
    assert result.incomplete is row.incomplete
    assert calls == []
    assert tuple(world.http.requests) == requests
    assert world.repository._capture_root() is root


def test_original_completeness_preserves_time_across_real_clock_and_mark_publications() -> None:
    world = _world()
    before = world.repository._capture_root()
    original = world.source.series_completeness(BTC, Timeframe.H1)
    assert original is not None
    asyncio.run(world.runtime.clock_bundle.service.refresh_once())
    clock_root = world.repository._capture_root()
    assert clock_root.clock is not before.clock
    assert world.source.series_completeness(BTC, Timeframe.H1) == original
    world.http.mark_price = "101"
    assert asyncio.run(world.hub._fallback.poll_once(USD))
    marked = world.repository._capture_root()
    assert marked is not clock_root
    assert marked.market is not clock_root.market
    assert (
        marked.market.observations.series[BTC, Timeframe.H1]
        is (before.market.observations.series[BTC, Timeframe.H1])
    )
    requests = tuple(world.http.requests)
    assert world.source.series_completeness(BTC, Timeframe.H1) == original
    assert tuple(world.http.requests) == requests
    assert world.repository._capture_root() is marked


@pytest.mark.parametrize(
    "damage", ["missing", "future", "reversed", "utc", "clock", "series", "body", "coverage"]
)
def test_original_completeness_accessor_refuses_model_observation_damage_and_restores(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    root = world.repository._capture_root()
    sym = store._symbols[BTC.symbol]
    frame = sym.frames[Timeframe.H1]
    held = frame.observation
    assert held is not None
    assert held[2] is not None
    body, reading, mapping = held
    assert mapping is not None
    snapshot, corrected, published = mapping
    original = world.source.series_completeness(BTC, Timeframe.H1)
    assert original is not None
    with monkeypatch.context() as mutation:
        if damage == "missing":
            mutation.setattr(frame, "observation", None)
        elif damage == "coverage":
            mutation.setattr(sym, "recheck_since_ns", reading.monotonic_after_ns)
        else:
            if damage == "future":
                reading = replace(reading, monotonic_after_ns=reading.monotonic_after_ns + 10**9)
            elif damage == "reversed":
                reading = replace(reading, monotonic_before_ns=reading.monotonic_after_ns + 1)
            elif damage == "utc":
                corrected += 1
            elif damage == "clock":
                snapshot = replace(snapshot, invalidated=True, samples=())
            elif damage == "series":
                published = root.market.observations.series[ETH, Timeframe.H1]
            else:
                other = store._symbols[ETH.symbol].frames[Timeframe.H1].observation
                assert other is not None
                body = other[0]
            mutation.setattr(
                frame, "observation", (body, reading, (snapshot, corrected, published))
            )
        assert world.source.series_completeness(BTC, Timeframe.H1) is None
        assert world.repository._capture_root() is root
    assert world.source.series_completeness(BTC, Timeframe.H1) == original
    assert frame.observation is held
    assert world.repository._capture_root() is root


def test_original_completeness_accessor_keeps_unknown_history_unknown() -> None:
    world = _world(history=False)
    root = world.repository._capture_root()
    requests = tuple(world.http.requests)
    assert world.source.series_completeness(BTC, Timeframe.H1) is None
    assert (
        world.source.series_completeness(InstrumentKey(USD, "UNTRACKEDUSDT"), Timeframe.H1) is None
    )
    assert tuple(world.http.requests) == requests
    assert world.repository._capture_root() is root


@pytest.mark.parametrize(
    "damage",
    ["reader-alias", "reader-code", "blocked-alias", "blocked-code", "constructor", "validator"],
)
def test_original_completeness_accessor_refuses_donated_callbacks_before_dispatch(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    root = world.repository._capture_root()
    original = world.source.series_completeness(BTC, Timeframe.H1)
    assert original is not None

    def donor(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("CANDLE_COMPLETENESS_DONOR_RAN")

    with monkeypatch.context() as mutation:
        if damage == "reader-alias":
            mutation.setattr(market_native, "_STAGE_A_OBSERVATION_PUBLICATION", donor)
        elif damage == "blocked-alias":
            mutation.setattr(market_native, "_market_blocked", donor)
        else:
            function: object
            if damage == "reader-code":
                function = market_native._STAGE_A_OBSERVATION_PUBLICATION
            elif damage == "blocked-code":
                function = _market_blocked
            elif damage == "constructor":
                function = SeriesCompleteness.__init__
            else:
                function = SeriesCompleteness._consistent
            assert isinstance(function, FunctionType)
            mutation.setattr(function, "__code__", donor.__code__)
        with pytest.raises(ValueError, match="CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED"):
            world.source.series_completeness(BTC, Timeframe.H1)
        assert world.repository._capture_root() is root
    assert world.source.series_completeness(BTC, Timeframe.H1) == original
    assert world.repository._capture_root() is root


@pytest.mark.parametrize("owner", ["source", "store"])
def test_original_completeness_accessor_checks_own_shadow_before_any_getter(
    owner: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    root = world.repository._capture_root()
    store = world.hub._candle_store
    assert store is not None
    original = world.source.series_completeness(BTC, Timeframe.H1)
    assert original is not None

    def donor(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("CANDLE_COMPLETENESS_SHADOW_DONOR_RAN")

    with monkeypatch.context() as mutation:
        if owner == "source":
            mutation.setitem(vars(world.source), "series_completeness", donor)
        else:
            mutation.setitem(vars(store), "series_observation_publication", donor)
        with pytest.raises(ValueError, match="PAPER_CONTRACT_ORIGINAL"):
            BinanceMarketSource.series_completeness(world.source, BTC, Timeframe.H1)
        assert world.repository._capture_root() is root
    assert world.source.series_completeness(BTC, Timeframe.H1) == original
    assert world.repository._capture_root() is root


def test_original_completeness_rechecks_constructor_after_the_actual_observation_getter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    root = world.repository._capture_root()
    original = world.source.series_completeness(BTC, Timeframe.H1)
    assert original is not None
    constructor = SeriesCompleteness.__init__
    reached: list[object] = []

    def donor(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("CANDLE_COMPLETENESS_LATE_CONSTRUCTOR_DONOR_RAN")

    with monkeypatch.context() as mutation:

        def damage(_frame: Any, result: object) -> None:
            reached.append(result)
            mutation.setattr(constructor, "__code__", donor.__code__)

        with (
            _on_return(CandleStore.series_observation_publication, damage),
            pytest.raises(ValueError, match="CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED"),
        ):
            world.source.series_completeness(BTC, Timeframe.H1)
        assert len(reached) == 1
        assert world.repository._capture_root() is root
    assert world.source.series_completeness(BTC, Timeframe.H1) == original
    assert world.repository._capture_root() is root


# CND-01 exercises actual native producer returns, not a fabricated publication.
def _read_original_hourly_history(world: _World) -> "HistoryReport":
    keeper = world.hub._candle_keeper
    assert keeper is not None
    tier = HistoryTier(
        "original observation revalidation", (BTC.symbol,), (HistoryFrame(Timeframe.H1, 1),)
    )
    actual_clock = world.runtime.clock_bundle._clock
    assert isinstance(actual_clock, SystemClock)
    plan = _fresh_history_plan(tier, world.runtime.clock_bundle, actual_clock)
    return asyncio.run(keeper._bootstrap.run(plan, {BTC.symbol: USD}))


def _repeat_original_hourly_history(world: _World) -> None:
    report = _read_original_hourly_history(world)
    assert report.complete
    assert report.pages_fetched > 0
    assert report.bars_rejected == report.beyond_end == 0


def test_candle_mapping_refuses_a_swapped_actual_predecessor_after_the_real_cas() -> None:
    world = _world()
    prior = world.repository._capture_root()
    asyncio.run(world.runtime.clock_bundle.service.refresh_once())
    expected = world.repository._capture_root()
    assert expected.clock is not prior.clock
    changes: list[tuple[Any, object]] = []
    store = world.hub._candle_store
    assert store is not None

    def swap(frame: Any, result: object) -> None:
        if result is not MarketSourcePublishStatus.PUBLISHED:
            return
        completed = frame.f_locals["completed"]
        invocation = completed.invocation
        if invocation.owner is store and invocation.key == (BTC.symbol, Timeframe.H1.value):
            changes.append((invocation, invocation.expected_root))
            # Hostile MODEL mutation of the actual issued invocation after the actual CAS.
            object.__setattr__(invocation, "expected_root", prior)

    try:
        with _on_return(BinanceMarketSource._consume, swap):
            _repeat_original_hourly_history(world)
        assert changes
        assert world.repository._capture_root().market is not expected.market
        assert store.series_observation_publication(BTC.symbol, Timeframe.H1) is None
        assert world.source.series_completeness(BTC, Timeframe.H1) is None
    finally:
        for invocation, original in reversed(changes):
            object.__setattr__(invocation, "expected_root", original)
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


def test_candle_mapping_uses_the_original_predecessor_after_a_real_later_clock_publication() -> (
    None
):
    world = _world()
    before = world.repository._capture_root()
    updates: list[object] = []
    store = world.hub._candle_store
    assert store is not None

    def publish(frame: Any, result: object) -> None:
        if result is not MarketSourcePublishStatus.PUBLISHED or updates:
            return
        invocation = frame.f_locals["completed"].invocation
        if invocation.owner is store and invocation.key == (BTC.symbol, Timeframe.H1.value):
            updates.append(world.repository.clock_source().invalidate())

    with _on_return(BinanceMarketSource._consume, publish):
        _repeat_original_hourly_history(world)
    assert len(updates) == 1
    after = world.repository._capture_root()
    assert after.clock is not before.clock
    publication = store.series_observation_publication(BTC.symbol, Timeframe.H1)
    assert publication is not None
    assert publication[1] is before.clock.snapshot
    result = world.source.series_completeness(BTC, Timeframe.H1)
    assert result is not None
    assert result.as_of_utc_ns == publication[2]
    assert world.repository._capture_root() is after


@pytest.mark.parametrize("damage", ["alias", "code"])
def test_candle_mapping_rechecks_original_projector_after_the_actual_observation_getter(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    original = market_native._candle_observation_utc
    mapper_code = market_native._map_published_candle_observations.__code__
    reached: list[object] = []

    def donor(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("CANDLE_PUBLISHER_PROJECTION_DONOR_RAN")

    with monkeypatch.context() as mutation:

        def damage_projection(frame: Any, result: object) -> None:
            if frame.f_back is None or frame.f_back.f_code is not mapper_code:
                return
            reached.append(result)
            if damage == "alias":
                mutation.setattr(market_native, "_candle_observation_utc", donor)
            else:
                mutation.setattr(original, "__code__", donor.__code__)

        with _on_return(CandleStore.series_observation, damage_projection):
            report = _read_original_hourly_history(world)
        assert reached
        assert not report.complete
        assert len(report.series) == 1
        assert report.series[0].state is SeriesState.FAILED
        assert report.series[0].reason == "ValueError"
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


@pytest.mark.parametrize("target", ["symbol-get", "frame-get", "frame-set"])
def test_candle_mapping_checks_frame_lookup_and_write_after_the_actual_observation_getter(
    target: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    sym = store._symbols[BTC.symbol]
    frame_kind = type(sym.frames[Timeframe.H1])
    kind = type(sym) if target == "symbol-get" else frame_kind
    name = "__setattr__" if target == "frame-set" else "__getattribute__"
    mapper_code = market_native._map_published_candle_observations.__code__
    reached: list[object] = []

    def donor(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("CANDLE_PUBLISHER_FRAME_DONOR_RAN")

    with monkeypatch.context() as mutation:

        def damage_lookup(frame: Any, result: object) -> None:
            if frame.f_back is None or frame.f_back.f_code is not mapper_code:
                return
            reached.append(result)
            mutation.setattr(kind, name, donor)

        with _on_return(CandleStore.series_observation, damage_lookup):
            report = _read_original_hourly_history(world)
        assert reached
        assert not report.complete
        assert len(report.series) == 1
        assert report.series[0].state is SeriesState.FAILED
        assert report.series[0].reason == "ValueError"
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


@pytest.mark.parametrize("shape", ["empty", "coherent"])
def test_actual_candle_publisher_never_dispatches_callbacks_nominated_by_cached_tuple(
    shape: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    retained = store._observation_clock
    calls: list[str] = []

    def donor_mono() -> int:
        calls.append("mono")
        raise AssertionError("CANDLE_CACHED_MONO_DONOR_RAN")

    def donor_utc() -> int:
        calls.append("utc")
        raise AssertionError("CANDLE_CACHED_UTC_DONOR_RAN")

    forged = (
        retained[0],
        retained[1],
        () if shape == "empty" else retained[2],
        () if shape == "empty" else retained[3],
        donor_mono,
        donor_utc,
        () if shape == "empty" else retained[6],
    )
    with monkeypatch.context() as mutation:
        mutation.setattr(store, "_observation_clock", forged)
        report = _read_original_hourly_history(world)
        assert not report.complete
        assert len(report.series) == 1
        assert report.series[0].state is SeriesState.FAILED
        assert report.series[0].reason == "ValueError"
        assert calls == []
    assert store._observation_clock is retained
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


def test_actual_candle_predecessor_identity_precedes_a_model_clone_snapshot_getter() -> None:
    world = _world()
    root = world.repository._capture_root()
    store = world.hub._candle_store
    assert store is not None
    calls: list[object] = []
    changes: list[tuple[Any, object]] = []

    class ModelClock:
        @property
        def snapshot(self) -> object:
            calls.append(self)
            raise AssertionError("CANDLE_UNISSUED_PREDECESSOR_SNAPSHOT_DONOR_RAN")

    # Hostile MODEL exact _Root shell; never installed in the real repository.
    clone = replace(root, clock=ModelClock())

    def substitute(frame: Any, _result: object) -> None:
        invocation = frame.f_locals["invocation"]
        if invocation.owner is store and invocation.key == (BTC.symbol, Timeframe.H1.value):
            changes.append((invocation, invocation.expected_root))
            object.__setattr__(invocation, "expected_root", clone)

    try:
        with _on_return(BinanceMarketSource._updates, substitute):
            _repeat_original_hourly_history(world)
        assert changes
        assert calls == []
        after = world.repository._capture_root()
        assert after is not root  # The original stale path publishes its real abort fence.
        assert after.head == root.head
        assert after.books is root.books
        assert after.receipts is root.receipts
        assert after.contexts is root.contexts
        assert after.records is root.records
        assert after.clock is root.clock
        assert after.market is not root.market
        assert _market_blocked(after.market, _SourceFamily.SERIES, (BTC.symbol, Timeframe.H1.value))
        assert world.source.series_completeness(BTC, Timeframe.H1) is None
    finally:
        for invocation, original in reversed(changes):
            object.__setattr__(invocation, "expected_root", original)
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


def test_actual_candle_clock_receiver_is_the_original_controller_clock_before_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    retained_clock, retained_origin = store._clock, store._observation_clock
    calls: list[str] = []

    class ModelClock(SystemClock):
        def monotonic_ns(self) -> int:
            calls.append("mono")
            raise AssertionError("CANDLE_UNISSUED_CLOCK_MONO_RAN")

        def now_utc_ns(self) -> int:
            calls.append("utc")
            raise AssertionError("CANDLE_UNISSUED_CLOCK_UTC_RAN")

    model = ModelClock()
    # A matching DATA collector result remains unissued; actual controller is untouched.
    model_origin = candle_native._series_clock_origin(model)
    with monkeypatch.context() as mutation:

        def substitute(_frame: object, _result: object) -> None:
            # After the old gap-processing clock read, before the new observation bracket.
            mutation.setattr(store, "_clock", model)
            mutation.setattr(store, "_observation_clock", model_origin)

        with _on_return(CandleStore._observation_body, substitute):
            report = _read_original_hourly_history(world)
        assert not report.complete
        assert len(report.series) == 1
        assert report.series[0].state is SeriesState.FAILED
        assert report.series[0].reason == "ValueError"
        assert calls == []
    assert store._clock is retained_clock
    assert store._observation_clock is retained_origin
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


@pytest.mark.parametrize("field", ["layout", "links"])
def test_actual_candle_cached_metadata_kind_is_checked_before_nested_iteration(
    field: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    store = world.hub._candle_store
    assert store is not None
    retained = store._observation_clock
    calls: list[str] = []

    class ModelRows:
        def __iter__(self) -> Any:
            calls.append(field)
            raise AssertionError("CANDLE_CACHED_METADATA_ITERATOR_RAN")

    forged = list(retained)
    if field == "layout":
        forged[2] = ((type(retained[0]), ModelRows()),)
    else:
        forged[6] = ((retained[0], ModelRows()),)
    with monkeypatch.context() as mutation:
        mutation.setattr(store, "_observation_clock", tuple(forged))
        report = _read_original_hourly_history(world)
        assert not report.complete
        assert len(report.series) == 1
        assert report.series[0].state is SeriesState.FAILED
        assert report.series[0].reason == "ValueError"
        assert calls == []
    assert store._observation_clock is retained
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


@pytest.mark.parametrize("entry", ["completeness", "read-context", "stage-a"])
@pytest.mark.parametrize("damage", ["carrier", "coherent-pair"])
def test_original_candle_context_is_retained_before_any_live_global_carrier_dispatch(
    entry: str, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world()
    before = world.source.series_completeness(BTC, Timeframe.H1)
    assert before is not None
    root = world.repository._capture_root()
    calls: list[str] = []

    def donor(_source: object) -> None:
        calls.append("callback")
        raise AssertionError("CANDLE_SUBSTITUTED_SOURCE_CONTEXT_RAN")

    class ModelRole:
        def __iter__(self) -> Any:
            calls.append("iter")
            raise AssertionError("CANDLE_SUBSTITUTED_CONTEXT_CARRIER_ITERATED")

    with monkeypatch.context() as mutation:
        if damage == "carrier":
            mutation.setattr(market_native, "_CONTRACT_SOURCE_CONTEXT_ROLE", ModelRole())
        else:
            mutation.setattr(market_native, "_CONTRACT_SOURCE_CONTEXT", donor)
            mutation.setattr(
                market_native,
                "_CONTRACT_SOURCE_CONTEXT_ROLE",
                (donor, donor.__code__, donor.__globals__),
            )

        def read_entry() -> None:
            if entry == "completeness":
                world.source.series_completeness(BTC, Timeframe.H1)
            elif entry == "read-context":
                world.source._candle_read_context()
            else:
                world.source.collect_stage_a(world.intent())

        failure = NativeStageAUnavailable if entry == "stage-a" else ValueError
        with pytest.raises(failure, match="CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED"):
            read_entry()
        assert calls == []
        assert world.repository._capture_root() is root
    assert world.source.series_completeness(BTC, Timeframe.H1) == before
    restored = world.source.collect_stage_a(world.intent())
    assert restored.series
    assert world.repository._capture_root() is root


def test_actual_history_publisher_refuses_a_coherent_live_context_pair_before_donor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    before = world.repository._capture_root()
    calls: list[str] = []

    def donor(_source: object) -> None:
        globals()["_CANDLE_PRODUCER_MODEL_CALLS"].append("called")

    # The hostile MODEL uses the ACTUAL Source namespace and matching pair.
    nominated = FunctionType(donor.__code__, vars(market_native))
    with monkeypatch.context() as mutation:
        mutation.setitem(vars(market_native), "_CANDLE_PRODUCER_MODEL_CALLS", calls)
        mutation.setattr(market_native, "_CONTRACT_SOURCE_CONTEXT", nominated)
        mutation.setattr(
            market_native,
            "_CONTRACT_SOURCE_CONTEXT_ROLE",
            (
                nominated,
                nominated.__code__,
                nominated.__globals__,
            ),
        )
        report = _read_original_hourly_history(world)
        assert not report.complete
        assert len(report.series) == 1
        assert report.series[0].state is SeriesState.FAILED
        assert report.series[0].reason == "ValueError"
        assert calls == []
        after = world.repository._capture_root()
        assert after.head == before.head
        assert after.books is before.books
        assert after.receipts is before.receipts
        assert after.contexts is before.contexts
        assert after.records is before.records
        assert after.clock is before.clock
    _repeat_original_hourly_history(world)
    assert world.source.series_completeness(BTC, Timeframe.H1) is not None


_COLD_CANDLE_COMPLETION = r"""
import json
import sys
from types import ModuleType
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import trader.marketdata.candle_store as store
name = "trader.admin.ctl.market_source"
assert name not in sys.modules
seal = store._SERIES_OBSERVATION_SEAL
calls = []
def foreign(_source):
    calls.append("donor")
row = (foreign, foreign.__code__, foreign.__globals__, foreign.__closure__, (),
       foreign.__defaults__, foreign.__kwdefaults__, ())
def refused():
    try:
        seal(row)
    except ValueError as exc:
        assert str(exc) == "CANDLE_ORIGINAL_SOURCE_COMPLETION_REQUIRED"
    else:
        raise AssertionError("cold foreign context consumed original completion")
refused()
assert calls == []
partial = ModuleType(name)
sys.modules[name] = partial
try:
    refused()
    assert calls == []
finally:
    assert sys.modules.get(name) is partial
    del sys.modules[name]
import trader.admin.ctl.market_source as source
assert sys.modules[name] is source
assert not hasattr(store, "_SERIES_OBSERVATION_SEAL")
try:
    seal(row)
except RuntimeError as exc:
    assert str(exc) == "candle Source originals already completed"
else:
    raise AssertionError("completed original context seal accepted second completion")
assert calls == []
from tests.unit.ctl.test_stage_a_wiring import _world, _repeat_original_hourly_history, BTC
from trader_domain.candles import Timeframe
world = _world()
_repeat_original_hourly_history(world)
assert world.source.series_completeness(BTC, Timeframe.H1) is not None
assert world.hub.live_tasks == 0
print(json.dumps({"absent": "REFUSED", "incomplete": "REFUSED", "second": "REFUSED",
                  "donor_calls": 0, "actual_history": "PUBLISHED"}))
"""


def test_cold_original_context_completion_refuses_foreign_preseed_and_remains_usable() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            _COLD_CANDLE_COMPLETION,
            str(Path(market_native.__file__).parents[3]),
            str(Path(__file__).parents[3]),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert json.loads(result.stdout) == {
        "absent": "REFUSED",
        "incomplete": "REFUSED",
        "second": "REFUSED",
        "donor_calls": 0,
        "actual_history": "PUBLISHED",
    }
