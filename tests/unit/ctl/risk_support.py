"""R12's full native pipeline over public wire fakes and explicit measured scenario inputs.

The actual factory, account, clock bundle, market producers, Stage A and RiskEngine remain real.
These inputs are synthetic observations; they do not claim production volume/funding availability.
"""

import asyncio
import io
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import Any, overload

from tests.contract.stream.fakes import FakeStreamTransport
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.config.support import valid_bootstrap
from tests.unit.domain.quality_support import make_global, symbol_verdict
from tests.unit.marketdata.candlekit import make_history_settings
from tests.unit.marketdata.hubkit import ALL_KEYS, ORIGINS, FixedJitter, target_of
from tests.unit.marketdata.support import make_policy, make_settings
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl.market_real_wiring import AsyncioWaiter, BudgetRateSink, rest_pool_probe
from trader.admin.ctl.market_source import build_binance_market_source
from trader.admin.ctl.market_wiring import MarketConfig
from trader.admin.ctl.risk import (
    CheckRequest,
    OfflineLimitsWiring,
    StreamConsole,
    StreamSink,
    run_risk,
)
from trader.admin.ctl.risk_wiring import CheckResources, CheckResult, HubRiskInputs, R12CheckWiring
from trader.admin.ctl.virtual_account import VirtualAccountRuntime, build_virtual_account_runtime
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk.inputs import MarketQuote, OwnedInstruments
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, Clock, SystemClock
from trader_domain.market_models import StreamHost
from trader_domain.risk_inputs import (
    FundingSample,
    GlobalQuality,
    OperatingFacts,
    SymbolQuality,
    VenueOperatingFacts,
    VolumeSample,
)
from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json
from trader_domain.venues import ContractVenue, InstrumentKey, VenueId

type RiskListingBootstrap = Callable[
    [set[InstrumentKey], int, CheckResources, VirtualAccountRuntime, HubRiskInputs], Awaitable[None]
]

DATA = Path(__file__).resolve().parents[2] / "integration" / "risk" / "data"
_REST_DATA = Path(__file__).resolve().parents[1] / "binance_market" / "rest_data"


def _raw_body(name: str) -> bytes:
    """Read the same captured public bytes without importing signed test-client rigs."""
    return (_REST_DATA / name).read_bytes()


async def _history_turn() -> None:
    """Let already-due timers wake readers before returning a zero-latency history page."""
    ready = asyncio.Event()
    handle = asyncio.get_running_loop().call_later(0, ready.set)
    try:
        await ready.wait()
    finally:
        handle.cancel()


@dataclass
class PublicScenarioHttp:
    """Captured listings plus explicit synthetic public price/depth/bar wire observations."""

    clock: Clock
    requests: list[HttpRequest] = field(default_factory=list)
    depth_ids: dict[str, int] = field(default_factory=dict)
    depth_snapshots: list[tuple[str, int]] = field(default_factory=list)
    catalog_boundary: Callable[[], Awaitable[None]] | None = None
    catalog_reads: int = 0
    catalog_deadline_ns: int | None = None
    catalog_events: list[dict[str, object]] = field(default_factory=list)
    missing_risk_symbol: bool = False
    optional_failure: str | None = None
    failure_status: int = 503
    nontrading_symbol: bool = False
    failed_operations: list[str] = field(default_factory=list)
    schedule_boundary: Callable[[], None] | None = None
    clock_invalidated: bool = False
    fail_clock_after_invalidation: bool = False
    time_requests_after_invalidation: int = 0
    closed: bool = False

    def optional_response(self, operation: str) -> HttpResponse | None:
        if self.optional_failure == "unexpected" and operation == "risk_listing":
            raise ValueError("unexpected public fixture implementation")
        if self.optional_failure != operation:
            return None
        self.failed_operations.append(operation)
        return response(b"CANARY-R12-PUBLIC-FAILURE", status=self.failure_status)

    def failure_for_path(self, path: str) -> HttpResponse | None:
        if path.endswith("/exchangeInfo"):
            self.catalog_reads += 1
            return None if self.catalog_reads <= 2 else self.optional_response("risk_listing")
        operations = (
            ("/fapi/v1/time", "clock"),
            ("/tradingSchedule", "schedule"),
            ("/depth", "depth"),
            ("/klines", "klines"),
        )
        return next(
            (
                self.optional_response(operation)
                for suffix, operation in operations
                if path.endswith(suffix)
            ),
            None,
        )

    def catalog_response(self, label: str) -> HttpResponse:
        document = json.loads(_raw_body(f"exchange_info_{label}.json"))
        wanted = (
            {"BTCUSD_PERP"} if label == "dapi" else {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"}
        )
        document["symbols"] = [row for row in document["symbols"] if row["symbol"] in wanted]
        if self.nontrading_symbol:
            for row in document["symbols"]:
                if row["symbol"] == "BTCUSDT":
                    row["status"] = "PENDING_TRADING"
        if self.missing_risk_symbol and self.catalog_reads > 2:
            document["symbols"] = [row for row in document["symbols"] if row["symbol"] != "BTCUSDT"]
        return response(document)

    def time_response(self, now_ms: int) -> HttpResponse:
        if self.clock_invalidated:
            self.time_requests_after_invalidation += 1
            if self.fail_clock_after_invalidation:
                return response(b"CANARY-R12-PUBLIC-TIME-UNAVAILABLE", status=503)
        return response({"serverTime": now_ms})

    def schedule_response(self) -> HttpResponse:
        if self.schedule_boundary is not None:
            self.schedule_boundary()
        return response(_raw_body("trading_schedule.json"))

    async def observed_catalog_response(self, label: str) -> HttpResponse:
        event: dict[str, object] = {
            "ordinal": self.catalog_reads,
            "host": label,
            "opened_mono_ns": self.clock.monotonic_ns(),
            "risk_bootstrap_deadline_ns": self.catalog_deadline_ns,
        }
        self.catalog_events.append(event)
        try:
            if self.catalog_boundary is not None:
                await self.catalog_boundary()
            return self.catalog_response(label)
        finally:
            event["returned_mono_ns"] = self.clock.monotonic_ns()

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:  # noqa: PLR0911 - distinct public wire routes
        del deadlines
        assert request.method == "GET"
        assert not any(name.lower() == "x-mbx-apikey" for name, _ in request.headers)
        assert not {"signature", "timestamp", "recvWindow"} & set(query_of(request))
        self.requests.append(request)
        path = request.path
        now_ms = self.clock.now_utc_ns() // NS_PER_MS
        if (failed := self.failure_for_path(path)) is not None:
            return failed
        if path == "/fapi/v1/time":
            return self.time_response(now_ms)
        label = "dapi" if path.startswith("/dapi/") else "fapi"
        if path.endswith("/exchangeInfo"):
            return await self.observed_catalog_response(label)
        if path.endswith("/tradingSchedule"):
            return self.schedule_response()
        symbols = ("BTCUSD_PERP",) if label == "dapi" else ("BTCUSDT", "ETHUSDT")
        if path.endswith("/premiumIndex"):
            return response(
                [
                    {
                        "symbol": symbol,
                        "markPrice": "1000",
                        "indexPrice": "1000",
                        "estimatedSettlePrice": "1000",
                        "lastFundingRate": "0.0001",
                        "interestRate": "0.0001",
                        "nextFundingTime": now_ms + 28_800_000,
                        "time": now_ms,
                    }
                    for symbol in symbols
                ]
            )
        if path.endswith("/ticker/bookTicker"):
            return response(
                [
                    {
                        "symbol": symbol,
                        "bidPrice": "999.9",
                        "bidQty": "10000",
                        "askPrice": "1000.1",
                        "askQty": "10000",
                        "lastUpdateId": 1,
                        "time": now_ms,
                    }
                    for symbol in symbols
                ]
            )
        if path.endswith("/depth"):
            symbol = query_of(request)["symbol"]
            update_id = self.depth_ids.get(symbol, 1)
            self.depth_snapshots.append((symbol, update_id))
            return response(
                {
                    "lastUpdateId": update_id,
                    "E": now_ms,
                    "T": now_ms,
                    "bids": [
                        [str(Decimal(1000) - Decimal(level) / 10), "10000"]
                        for level in range(1, 101)
                    ],
                    "asks": [
                        [str(Decimal(1000) + Decimal(level) / 10), "10000"]
                        for level in range(1, 101)
                    ],
                }
            )
        assert path.endswith("/klines"), path
        # Complete through a timer, like asynchronous I/O: a bare sleep(0) continuation
        # runs ahead of due timer wakeups and can feed another costly native page first.
        # Captured catalogs retain their existing atomic native read/root association.
        await _history_turn()
        query = query_of(request)
        frame = Timeframe(query["interval"])
        step = frame.milliseconds
        end = int(query.get("endTime", str(now_ms)))
        last = min((end + 1) // step * step - step, now_ms // step * step - step)
        # Retain full native H1/D1 statistics. Other decision frames are not requested by this
        # H1 scenario and have explicitly short listed histories, rather than 2160 unused bars.
        count = 400 if frame is Timeframe.D1 else 2160 if frame is Timeframe.H1 else 2
        oldest = now_ms // step * step - count * step
        first = max(oldest, last - (int(query["limit"]) - 1) * step)
        rows = []
        for opened in range(first, last + step, step):
            sequence = opened // step
            price = Decimal(1000)
            close = price + Decimal((0, 1, -1, 2)[sequence % 4]) / 10
            opening = price + Decimal((0, 1, -1, 2)[(sequence - 1) % 4]) / 10
            rows.append(
                [
                    opened,
                    str(opening),
                    str(max(opening, close) + Decimal(".1")),
                    str(min(opening, close) - Decimal(".1")),
                    str(close),
                    "10000",
                    opened + step - 1,
                    "10000000",
                    100,
                    "5000",
                    "5000000",
                    "0",
                ]
            )
        return response(rows)

    async def aclose(self) -> None:
        self.closed = True


class MeasuredScenarioInputs(HubRiskInputs):
    """Explicit fresh observed market facts; actual bars/specs/account and Stage A are retained."""

    public_data_gaps = ()

    def __init__(self, runtime: VirtualAccountRuntime, hub: MarketHub, clock: Clock) -> None:
        super().__init__(runtime, hub, clock)
        self.quoted_keys: list[InstrumentKey] = []

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        self.quoted_keys.append(key)
        observed = super().quote(key)
        if observed is None:
            return None
        now = self.now()
        snapshot = self.hub.view.symbol(key.symbol)
        assert snapshot is not None
        quality = symbol_verdict(snapshot.record, global_verdict=make_global())
        return replace(
            observed,
            last_price=Decimal(1000),
            last_price_as_of_utc_ns=now,
            quality=SymbolQuality.of(quality, venue=key.segment, as_of_utc_ns=now),
            volume=VolumeSample(quote_volume_24h=Decimal(1000000000), as_of_utc_ns=now),
        )

    def funding(self, key: InstrumentKey) -> FundingSample:
        return FundingSample(
            symbol=key.symbol,
            venue=key.segment,
            predicted_rate=Decimal("0.0001"),
            last_rate=Decimal("0.0002"),
            as_of_utc_ns=self.now(),
        )

    @overload
    def operating(self) -> OperatingFacts: ...

    @overload
    def operating(self, venue: VenueId) -> VenueOperatingFacts: ...

    def operating(self, venue: VenueId | None = None) -> OperatingFacts | VenueOperatingFacts:
        if venue is None:
            return (
                super()
                .operating()
                .model_copy(update={"ai_available": True, "malformed_ai_response": False})
            )
        return (
            super()
            .operating(venue)
            .model_copy(
                update={
                    "exchange_degraded": False,
                    "exchange_inconsistent": False,
                    "withdrawal_permission_detected": False,
                }
            )
        )

    def global_quality(self) -> GlobalQuality:
        return GlobalQuality.of(make_global(), as_of_utc_ns=self.now())


@dataclass
class ScenarioRiskWiring(OfflineLimitsWiring):
    """Run the real R12 wiring with controlled public resources, recording original objects."""

    measured: bool = True
    catalog_conflicts: int = 0
    missing_risk_symbol: bool = False
    optional_failure: str | None = None
    failure_status: int = 503
    nontrading_symbol: bool = False
    invalidate_clock_after_schedule: bool = False
    fail_clock_after_invalidation: bool = False
    clock_invalidated: bool = False
    clock_was_unavailable_after_invalidation: bool = False
    opened: int = 0
    http: PublicScenarioHttp | None = None
    streams: FakeStreamTransport | None = None
    runtime: VirtualAccountRuntime | None = None
    hub: MarketHub | None = None
    projections: HubRiskInputs | None = None
    results: list[CheckResult] = field(default_factory=list)
    depth_emissions: list[tuple[str, str, str, int, int]] = field(default_factory=list)
    catalog_interleavings: list[bool] = field(default_factory=list)
    catalog_publications: list[dict[str, object]] = field(default_factory=list)
    catalog_window: dict[str, object] = field(default_factory=dict)

    @asynccontextmanager
    async def catalog_contract(
        self,
    ) -> AsyncIterator[tuple[CheckResources, VirtualAccountRuntime, HubRiskInputs]]:
        """Prepare the native graph without running the command's readiness loop.

        Two real ordinary listings prepare the normal host universe before the unit-test
        retry window starts. No risk listing, spec, clock sample or verdict is donated.
        The hub is constructed and bound, but no background readiness jobs are started.
        """
        async with self.resources() as resources:
            runtime = await build_virtual_account_runtime(
                bootstrap=resources.bootstrap,
                rows=(),
                transport=resources.http,
                clock=resources.clock,
                budgets=resources.budgets,
                book=RiskBook.PAPER,
            )
            bundle = runtime.clock_bundle
            source = build_binance_market_source(bundle)
            pool = resources.budgets[HostKind.FUTURES]
            hub = MarketHub(
                HubParts(
                    transport=resources.streams,
                    catalog=BinanceStreamCatalog(),
                    decoder=BinanceStreamDecoder(),
                    rest=bundle.metered_rest,
                    clock_service=bundle.service,
                    source_writer=source.writer,
                    clock=resources.clock,
                    waiter=resources.waiter,
                    jitter=resources.jitter,
                    rate_sink=BudgetRateSink(pool),
                    rest_pool=rest_pool_probe(pool, resources.clock),
                ),
                HubConfig(
                    settings=resources.market.settings,
                    policy=resources.market.policy,
                    origins=resources.stream_origins,
                    history=resources.market.history,
                ),
            )
            source.bind(hub)
            inputs = self.inputs(runtime, hub, resources.clock)
            try:
                await bundle.market.fetch_listing(ContractVenue.USD_M)
                await bundle.market.fetch_listing(ContractVenue.COIN_M)
                assert self.http is not None
                assert self.http.catalog_reads == 2
                yield resources, runtime, inputs
            finally:
                await hub.stop()

    def observe_catalog_bootstrap(self, original: RiskListingBootstrap) -> RiskListingBootstrap:
        """Observe the exact native helper inputs/results without changing its deadline or calls."""

        async def observed(
            keys: set[InstrumentKey],
            deadline: int,
            resources: CheckResources,
            runtime: VirtualAccountRuntime,
            inputs: HubRiskInputs,
        ) -> None:
            assert self.http is not None
            repository = runtime.clock_bundle.repository
            before = repository._capture_root()
            self.catalog_window = {
                "deadline_ns": deadline,
                "started_mono_ns": resources.clock.monotonic_ns(),
                "root_before": id(before),
            }
            self.http.catalog_deadline_ns = deadline
            try:
                await original(keys, deadline, resources, runtime, inputs)
            finally:
                self.catalog_window["finished_mono_ns"] = resources.clock.monotonic_ns()
                self.catalog_window["root_after"] = id(repository._capture_root())
                owned = OwnedInstruments(repository.market_source())
                self.catalog_window["owned_rows_after"] = {
                    f"{key.segment.value}:{key.symbol}": owned.instrument(key) is not None
                    for key in sorted(keys)
                }
                self.http.catalog_deadline_ns = None

        return observed

    def invalidate_clock_once(self) -> None:
        if self.clock_invalidated or self.projections is None:
            return
        assert self.runtime is not None
        assert self.http is not None
        # The supported native clock and its facts retain their original identity and ages.
        self.runtime.clock_bundle.repository.clock_source().invalidate()
        self.clock_invalidated = True
        self.http.clock_invalidated = True
        self.clock_was_unavailable_after_invalidation = (
            self.projections.owned_clock.now_utc_ns() is None
        )

    async def pump(self, clock: Clock, streams: FakeStreamTransport) -> None:
        """Exchange-shaped frames cross the original stream decoder/state/book producers."""
        while True:
            # One exchange sequence per product, shared by every physical subscription alias.
            # HTTP snapshots read this same committed exchange sequence.
            pulse: dict[str, tuple[int, int]] = {}
            now_ms = clock.now_utc_ns() // NS_PER_MS
            for session in streams.live_sessions:
                peer = session.peer
                inverse = peer.endpoint.target.url.startswith(ORIGINS[StreamHost.DSTREAM])
                symbols = ("BTCUSD_PERP",) if inverse else ("BTCUSDT", "ETHUSDT")
                for stream in tuple(peer.subscriptions):
                    selected = (
                        symbols
                        if stream.startswith("!")
                        else tuple(
                            symbol
                            for symbol in symbols
                            if stream.lower().startswith(symbol.lower())
                        )
                    )
                    for symbol in selected:
                        assert self.http is not None
                        update = self.http.depth_ids.get(symbol, 1)
                        if "bookTicker" in stream:
                            data: object = {
                                "e": "bookTicker",
                                "u": update,
                                "s": symbol,
                                "b": "999.9",
                                "B": "10000",
                                "a": "1000.1",
                                "A": "10000",
                                "T": now_ms,
                                "E": now_ms,
                            }
                        elif "markPrice" in stream:
                            row = {
                                "e": "markPriceUpdate",
                                "E": now_ms,
                                "s": symbol,
                                "p": "1000",
                                "i": "1000",
                                "r": "0.0001",
                                "T": now_ms + 28_800_000,
                            }
                            data = [row] if stream.startswith("!") else row
                        elif "depth" in stream:
                            if symbol not in pulse:
                                pulse[symbol] = (update, update + 1)
                                self.http.depth_ids[symbol] = update + 1
                            previous, update = pulse[symbol]
                            data = {
                                "e": "depthUpdate",
                                "E": now_ms,
                                "T": now_ms,
                                "s": symbol,
                                "U": update,
                                "u": update,
                                "pu": previous,
                                "b": [["999.9", "10000"]],
                                "a": [["1000.1", "10000"]],
                            }
                            self.depth_emissions.append(
                                (peer.endpoint.target.url, stream, symbol, previous, update)
                            )
                        else:
                            continue
                        peer.push_text(json.dumps({"stream": stream, "data": data}))
            await asyncio.sleep(0.5)

    @asynccontextmanager
    async def resources(self) -> AsyncIterator[CheckResources]:
        self.opened += 1
        clock = SystemClock()
        self.http = PublicScenarioHttp(
            clock,
            missing_risk_symbol=self.missing_risk_symbol,
            optional_failure=self.optional_failure,
            failure_status=self.failure_status,
            nontrading_symbol=self.nontrading_symbol,
            fail_clock_after_invalidation=self.fail_clock_after_invalidation,
        )
        catalog_open: asyncio.Queue[asyncio.Event] = asyncio.Queue()

        async def catalog_boundary() -> None:
            # Initial USD-M and COIN-M listings precede the final risk-filter catalog read.
            # An optional adverse control holds actual risk-filter reads across a genuine
            # native clock publication; its stale association must remain refused.
            assert self.http is not None
            if 2 < self.http.catalog_reads <= 2 + self.catalog_conflicts:
                released = asyncio.Event()
                catalog_open.put_nowait(released)
                await released.wait()

        async def interleave_catalog() -> None:
            while True:
                released = await catalog_open.get()
                assert self.runtime is not None
                repository = self.runtime.clock_bundle.repository
                before = repository._capture_root()
                started = clock.monotonic_ns()
                await self.runtime.clock_bundle.service.refresh_once()
                after = repository._capture_root()
                self.catalog_interleavings.append(after is not before)
                self.catalog_publications.append(
                    {
                        "started_mono_ns": started,
                        "finished_mono_ns": clock.monotonic_ns(),
                        "root_before": id(before),
                        "root_after": id(after),
                    }
                )
                released.set()

        catalog_task = None
        if self.catalog_conflicts:
            self.http.catalog_boundary = catalog_boundary
            catalog_task = asyncio.create_task(interleave_catalog())
        self.streams = FakeStreamTransport(clock)
        for key in ALL_KEYS:
            self.streams.endpoint(target_of(key)).silent_accept()
        read = BinanceReadSettings(
            futures_origin="https://risk-offline.example.invalid",
            coin_m_origin="https://risk-coin-offline.example.invalid",
        )

        if self.invalidate_clock_after_schedule:
            self.http.schedule_boundary = self.invalidate_clock_once
        resources = CheckResources(
            bootstrap=valid_bootstrap(),
            http=self.http,
            streams=self.streams,
            clock=clock,
            budgets=default_budgets(read, clock),
            market=MarketConfig(
                settings=make_settings(),
                policy=make_policy(),
                history=make_history_settings(min_days=90),
                clock_policy=read.clock_policy,
            ),
            waiter=AsyncioWaiter(clock),
            jitter=FixedJitter(),
            stream_origins=ORIGINS,
        )
        pump = asyncio.create_task(self.pump(clock, self.streams))
        try:
            yield resources
        finally:
            pump.cancel()
            with suppress(asyncio.CancelledError):
                await pump
            if catalog_task is not None:
                catalog_task.cancel()
                with suppress(asyncio.CancelledError):
                    await catalog_task
            try:
                await self.streams.aclose()
            finally:
                await self.http.aclose()

    def inputs(self, runtime: VirtualAccountRuntime, hub: MarketHub, clock: Clock) -> HubRiskInputs:
        self.runtime, self.hub = runtime, hub
        cls = MeasuredScenarioInputs if self.measured else HubRiskInputs
        self.projections = cls(runtime, hub, clock)
        return self.projections

    async def check(self, request: CheckRequest) -> CheckResult:
        result = await R12CheckWiring(self.resources, self.inputs).check(request)
        self.results.append(result)
        return result


def scenario_intent(filename: str = "intent_btc_long.json") -> TradeIntent:
    raw: dict[str, Any] = json.loads((DATA / filename).read_text(encoding="utf-8"))
    raw["created_utc_ns"] = SystemClock().now_utc_ns()
    return parse_intent_json(json.dumps(raw))


def run_risk_check(wiring: ScenarioRiskWiring, args: Sequence[str]) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = run_risk(StreamConsole(out=StreamSink(stdout), err=StreamSink(stderr)), wiring, args)
    return code, stdout.getvalue(), stderr.getvalue()
