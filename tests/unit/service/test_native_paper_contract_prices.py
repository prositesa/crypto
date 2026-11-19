"""Original native raw1m PRICE lineage; no entry, healthy market or fill grant.

Only the external HTTP/WS peer supplies scripted DATA. GR1, native Clock,
Source, decoder, reception, handler, producer, original CAS and lifecycle are real.
"""

from __future__ import annotations

import asyncio
import copy
import cProfile
import json
import os
import socket
import sys
import threading
import weakref
from asyncio import selector_events, transports
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from types import CodeType, FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.marketdata.candlekit import make_rig
from tests.unit.marketdata.support import run_async
from tests.unit.scaffold.test_hypothesis import SEEDED_RUN_TIMEOUT_S, run_bounded
from tests.unit.service.test_native_paper_initial_state import (
    actual_initial_case,
    initial_inputs,
    physical_census,
)
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.adapters.paper.market import PaperMarket
from trader.admin.ctl import market_source as original_market_source
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import _NATIVE_PAPER_MARKET_WRAPPERS
from trader.config.keys import DATA_MAX_AGE_MARK_MS
from trader.marketdata.candle_store import (
    _CONTRACT_CANDLE_READ,
    _CONTRACT_CANDLE_ROLES,
    M1_CAPACITY,
    CandleStore,
)
from trader.risk.market_source import _market_blocked
from trader.sys.service.paper_contract_prices import (
    NativePaperContractPrices,
    PaperContractPriceUnavailableError,
)
from trader_domain import market_source as domain_market_source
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
    from types import FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader_domain.paper_ports import PaperContractPrint

__all__ = ["initial_inputs"]
BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
KLINE = "btcusdt@kline_1m"
DEPTH = "btcusdt@depth@100ms"
BOOK_BASE = 10_000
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
        # The candle read authenticates the OwnedSeries field layout (data_layouts of the
        # original candle context, 633407e1c4) before the price owner reads the series.
        with pytest.raises(ValueError, match=r"^PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED$"):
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
        self.mode = "quiet"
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


def _protocol_metadata(value: object) -> dict[str, str]:
    """Protocol class words from the original transport, never an ownership join."""
    kind = type(vars(value).get("_protocol"))
    module, name = kind.__module__, kind.__qualname__
    if any(len(word) > 128 or "://" in word or "\n" in word for word in (module, name)):
        return {"module": "UNKNOWN", "class": "UNKNOWN"}
    return {"module": module, "class": name}


class _TransportWatch:
    """Two original stdlib Code events; all retained object links are weak."""

    def __init__(self) -> None:
        namespace = vars(selector_events)
        socket_kind = namespace.get("_SelectorSocketTransport")
        base_kind = namespace.get("_SelectorTransport")
        if type(socket_kind) is not type or type(base_kind) is not type:
            raise RuntimeError("TRANSPORT_DIAGNOSTIC_ORIGINAL_TYPES_UNAVAILABLE")
        initialized = vars(socket_kind).get("__init__")
        deallocated = vars(base_kind).get("__del__")
        if (
            type(initialized) is not FunctionType
            or type(deallocated) is not FunctionType
            or initialized.__globals__ is not namespace
            or deallocated.__globals__ is not namespace
        ):
            raise RuntimeError("TRANSPORT_DIAGNOSTIC_ORIGINAL_CODES_UNAVAILABLE")
        self.socket_kind = socket_kind
        self.init_code = initialized.__code__
        self.del_code = deallocated.__code__
        self.contexts: list[
            tuple[
                weakref.ReferenceType[object],
                tuple[tuple[str, str, int], ...],
                int,
                int | None,
                bool,
            ]
        ] = []
        self.rows: list[dict[str, object]] = []
        self.report: dict[str, object] | None = None
        self.overflow = False
        self.incomplete = False
        self.deallocations = 0
        self.retired = False
        self.observer_thread = threading.get_ident()
        self.lock = threading.Lock()
        self.loop_storage = vars(transports._FlowControlMixin)["_loop"]

    def state(self, value: object) -> dict[str, bool | int | None]:
        fields: dict[str, object] = vars(value)
        sock = fields.get("_sock")
        loop = self.loop_storage.__get__(value, type(value))
        loop_closed = None if loop is None else vars(loop).get("_closed")
        closing = fields.get("_closing")
        fd = socket.socket.fileno(sock) if type(sock) is socket.socket else None
        if type(closing) is not bool or (sock is not None and type(loop_closed) is not bool):
            self.incomplete = True
        return {
            "closing": closing if type(closing) is bool else None,
            "loop_closed": loop_closed if type(loop_closed) is bool else None,
            "loop_absent": loop is None,
            "socket_present": sock is not None,
            "server_accepted": fields.get("_server") is not None,
            "fd": fd,
        }

    def add_row(self, event: str, value: object, observed: dict[str, bool | int | None]) -> None:
        matches = [entry for entry in self.contexts if entry[0]() is value]
        linked = len(matches) == 1
        if not linked:
            self.incomplete = True
        if len(self.rows) >= 16:
            self.overflow = True
            return
        entry = matches[0] if linked else None
        self.rows.append(
            {
                "event": event,
                "state": observed,
                "original_transport_protocol": _protocol_metadata(value),
                "event_thread": threading.get_ident(),
                "allocation_linked": linked,
                "allocation_thread": None if entry is None else entry[2],
                "allocation_fd": None if entry is None else entry[3],
                "allocation_frames": []
                if entry is None
                else [
                    {"filename": filename, "function": function, "line": line}
                    for filename, function, line in entry[1]
                ],
            }
        )

    def initialized(self, code: CodeType, _offset: int, _result: object) -> None:
        original_frame = sys._getframe(1)
        frame: FrameType | None = original_frame
        value: object = None
        try:
            if code is not self.init_code or original_frame.f_code is not self.init_code:
                self.incomplete = True
                return
            value = original_frame.f_locals.get("self")
            if type(value) is not self.socket_kind:
                self.incomplete = True
                return
            frames: list[tuple[str, str, int]] = []
            while frame is not None and len(frames) < 12:
                filename = frame.f_code.co_filename.replace("\\", "/")
                function = frame.f_code.co_name
                if "://" in filename or len(filename) > 512 or len(function) > 128:
                    self.incomplete = True
                    break
                frames.append((filename, function, frame.f_lineno))
                frame = frame.f_back
            observed = self.state(value)
            entry = (
                weakref.ref(value),
                tuple(frames),
                threading.get_ident(),
                observed["fd"],
                observed["server_accepted"] is True,
            )
            with self.lock:
                if self.retired:
                    return
                if len(self.contexts) >= 128:
                    self.overflow = True
                else:
                    self.contexts.append(entry)
        finally:
            del frame, original_frame, value

    def deallocated(self, code: CodeType, _offset: int) -> None:
        frame = sys._getframe(1)
        value: object = None
        try:
            if code is not self.del_code or frame.f_code is not self.del_code:
                self.incomplete = True
                return
            value = frame.f_locals.get("self")
            if type(value) is not self.socket_kind:
                return
            observed = self.state(value)
            with self.lock:
                if self.retired:
                    return
                self.deallocations += 1
                # This is the original __del__ warning predicate, not closing=False.
                if observed["socket_present"]:
                    self.add_row("original_unclosed_deallocator", value, observed)
        finally:
            del frame, value

    def finish(self, *, restored: bool) -> dict[str, object]:
        open_loop_excluded = 0
        with self.lock:
            self.retired = True
            sites: dict[tuple[tuple[str, str, int], ...], int] = {}
            for _reference, frames, _thread, _fd, _server in self.contexts:
                if frames in sites:
                    sites[frames] += 1
                elif len(sites) < 8:
                    sites[frames] = 1
                else:
                    self.overflow = True
            for reference, _frames, thread, _fd, server_accepted in self.contexts:
                value = reference()
                if value is None:
                    continue
                observed = self.state(value)
                if observed["socket_present"]:
                    if observed["loop_closed"] is True:
                        self.add_row("postalive_closed_loop", value, observed)
                    elif observed["loop_closed"] is False:
                        if server_accepted and thread != self.observer_thread:
                            open_loop_excluded += 1
                        else:
                            self.add_row("postalive_open_nonpeer_loop", value, observed)
                    else:
                        self.incomplete = True
                del value
            report: dict[str, object] = {
                "grade": "UNKNOWN"
                if self.overflow or self.incomplete or not restored or not self.contexts
                else "METADATA_ONLY",
                "contexts": len(self.contexts),
                "unclosed_rows": self.rows.copy(),
                "deallocator_events": self.deallocations,
                "alive_open_loop_excluded": open_loop_excluded,
                "overflow": self.overflow,
                "incomplete": self.incomplete,
                "tools_restored": restored,
                "allocation_sites": [
                    {
                        "count": count,
                        "frames": [
                            {"filename": filename, "function": function, "line": line}
                            for filename, function, line in frames
                        ],
                    }
                    for frames, count in sites.items()
                ],
                "allocation_sites_limit": 8,
                "allocation_sites_are_not_unclosed_object_identity": True,
            }
            self.contexts.clear()
            self.rows.clear()
        return report


@contextmanager
def _transport_diagnostics(watch: _TransportWatch) -> Iterator[None]:
    """Observe original TCP lifetime without closing work or changing its exception."""
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    free = [index for index, owner in enumerate(before) if owner is None]
    if not free:
        raise RuntimeError("TRANSPORT_DIAGNOSTIC_TOOL_UNAVAILABLE")
    tool = free[0]
    monitor.use_tool_id(tool, "native-price-transport-metadata")
    monitor.register_callback(tool, monitor.events.PY_RETURN, watch.initialized)
    monitor.register_callback(tool, monitor.events.PY_START, watch.deallocated)
    monitor.set_local_events(tool, watch.init_code, monitor.events.PY_RETURN)
    monitor.set_local_events(tool, watch.del_code, monitor.events.PY_START)
    try:
        yield
    finally:
        monitor.set_local_events(tool, watch.init_code, 0)
        monitor.set_local_events(tool, watch.del_code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        restored = tuple(monitor.get_tool(index) for index in range(6)) == before
        watch.report = watch.finish(restored=restored)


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


def _depth_snapshot(now_ms: int) -> dict[str, object]:
    """Synthetic external DATA: full sides agree with the existing peer's ticker."""
    bids = [[str(Decimal("82784.30") - Decimal("0.10") * step), "2.000"] for step in range(100)]
    asks = [[str(Decimal("82784.40") + Decimal("0.10") * step), "2.000"] for step in range(100)]
    bids[0][1], asks[0][1] = "6.401", "5.654"
    return {"lastUpdateId": BOOK_BASE, "E": now_ms, "T": now_ms, "bids": bids, "asks": asks}


def _depth_frame(now_ms: int, counter: int) -> str:
    """Each peer's existing counter drives a contiguous, unchanged synthetic book."""
    sequence = BOOK_BASE + counter
    return json.dumps(
        {
            "stream": DEPTH,
            "data": {
                "e": "depthUpdate",
                "E": now_ms,
                "T": now_ms,
                "s": BTC.symbol,
                "ps": BTC.symbol,
                "U": sequence,
                "u": sequence,
                "pu": sequence - 1,
                "b": [],
                "a": [],
                "st": 1,
            },
        }
    )


def _align_peer_book_tops(frames: list[str], counters: dict[str, int]) -> list[str]:
    """Keep each external connection's ticker at its own emitted depth sequence."""
    if DEPTH not in counters:
        return frames
    aligned: list[str] = []
    for raw in frames:
        document = json.loads(raw)
        output = raw
        if document["stream"] == "!bookTicker":
            document["data"]["u"] = BOOK_BASE + counters[DEPTH]
            output = json.dumps(document)
        aligned.append(output)
    return aligned


def _book_wait_report(runtime: MarketRuntime, *, expected_origin: str) -> dict[str, object]:
    """Bounded original book counters; no market values or authority are inferred."""
    rest = runtime.rest
    if type(rest) is not BinanceMarketClient:
        return {"grade": "UNKNOWN_ORIGINAL_REST_TYPE"}
    sync = runtime.hub._sync
    counters = sync.counters
    names = (
        "depth_events",
        "depth_unwatched",
        "depth_venue_mismatches",
        "events_applied",
        "snapshots_requested",
        "snapshots_loaded",
        "snapshots_failed",
        "snapshots_stale",
        "builds_started",
        "builds_completed",
        "builds_failed",
        "attach_refused",
        "depth_frames_lost",
        "links_lost",
    )
    faults = dict(sorted(counters.snapshot_faults.items())[:8])
    reads = rest.diagnostics()
    rules = []
    for sample in reads.samples[:8]:
        rule = sample.rsplit("(", 1)[-1].removesuffix(")")
        if (
            rule.startswith("transport:")
            and len(rule) <= 100
            and all(
                character.isascii() and (character.isalpha() or character in "_:")
                for character in rule
            )
        ):
            rules.append(rule)
    client = rest._client
    loop = runtime.hub.health().loop_lag
    return {
        "grade": "COUNTER_METADATA_ONLY",
        "counters": {name: getattr(counters, name) for name in names},
        "snapshot_faults": faults,
        "snapshot_faults_truncated": len(counters.snapshot_faults) > 8,
        "closed_transport_rules": rules,
        "same_expected_futures_origin": client._settings.futures_origin == expected_origin,
        "request_deadlines_ms": {
            name: getattr(client._deadlines, name)
            for name in ("connect_ms", "write_ms", "read_ms", "total_ms")
        },
        "loop_lag": None if loop is None else {"samples": loop.n, "p99_ms": loop.p99},
        "books": [
            {
                "state": row.state.value,
                "building": row.building,
                "buffered": row.buffered_events,
                "last_update_id": row.last_update_id,
                "last_anomaly": row.last_anomaly,
            }
            for row in sync.health(runtime.clock.monotonic_ns())
            if row.symbol == BTC.symbol
        ][:4],
    }


@contextmanager
def _profile_loop_callbacks(capsys: pytest.CaptureFixture[str]) -> Iterator[None]:  # noqa: C901, PLR0915 -- Fixed synchronous Code windows and unconditional profiler/tool retirement stay together.
    """First256 synchronous original loop callbacks; partial coverage is explicit."""
    original = vars(asyncio.events.Handle)["_run"]
    if type(original) is not FunctionType or sys.getprofile() is not None:
        raise RuntimeError("LOOP_PROFILE_ORIGINAL_CODE_OR_IDLE_PROFILER_REQUIRED")
    code = original.__code__
    owner_thread = threading.get_ident()
    profiler = cProfile.Profile()
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    count, depth, foreign, eligible = 0, 0, 0, 0

    def entered(actual: CodeType, _offset: int) -> None:
        nonlocal count, depth, foreign, eligible
        if actual is not code:
            return
        if threading.get_ident() != owner_thread:
            foreign += 1
            return
        if depth:
            depth += 1
        else:
            eligible += 1
            if count < 256:
                count += 1
                depth = 1
                profiler.enable(subcalls=False, builtins=False)

    def finished(actual: CodeType) -> None:
        nonlocal depth
        if actual is not code or threading.get_ident() != owner_thread or not depth:
            return
        depth -= 1
        if not depth:
            profiler.disable()

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        finished(actual)

    def unwound(actual: CodeType, _offset: int, _error: BaseException) -> None:
        if actual is code:
            finished(actual)

    monitor.use_tool_id(tool, "native-sync-loop-callback-profile")
    try:
        monitor.register_callback(tool, monitor.events.PY_START, entered)
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        monitor.register_callback(tool, monitor.events.PY_UNWIND, unwound)
        monitor.set_events(tool, monitor.events.PY_UNWIND)
        monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield
    finally:
        profiler.disable()
        monitor.set_events(tool, 0)
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.register_callback(tool, monitor.events.PY_UNWIND, None)
        monitor.free_tool_id(tool)
        restored = tuple(monitor.get_tool(i) for i in range(6)) == before
        rows = []
        unknown = not count or bool(depth) or not restored or sys.getprofile() is not None
        stats = profiler.getstats()
        for entry in sorted(stats, key=lambda row: row.totaltime, reverse=True)[:20]:
            actual = entry.code
            if type(actual) is not type(code):
                continue
            filename = actual.co_filename.replace("\\", "/")
            if len(filename) > 512 or "://" in filename or len(actual.co_name) > 128:
                unknown = True
                continue
            rows.append(
                {
                    "filename": filename,
                    "function": actual.co_name,
                    "calls": entry.callcount,
                    "recursive": entry.reccallcount,
                    "self_s": entry.inlinetime,
                    "inclusive_s": entry.totaltime,
                }
            )
        with capsys.disabled():
            print(  # noqa: T201 -- At most20 Code/timing rows, never arguments, bodies, locals or callers.
                "NATIVE_LOOP_CALLBACK_PROFILE "
                + json.dumps(
                    {
                        "grade": "UNKNOWN" if unknown else "DIAGNOSTIC_OVERHEAD_UNQUALIFIED",
                        "windows": count,
                        "window_limit": 256,
                        "eligible_callbacks": eligible,
                        "cap_reached": count == 256,
                        "right_censored": bool(depth),
                        "foreign_ignored": foreign,
                        "tools_restored": restored,
                        "rows": rows,
                        "limits": (
                            "synchronous original callback Code only; inclusive times overlap; "
                            "partial callback coverage and overhead cannot establish the whole "
                            "wait or TCP cause; no performance acceptance"
                        ),
                    },
                    sort_keys=True,
                )
            )


def test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage(  # noqa: PLR0915 -- One genuine native lifecycle preserves same-owner before/after custody witnesses.
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One genuine native lifecycle shares setup, before/after witnesses and physical retirement.
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before_financial = await case.paper.native_flat_history()
            before_physical = await physical_census(case)
            peer = _PeerPrice()
            original_peer = exchange_peer.synthetic_frame
            original_frames = exchange_peer.synthetic_frames

            def external_frame(name: str, now_ms: int, counter: int) -> str | None:
                if name == KLINE:
                    return peer.frame(now_ms)
                if name == DEPTH:
                    return _depth_frame(now_ms, counter)
                return original_peer(name, now_ms, counter)

            def external_frames(
                names: list[str], now_ms: int, counters: dict[str, int]
            ) -> list[str]:
                return _align_peer_book_tops(original_frames(names, now_ms, counters), counters)

            with monkeypatch.context() as external:
                external.setattr(exchange_peer, "synthetic_frame", external_frame)
                external.setattr(exchange_peer, "synthetic_frames", external_frames)
                initial_inputs[0].futures.respond(
                    "/fapi/v1/depth",
                    _depth_snapshot(initial_inputs[0].clock.now_utc_ns() // NS_PER_MS),
                )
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
                    book_deadline = runtime.clock.monotonic_ns() + FUNCTIONAL_NS
                    with _profile_loop_callbacks(capsys):
                        while runtime.hub.view.book(BTC.symbol, None) is None:
                            if runtime.clock.monotonic_ns() >= book_deadline:
                                report = _book_wait_report(
                                    runtime, expected_origin=initial_inputs[0].futures.origin
                                )
                                report["actual_rest_depth_requests"] = len(
                                    initial_inputs[0].futures.requests_for("/fapi/v1/depth")
                                )
                                with capsys.disabled():
                                    print(  # noqa: T201 -- Fixed book counters and protocol words only.
                                        "NATIVE_BOOK_WAIT_DIAG "
                                        + json.dumps(report, sort_keys=True)
                                    )
                            assert runtime.clock.monotonic_ns() < book_deadline
                            await asyncio.sleep(0.02)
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

                        # DIAGNOSTIC (removed before qualification): the three ages compared.
                        def diag_ages() -> dict[str, object]:
                            snap = runtime.hub.view.symbol(BTC.symbol)
                            now = market_reader.capture_clock().monotonic_ns()
                            held = prices.latest(BTC)
                            return {
                                "mark_age_ns": None
                                if snap is None or snap.mark_received_mono_ns is None
                                else now - snap.mark_received_mono_ns,
                                "top_age_ns": None
                                if snap is None or snap.top_received_mono_ns is None
                                else now - snap.top_received_mono_ns,
                                "contract_age_ns": None
                                if held is None
                                else now - held.received_mono_ns,
                                "mark_event_ahead_ms": None
                                if snap is None or snap.mark is None
                                else snap.mark.event_ms - clock.now_utc_ns() // NS_PER_MS,
                                "max_age_ns": maximum_age,
                            }

                        diag_aged = diag_ages()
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
                        diag_future = diag_ages()
                        try:
                            market_reader.observation(
                                prior.profile,
                                prior,
                                market_reader.capture_clock(),
                                max_age_ns=maximum_age,
                            )
                        except ValueError as diag_error:
                            if str(diag_error) != "future native market event":
                                pytest.fail(
                                    f"DIAG future control refused {diag_error}; "
                                    f"aged={diag_aged}; future={diag_future}; "
                                    f"after={diag_ages()}"
                                )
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

    watch = _TransportWatch()
    try:
        with _transport_diagnostics(watch):
            run_async(scenario())
    finally:
        with capsys.disabled():
            print(  # noqa: T201 -- At most16 rows of weak transport/Code metadata; no values, endpoints or caller payloads.
                "NATIVE_PRICE_TRANSPORT_DIAG "
                + json.dumps(watch.report or {"grade": "UNKNOWN"}, sort_keys=True)
            )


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


def _nested_entry_code_donor(original: FunctionType) -> CodeType:
    size = len(original.__closure__ or ())
    assert 0 < size <= 32
    # The actual entry is plain synchronous Code; preserve that flavour and
    # its actual closure arity so assignment reaches the intended boundary.
    assert original.__code__.co_flags & (0x20 | 0x80 | 0x200) == 0
    assignments = "".join(f"    item{index} = None\n" for index in range(size))
    references = ",".join(f"item{index}" for index in range(size))
    text = (
        "def factory():\n"
        + assignments
        + "    def donor(*args, **kwargs):\n"
        + f"        held = ({references},)\n"
        + "        _NESTED_CONTRACT_DONORS.append(args)\n"
        + "        raise AssertionError('nested entry Code donor executed')\n"
        + "    return donor\n"
    )
    compiled = compile(text, "<nested-contract-entry-donor>", "exec")
    factory_code = next(value for value in compiled.co_consts if isinstance(value, CodeType))
    factory = FunctionType(factory_code, {})
    function = factory()
    assert type(function) is FunctionType
    return function.__code__


@pytest.mark.parametrize("damage", ["alias", "code", "closure", "defaults", "kwdefaults"])
def test_actual_candle_contract_refuses_changed_nested_clone_entry_witness_before_read(
    damage: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = make_rig()
    opened = rig.exchange.now_ms // MINUTE_MS * MINUTE_MS - MINUTE_MS
    rig.feed(opened)
    read = _CONTRACT_CANDLE_READ
    before = read(rig.store, BTC.symbol)
    assert before is not None
    entry = domain_market_source._clone
    assert type(entry) is FunctionType
    assert entry.__closure__ is not None
    cell = entry.__closure__[entry.__code__.co_freevars.index("original")]
    calls: list[object] = []

    def donor(*args: object, **_kwargs: object) -> object:
        calls.append(args)
        raise AssertionError("nested contract donor executed")

    error: ValueError | None = None
    with monkeypatch.context() as patch:
        if damage == "alias":
            patch.setattr(domain_market_source, "_clone", donor)
        elif damage == "code":
            patch.setitem(entry.__globals__, "_NESTED_CONTRACT_DONORS", calls)
            patch.setattr(entry, "__code__", _nested_entry_code_donor(entry))
        elif damage == "closure":
            patch.setattr(cell, "cell_contents", donor)
        elif damage == "defaults":
            patch.setattr(entry, "__defaults__", (donor,))
        else:
            assert damage == "kwdefaults"
            patch.setattr(entry, "__kwdefaults__", {"foreign": donor})
        try:
            read(rig.store, BTC.symbol)
        except ValueError as caught:
            error = caught
    assert calls == []
    assert error is not None
    assert str(error) == "PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED"
    assert read(rig.store, BTC.symbol) is before
    rig.advance(1)
    rig.feed_forming(opened + MINUTE_MS)
    after = read(rig.store, BTC.symbol)
    assert after is not None
    assert after is not before
    assert after.open_time_ms == opened + MINUTE_MS
    assert calls == []
