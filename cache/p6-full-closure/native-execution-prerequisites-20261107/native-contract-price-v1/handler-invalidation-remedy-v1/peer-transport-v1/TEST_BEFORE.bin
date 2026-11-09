"""Original native raw1m PRICE lineage; no entry, healthy market or fill grant.

Only the external HTTP/WS peer supplies scripted DATA. GR1, native Clock,
Source, decoder, reception, handler, producer, original CAS and lifecycle are real.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.marketdata.support import run_async
from tests.unit.scaffold.test_hypothesis import SEEDED_RUN_TIMEOUT_S, run_bounded
from tests.unit.service.test_native_paper_initial_state import (
    actual_initial_case,
    initial_inputs,
    physical_census,
)
from trader.adapters.paper.market import PaperMarket
from trader.admin.ctl import market_source as original_market_source
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import _NATIVE_PAPER_MARKET_WRAPPERS
from trader.config.keys import DATA_MAX_AGE_MARK_MS
from trader.marketdata.candle_store import (
    _CONTRACT_CANDLE_ROLES,
    M1_CAPACITY,
    CandleStore,
)
from trader.risk.market_source import _market_blocked
from trader.sys.service.paper_contract_prices import (
    NativePaperContractPrices,
    PaperContractPriceUnavailableError,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlineBar
from trader_domain.market_source import (
    MarketSeriesSource,
    OwnedContractPrice,
    OwnedSeries,
    _SourceFamily,
)
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader_domain.paper_ports import PaperContractPrint

__all__ = ["initial_inputs"]
BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
KLINE = "btcusdt@kline_1m"
MINUTE_MS = Timeframe.M1.milliseconds
FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_DONATIONS: list[bool] = []


def _donated_method(*_args: object, **_kwargs: object) -> object:
    _DONATIONS.append(True)
    raise AssertionError("donated method executed")


def _closed_reader_controls(
    source: BinanceMarketSource,
    prices: NativePaperContractPrices,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = prices.latest(BTC)
    assert original is not None
    actual_bundle = vars(source)["_bundle"]
    _DONATIONS.clear()

    def donated_property(_source: BinanceMarketSource) -> object:
        _DONATIONS.append(True)
        return actual_bundle

    with monkeypatch.context() as changed:
        changed.setattr(BinanceMarketSource, "_bundle", property(donated_property), raising=False)
        with pytest.raises(ValueError, match=r"^PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED$"):
            prices.latest(BTC)
    assert _DONATIONS == []
    assert prices.latest(BTC) == original
    root = source._controller._capture()
    assert root.market is not None
    actual_price = root.market.observations.series[BTC, Timeframe.M1].contract_price
    assert actual_price is not None

    def donated_series_field(_series: OwnedSeries) -> OwnedContractPrice:
        _DONATIONS.append(True)
        return actual_price

    with monkeypatch.context() as changed:
        changed.setattr(OwnedSeries, "contract_price", property(donated_series_field))
        with pytest.raises(
            PaperContractPriceUnavailableError,
            match=r"^PAPER_CONTRACT_ORIGINAL_SERIES_REQUIRED$",
        ):
            prices.latest(BTC)
    assert _DONATIONS == []
    assert prices.latest(BTC) == original
    operation = vars(BinanceMarketSource)["_series"]
    code = operation.__code__
    assert not code.co_freevars
    assert not _donated_method.__code__.co_freevars
    try:
        operation.__code__ = _donated_method.__code__
        with pytest.raises(ValueError, match=r"^PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED$"):
            prices.latest(BTC)
    finally:
        operation.__code__ = code
    assert _DONATIONS == []
    assert prices.latest(BTC) == original
    for name, original_wrapper in _NATIVE_PAPER_MARKET_WRAPPERS:
        namespace = original_wrapper.__globals__
        try:
            namespace[name] = _donated_method
            with pytest.raises(
                PaperContractPriceUnavailableError,
                match=r"^PAPER_CONTRACT_ORIGINAL_CLOCK_BINDING_REQUIRED$",
            ):
                prices.latest(BTC)
        finally:
            namespace[name] = original_wrapper
        assert _DONATIONS == []
        assert prices.latest(BTC) == original
    _admin_alias_controls(prices, monkeypatch)


def _admin_alias_controls(
    prices: NativePaperContractPrices, monkeypatch: pytest.MonkeyPatch
) -> None:
    actual = prices.latest(BTC)
    assert actual is not None
    for alias in ("is_native_paper_market_bundle", "native_paper_market_bundle_values"):
        original: Callable[[object], object] = vars(original_market_source)[alias]

        def donated(value: object, prior: Callable[[object], object] = original) -> object:
            _DONATIONS.append(True)
            return prior(value)

        with monkeypatch.context() as changed:
            changed.setattr(original_market_source, alias, donated)
            with pytest.raises(ValueError, match=r"^PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED$"):
                prices.latest(BTC)
        assert _DONATIONS == []
        assert prices.latest(BTC) == actual


@dataclass
class _PeerPrice:
    mode: str = "quiet"
    price: str = "82786.2500"
    frozen_event_ms: int | None = None
    sent_event_ms: int | None = None

    def frame(self, now_ms: int) -> str | None:
        if self.mode == "quiet":
            return None
        closed = self.mode == "closed"
        opened = now_ms // MINUTE_MS * MINUTE_MS - (MINUTE_MS if closed else 0)
        event_ms = now_ms if self.frozen_event_ms is None else self.frozen_event_ms
        self.sent_event_ms = event_ms
        return json.dumps(
            {
                "stream": KLINE,
                "data": {
                    "e": "kline",
                    "E": event_ms,
                    "s": BTC.symbol,
                    "k": {
                        "t": opened,
                        "T": opened + MINUTE_MS - 1,
                        "s": BTC.symbol,
                        "i": "1m",
                        "o": "82780.00",
                        "h": "82800.00",
                        "l": "82700.00",
                        "c": self.price,
                        "v": "1.000",
                        "q": self.price,
                        "n": 1,
                        "V": "0.500",
                        "Q": "41393.1250",
                        "x": closed,
                    },
                },
            }
        )


@contextmanager
def _original_scalar_returns(
    source: BinanceMarketSource, prices: NativePaperContractPrices
) -> Iterator[list[tuple[PaperContractPrint | None, object, object]]]:
    """Observe the original completed stage; no callbacks or product guards replaced."""
    original = _CONTRACT_CANDLE_ROLES[0][0]
    code = original.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    unused = [index for index, owner in enumerate(before) if owner is None]
    assert unused
    tool = unused[0]
    ingest = source._hub_required()._supervisor._shared.ingest
    rows: list[tuple[PaperContractPrint | None, object, object]] = []
    started: list[tuple[bool, object]] = []
    overflow: list[bool] = []

    def start(actual: CodeType, _offset: int) -> None:
        assert actual is code
        active = ingest._native_contract_reception is not None
        root = source._controller._capture()
        series = (
            None
            if root.market is None
            else root.market.observations.series.get((BTC, Timeframe.M1))
        )
        started.append((active, None if series is None else series.closed))

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        assert actual is code
        active, held = started.pop()
        if not active:
            return
        if len(rows) >= 256:
            overflow.append(True)
            return
        root = source._controller._capture()
        series = (
            None
            if root.market is None
            else root.market.observations.series.get((BTC, Timeframe.M1))
        )
        rows.append((prices.latest(BTC), held, None if series is None else series.closed))

    monitor.use_tool_id(tool, "native-contract-price-original-stage")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, start) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield rows
        assert not overflow, "bounded stage observation overflow means UNKNOWN"
        assert not started, "unreturned original stage is not positive publication evidence"
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert original.__code__ is code
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def _history(now_ms: int) -> tuple[Candle, ...]:
    """Explicit closed historical DATA, actual native1m maximum capacity; no live receipt."""
    last = now_ms // MINUTE_MS * MINUTE_MS - 2 * MINUTE_MS
    return tuple(
        Candle.from_bar(
            symbol=BTC.symbol,
            timeframe=Timeframe.M1,
            kind=CandleKind.TRADE,
            source=CandleSource.REST,
            closed=True,
            bar=KlineBar(
                open_time_ms=opened,
                close_time_ms=opened + MINUTE_MS - 1,
                open=Decimal(82780),
                high=Decimal(82800),
                low=Decimal(82700),
                close=Decimal("82785.50"),
                volume=Decimal(1),
                quote_volume=Decimal("82785.50"),
                trades=1,
                taker_buy_volume=Decimal("0.5"),
                taker_buy_quote_volume=Decimal("41392.75"),
            ),
        )
        for opened in range(last - (M1_CAPACITY - 1) * MINUTE_MS, last + 1, MINUTE_MS)
    )


async def _fresh(
    clock: SystemClock, prices: NativePaperContractPrices, after: int = -1
) -> PaperContractPrint:
    deadline = clock.monotonic_ns() + FUNCTIONAL_NS
    while clock.monotonic_ns() < deadline:
        value = prices.latest(BTC)
        if value is not None and value.event_ms > after:
            return value
        await asyncio.sleep(0.02)
    raise AssertionError("genuine original raw1m publication did not arrive")


def test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage(  # noqa: PLR0915 -- One genuine native lifecycle preserves same-owner before/after custody witnesses.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One genuine native lifecycle shares setup, before/after witnesses and physical retirement.
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before_financial = await case.paper.native_flat_history()
            before_physical = await physical_census(case)
            peer = _PeerPrice()
            original_peer = exchange_peer.synthetic_frame

            def external_frame(name: str, now_ms: int, counter: int) -> str | None:
                if name == KLINE:
                    return peer.frame(now_ms)
                return original_peer(name, now_ms, counter)

            with monkeypatch.context() as external:
                external.setattr(exchange_peer, "synthetic_frame", external_frame)
                case.peer_quiet[0] = False
                case.peer_emitting[0] = True
                async with case.wiring.paper_runtime(case.clock) as runtime:
                    source = runtime.hub._store._source_operations._sink
                    assert type(source) is BinanceMarketSource
                    assert source._bundle is case.clock
                    await case.clock.market.fetch_instrument_risk(ContractVenue.USD_M)
                    await runtime.hub.start()
                    listing_deadline = runtime.clock.monotonic_ns() + FUNCTIONAL_NS
                    while runtime.hub.view.symbol(BTC.symbol) is None:
                        assert runtime.clock.monotonic_ns() < listing_deadline
                        await asyncio.sleep(0.02)
                    watched = runtime.hub.watch((BTC.symbol,))
                    assert BTC.symbol in (*watched.added, *watched.already)
                    assert not watched.unknown
                    assert not watched.not_trading
                    assert not watched.over_limit
                    candles = runtime.hub._candle_store
                    assert type(candles) is CandleStore
                    assert candles.venue_of(BTC.symbol) is ContractVenue.USD_M
                    clock = runtime.clock
                    assert type(clock) is SystemClock
                    prices = NativePaperContractPrices(source, clock_bundle=case.clock)
                    try:
                        prices.require_source(source, clock_bundle=case.clock)
                        assert prices.latest(BTC) is None
                        candles.add_history(
                            BTC.symbol, Timeframe.M1, _history(clock.now_utc_ns() // NS_PER_MS)
                        )
                        # A real registered history operation is never a live price receipt.
                        assert prices.latest(BTC) is None
                        with _original_scalar_returns(source, prices) as observed:
                            peer.mode = "closed"
                            closed = await _fresh(clock, prices)
                            assert closed.price.as_tuple() == Decimal(peer.price).as_tuple()
                            peer.mode = "forming"
                            forming = await _fresh(clock, prices, closed.event_ms)
                            assert forming.price.as_tuple() == Decimal(peer.price).as_tuple()
                            assert forming.received_mono_ns > closed.received_mono_ns
                            current_market = source._controller._capture().market
                            assert current_market is not None
                            row = current_market.observations.series[BTC, Timeframe.M1]
                            assert row.contract_price is not None
                            assert not row.contract_price.closed
                            assert len(row.closed) == M1_CAPACITY
                            assert all(bar.closed for bar in row.closed)
                            assert any(
                                value is not None and before is after
                                for value, before, after in observed
                            )
                        peer.mode = "quiet"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        original = prices.latest(BTC)
                        assert original is not None
                        root = source._controller._capture()
                        assert root.market is not None
                        owned = root.market.observations.series[BTC, Timeframe.M1]
                        actual = owned.contract_price
                        assert type(actual) is OwnedContractPrice
                        assert actual.event_ms == original.event_ms
                        assert actual.received_mono_ns == original.received_mono_ns
                        assert actual.connection is not None
                        assert actual.generation is not None
                        assert actual.frame_sequence is not None
                        _closed_reader_controls(source, prices, monkeypatch)
                        with pytest.raises(
                            PaperContractPriceUnavailableError,
                            match=r"^PAPER_CONTRACT_EXPECTED_SOURCE_REQUIRED$",
                        ):
                            prices.require_source(case.public_source, clock_bundle=case.clock)
                        with pytest.raises(
                            PaperContractPriceUnavailableError,
                            match=r"^PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED$",
                        ):
                            NativePaperContractPrices(case.public_source, clock_bundle=case.clock)
                        with pytest.raises(
                            RuntimeError, match=r"^PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED$"
                        ):
                            NativePaperContractPrices(source, clock_bundle=copy.copy(case.clock))
                        for offered in (
                            copy.copy(prices),
                            object.__new__(NativePaperContractPrices),
                        ):
                            with pytest.raises(
                                PaperContractPriceUnavailableError,
                                match="PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED",
                            ):
                                offered.latest(BTC)
                        retained_origin = object.__getattribute__(prices, "_origin")
                        try:
                            object.__delattr__(prices, "_origin")
                            with pytest.raises(
                                PaperContractPriceUnavailableError,
                                match=r"^PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED$",
                            ):
                                prices.latest(BTC)
                        finally:
                            object.__setattr__(prices, "_origin", retained_origin)
                        assert prices.latest(BTC) == original
                        # Equal DATA and counter mutation cannot replace actual CAS issuance.
                        try:
                            object.__setattr__(owned, "contract_price", replace(actual))
                            assert prices.latest(BTC) is None
                        finally:
                            object.__setattr__(owned, "contract_price", actual)
                        assert prices.latest(BTC) == original
                        sequence = actual.frame_sequence
                        try:
                            object.__setattr__(actual, "frame_sequence", sequence + 1)
                            assert prices.latest(BTC) is None
                        finally:
                            object.__setattr__(actual, "frame_sequence", sequence)
                        assert prices.latest(BTC) == original
                        # Same raw E cannot turn a later reception into a renewed print.
                        peer.frozen_event_ms = original.event_ms
                        peer.mode = "forming"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        peer.mode = "quiet"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        duplicate = prices.latest(BTC)
                        assert (
                            duplicate is None
                            or duplicate.received_mono_ns == original.received_mono_ns
                        )
                        peer.frozen_event_ms = None
                        peer.mode = "forming"
                        original = await _fresh(clock, prices, original.event_ms)
                        peer.mode = "quiet"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        # Valid-looking event/Receipt DATA outside actual ingress grants nothing.
                        raw = candles._symbols[BTC.symbol].frames[Timeframe.M1].contract_price
                        assert raw is not None
                        naked_event = replace(raw[1], event_ms=original.event_ms + 1)
                        naked_receipt = replace(
                            raw[2], mono_ns=clock.monotonic_ns(), utc_ns=clock.now_utc_ns()
                        )
                        assert (
                            runtime.hub._supervisor._shared.ingest._native_contract_reception
                            is None
                        )
                        candles.on_kline(naked_event, naked_receipt)
                        assert prices.latest(BTC) is None
                        peer.mode = "forming"
                        original = await _fresh(clock, prices, naked_event.event_ms)
                        peer.mode = "quiet"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        # Handler ABA does not resurrect the older native print.
                        handler = runtime.hub._owned_kline_handler
                        before_direct_change = prices.latest(BTC)
                        assert before_direct_change is not None
                        try:
                            runtime.hub._store._kline_handler = None
                            with pytest.raises(
                                ValueError, match=r"^PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED$"
                            ):
                                prices.latest(BTC)
                        finally:
                            runtime.hub._store._kline_handler = handler
                        assert prices.latest(BTC) == before_direct_change
                        runtime.hub.set_kline_handler(None)
                        missing_market = source._controller._capture().market
                        assert missing_market is not None
                        assert (
                            missing_market.observations.series_source
                            is MarketSeriesSource.DIAGNOSTIC_ONLY
                        )
                        assert prices.latest(BTC) is None
                        runtime.hub.set_kline_handler(handler)
                        restored_market = source._controller._capture().market
                        assert restored_market is not None
                        assert (
                            restored_market.observations.series_source is MarketSeriesSource.NATIVE
                        )
                        assert prices.latest(BTC) is None
                        try:
                            runtime.hub._store._kline_handler = None
                            with pytest.raises(
                                ValueError, match=r"^PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED$"
                            ):
                                prices.latest(BTC)
                        finally:
                            runtime.hub._store._kline_handler = handler
                        assert prices.latest(BTC) is None
                        peer.mode = "forming"
                        recovered = await _fresh(clock, prices, original.event_ms)
                        peer.mode = "quiet"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        assert recovered.received_mono_ns > original.received_mono_ns
                        # Original PaperMarket owns age/future refusal, with the actual native view.
                        saved = before_financial.latest[0]
                        assert saved is not None
                        prior = next(
                            row for row in saved.transition.state.engines if row.profile.key == BTC
                        )
                        market_reader = PaperMarket(
                            runtime.hub.view, clock, runtime.exchange_time, prices
                        )
                        maximum_age = initial_inputs[2].get(DATA_MAX_AGE_MARK_MS) * NS_PER_MS
                        assert maximum_age == 4_000_000_000
                        await asyncio.sleep(
                            maximum_age / 1_000_000_000 + exchange_peer.PUSH_EVERY_S
                        )
                        aged = prices.latest(BTC)
                        assert aged is not None
                        assert aged.received_mono_ns == recovered.received_mono_ns
                        with pytest.raises(
                            ValueError,
                            match=(
                                r"^market publication is stale or "
                                r"from another monotonic chronology$"
                            ),
                        ):
                            market_reader.observation(
                                prior.profile,
                                prior,
                                market_reader.capture_clock(),
                                max_age_ns=maximum_age,
                            )
                        peer.frozen_event_ms = clock.now_utc_ns() // NS_PER_MS + 60_000
                        peer.mode = "forming"
                        future = await _fresh(clock, prices, recovered.event_ms)
                        peer.mode = "quiet"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        assert future.event_ms * NS_PER_MS > clock.now_utc_ns()
                        with pytest.raises(ValueError, match=r"^future native market event$"):
                            market_reader.observation(
                                prior.profile,
                                prior,
                                market_reader.capture_clock(),
                                max_age_ns=maximum_age,
                            )
                        # Reset the actual lineage through its original history invalidation.
                        candles.request_recheck((BTC.symbol,))
                        peer.frozen_event_ms = None
                        peer.mode = "forming"
                        recovered = await _fresh(clock, prices)
                        peer.mode = "quiet"
                        await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                        # Fresh PRICE repairs only its key; history stays closed for recheck.
                        candles.request_recheck((BTC.symbol,))
                        assert prices.latest(BTC) is None
                        peer.mode = "forming"
                        refreshed = await _fresh(clock, prices, recovered.event_ms)
                        market = source._controller._capture().market
                        assert market is not None
                        assert _market_blocked(market, _SourceFamily.SERIES, (BTC.symbol, "1m"))
                        assert not _market_blocked(
                            market, _SourceFamily.SERIES, (BTC.symbol, "CONTRACT_PRICE")
                        )
                        assert refreshed.received_mono_ns > recovered.received_mono_ns
                        assert prices.latest(InstrumentKey(ContractVenue.USD_M, "ETHUSDT")) is None
                        assert candles.untrack(BTC.symbol)
                        assert prices.latest(BTC) is None
                        assert (
                            await case.paper.native_flat_history()
                        ).financial == before_financial.financial
                        assert (await physical_census(case))[1:] == before_physical[1:]
                    finally:
                        peer.mode = "quiet"
                        prices.close()
                    with pytest.raises(
                        PaperContractPriceUnavailableError,
                        match=r"^PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED$",
                    ):
                        prices.latest(BTC)
                    with pytest.raises(
                        PaperContractPriceUnavailableError,
                        match=r"^PAPER_CONTRACT_ORIGINAL_CONSTRUCTION_REQUIRED$",
                    ):
                        NativePaperContractPrices.__init__(prices, source, clock_bundle=case.clock)
            case.peer_quiet[0] = False
            case.peer_emitting[0] = True

    run_async(scenario())


_PREIMPORT_CLOCK_CONTROL = r"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
from trader.admin.ctl import paper_clock_binding as binding
from trader.admin.ctl.market_source import BinanceMarketSource

mode = sys.argv[2]
calls = []
def donated(*args, **kwargs):
    calls.append(True)
    raise AssertionError("donated private clock wrapper executed")

assert "trader.sys.service.paper_contract_prices" not in sys.modules
if mode == "shared_code":
    target = binding._NATIVE_PAPER_MARKET_SHARED_CURRENT
    previous = target.__code__
    def make_donor():
        namespace = originals = None
        def replacement():
            if namespace is originals:
                calls.append(True)
            raise AssertionError("donated shared current executed")
        return replacement
    replacement = make_donor()
    assert previous.co_freevars == replacement.__code__.co_freevars
    target.__code__ = replacement.__code__
    def restore():
        target.__code__ = previous
elif mode == "shared_cell":
    target = binding._NATIVE_PAPER_MARKET_SHARED_CURRENT
    cell = target.__closure__[target.__code__.co_freevars.index("namespace")]
    previous = cell.cell_contents
    cell.cell_contents = {}
    def restore():
        cell.cell_contents = previous
else:
    previous = vars(binding)[mode]
    setattr(binding, mode, donated)
    def restore():
        setattr(binding, mode, previous)

try:
    from trader.sys.service.paper_contract_prices import (
        NativePaperContractPrices, PaperContractPriceUnavailableError
    )
    shell = object.__new__(BinanceMarketSource)
    try:
        NativePaperContractPrices(shell, clock_bundle=object())
    except PaperContractPriceUnavailableError as error:
        assert str(error) == "PAPER_CONTRACT_ORIGINAL_CLOCK_BINDING_REQUIRED"
    else:
        raise AssertionError("changed clock wrapper authenticated itself at first import")
    assert calls == []
finally:
    restore()

# Restore the original guard too: a genuine import never makes a Source shell valid.
try:
    NativePaperContractPrices(shell, clock_bundle=object())
except ValueError as error:
    assert str(error) == "PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED"
else:
    raise AssertionError("constructor-shaped Source was accepted")
assert calls == []
from trader.sys.service import paper_contract_prices as prices_module
from trader.sys.service.paper_clock import NativePaperClockBundle
try:
    prices_module._bundle_values(object.__new__(NativePaperClockBundle))
except RuntimeError as error:
    assert str(error) == "PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED"
else:
    raise AssertionError("the restored defining wrapper accepted an unissued native Clock")
assert calls == []
print("NATIVE_CONTRACT_PREIMPORT_REFUSED_DONOR_ZERO_AND_RESTORED")
"""


@pytest.mark.parametrize(
    "replacement",
    [
        "_original_is_native_paper_market_bundle",
        "_original_native_paper_market_bundle_values",
        "_original_native_paper_market_owned_reader",
        "shared_code",
        "shared_cell",
    ],
)
def test_defining_private_clock_operations_refuse_changes_before_first_price_import(
    replacement: str,
) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _PREIMPORT_CLOCK_CONTROL,
            str(root),
            replacement,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == [
        "NATIVE_CONTRACT_PREIMPORT_REFUSED_DONOR_ZERO_AND_RESTORED"
    ]


_PREIMPORT_ADMIN_ALIAS_CONTROL = r"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.service.test_native_paper_financial_source import actual_core
from tests.unit.service.test_native_paper_initial_state import actual_initial_case
from trader.admin.ctl import market_source as admin
from trader.store.migrate import paper_database_settings
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey

alias = sys.argv[3]
assert alias in ("is_native_paper_market_bundle", "native_paper_market_bundle_values")
directory = Path(sys.argv[2])
directory.mkdir()
calls = []

with loopback_rig() as rig, exchange_peer.LoopbackStreams() as streams:
    assert type(rig.clock) is SystemClock
    with actual_core(directory, rig.clock) as (settings, store, core):
        store.open_paper(paper_database_settings(
            Path(settings.bootstrap.paths.data_dir),
            busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ))
        with pytest.MonkeyPatch.context() as patch:
            async def scenario():
                async with actual_initial_case((rig, streams, settings, store), patch) as case:
                    async with case.wiring.paper_runtime(case.clock) as runtime:
                        source = runtime.hub._store._source_operations._sink
                        assert type(source) is admin.BinanceMarketSource
                        assert source._bundle is case.clock
                        assert "trader.sys.service.paper_contract_prices" not in sys.modules
                        original = vars(admin)[alias]
                        def donated(value):
                            calls.append(True)
                            return original(value)
                        setattr(admin, alias, donated)
                        try:
                            from trader.sys.service.paper_contract_prices import (
                                NativePaperContractPrices,
                            )
                            try:
                                NativePaperContractPrices(source, clock_bundle=case.clock)
                            except ValueError as error:
                                assert str(error) == "PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED"
                            else:
                                raise AssertionError(
                                    "an admin alias authenticated itself before first import"
                                )
                            assert calls == []
                        finally:
                            setattr(admin, alias, original)
                        # SAME actual GR1/Clock/Source graph, never a constructor-shaped shell.
                        healthy = NativePaperContractPrices(source, clock_bundle=case.clock)
                        try:
                            healthy.require_source(source, clock_bundle=case.clock)
                            key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
                            assert healthy.latest(key) is None
                            assert calls == []
                        finally:
                            healthy.close()
            asyncio.run(scenario())
assert calls == []
print("NATIVE_ADMIN_ALIAS_PREIMPORT_DONOR_ZERO_GENUINE_GRAPH_RESTORED")
"""


@pytest.mark.parametrize(
    "replacement", ["is_native_paper_market_bundle", "native_paper_market_bundle_values"]
)
def test_admin_clock_aliases_refuse_before_first_price_import_on_genuine_native_graph(
    tmp_path: Path, replacement: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _PREIMPORT_ADMIN_ALIAS_CONTROL,
            str(root),
            str(tmp_path / "child"),
            replacement,
        ],
        cwd=root,
        env=dict(os.environ),
        # Original shared whole-process bound covers real GR1 setup, not a price deadline.
        # Every original Writer/async observation call keeps its own functional 30s wait.
        timeout_s=SEEDED_RUN_TIMEOUT_S,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == [
        "NATIVE_ADMIN_ALIAS_PREIMPORT_DONOR_ZERO_GENUINE_GRAPH_RESTORED"
    ]
