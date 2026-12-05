"""The market data ports at L0: decoded frames, REST failures and the Protocol surfaces (task T5).

The control replies are the ones captured on 2026-10-10 (live-shapes control-responses; the two
error replies are from plan Appendix C). The surface tests pin the names of every Protocol method,
so that a write cannot be slipped into a read-only port, and the fakes at the end are assigned to
the Protocol types so that mypy proves the Protocols can be implemented as written.
"""

import ast
import asyncio
import dataclasses
import gc
import inspect
import re
import typing
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import (
    FETCHED_UTC_NS,
    IO_ROOTS,
    book_top,
    captured_listing,
    imported_modules,
    kline_bar,
    make_record,
    mark_tick,
)
from trader_domain import market_ports
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    SessionGroup,
)
from trader_domain.market_models import (
    MAX_SAMPLE_CHARS,
    BookTopBatch,
    KlinePage,
    Listing,
    MarkPriceBatch,
    SessionState,
    SessionType,
    StreamHost,
    StreamKind,
    SymbolSnapshot,
    TradingSchedule,
)
from trader_domain.market_ports import (
    BookTopEvent,
    ControlReply,
    ControlReplyKind,
    DecodedFrame,
    DepthEvent,
    KlineEvent,
    ListingSource,
    MalformedFrame,
    MarketEventSink,
    MarketRest,
    MarketRestError,
    MarketRestFault,
    MarketView,
    MarkPriceEvents,
    NullSink,
    QuoteStatistics24hRest,
    RateLimitSink,
    SessionEvent,
    StreamCatalog,
    StreamDecoder,
    StreamEnvelopeReader,
    UnknownEvent,
    Waiter,
)
from trader_domain.market_quality import (
    GlobalState,
    GlobalVerdict,
    SymbolVerdict,
    aggregate_global,
    excluded_verdict,
)
from trader_domain.order_book import BookView, DepthDelta, DepthSnapshot
from trader_domain.stream_seam import MAX_PARAM_CHARS, StreamRoute

PORTS = PROJECT_ROOT / "src" / "trader_domain" / "market_ports.py"
STREAM = "btcusdt@bookTicker"
LONG_TEXT = MAX_SAMPLE_CHARS + 1


def depth_delta() -> DepthDelta:
    return DepthDelta(
        symbol="BTCUSDT",
        first_id=11_781_078_299_633,
        last_id=11_781_078_309_832,
        prev_id=11_781_078_299_395,
        event_ms=1_791_619_681_151,
        tx_ms=1_791_619_681_148,
        bids=((Decimal("32284.30"), Decimal("0.192")),),
        asks=((Decimal("83000.00"), Decimal(0)),),
    )


def session_state() -> SessionState:
    return SessionState(
        group=SessionGroup.EQUITY, session_type=SessionType.NO_TRADING, start_ms=1, end_ms=2
    )


# --- control replies -----------------------------------------------------------------------------


def test_the_three_captured_control_replies_are_representable() -> None:
    ack = ControlReply(kind=ControlReplyKind.ACK, request_id=1)
    assert (ack.streams, ack.error_code, ack.error_message) == ((), None, "")
    listing = ControlReply(
        kind=ControlReplyKind.LISTING,
        request_id=8,
        streams=("btcusdt@bookTicker", "btcusdt@bogus", "BTCUSDT@bookTicker", "btcusdt@aggTrade"),
    )
    assert "BTCUSDT@bookTicker" in listing.streams  # the server echoes even invalid names
    empty_list = ControlReply(kind=ControlReplyKind.LISTING, request_id=2)
    assert empty_list.streams == ()
    code_2 = ControlReply(
        kind=ControlReplyKind.ERROR,
        request_id=12,
        error_code=2,
        error_message="Invalid request: streams must have non-zero length",
    )
    code_4 = ControlReply(
        kind=ControlReplyKind.ERROR,
        request_id=121,
        error_code=4,
        error_message="Too many subscriptions",
    )
    assert (code_2.error_code, code_4.error_code) == (2, 4)


def test_a_reply_may_have_a_null_id() -> None:
    assert ControlReply(kind=ControlReplyKind.ACK, request_id=None).request_id is None
    assert ControlReply(kind=ControlReplyKind.ACK).request_id is None
    error = ControlReply(kind=ControlReplyKind.ERROR, error_code=-1, error_message="")
    assert error.request_id is None
    assert error.error_code == -1


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "ACK"},
        {"kind": ControlReplyKind.ACK, "request_id": -1},
        {"kind": ControlReplyKind.ACK, "request_id": True},
        {"kind": ControlReplyKind.ACK, "request_id": "1"},
        {"kind": ControlReplyKind.ACK, "streams": (STREAM,)},
        {"kind": ControlReplyKind.ACK, "error_code": 2},
        {"kind": ControlReplyKind.ACK, "error_message": "Too many subscriptions"},
        {"kind": ControlReplyKind.LISTING, "error_code": 2},
        {"kind": ControlReplyKind.LISTING, "error_message": "x"},
        {"kind": ControlReplyKind.LISTING, "streams": [STREAM]},
        {"kind": ControlReplyKind.LISTING, "streams": (3,)},
        {"kind": ControlReplyKind.LISTING, "streams": ("",)},
        {"kind": ControlReplyKind.LISTING, "streams": ("x" * (MAX_PARAM_CHARS + 1),)},
        {"kind": ControlReplyKind.ERROR},  # an error has a code
        {"kind": ControlReplyKind.ERROR, "error_code": True},
        {"kind": ControlReplyKind.ERROR, "error_code": 2.0},
        {"kind": ControlReplyKind.ERROR, "error_code": 2, "streams": (STREAM,)},
        {"kind": ControlReplyKind.ERROR, "error_code": 2, "error_message": "bad\nmessage"},
        {
            "kind": ControlReplyKind.ERROR,
            "error_code": 2,
            "error_message": "m" * (MAX_SAMPLE_CHARS + 1),
        },
        {"kind": ControlReplyKind.ERROR, "error_code": 2, "error_message": 5},
    ],
)
def test_a_reply_whose_parts_do_not_fit_its_kind_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\S"):
        ControlReply(**fields)


# --- data events ---------------------------------------------------------------------------------


def test_the_data_events_carry_their_stream_and_what_the_frame_gave() -> None:
    top = BookTopEvent(stream=STREAM, top=book_top(), pair="BTCUSDT")
    assert top.top.symbol == "BTCUSDT"
    assert BookTopEvent(stream="!bookTicker", top=book_top()).pair is None
    depth = DepthEvent(
        stream="btcusdt@depth@100ms", delta=depth_delta(), pair="BTCUSDT", venue_tag=1
    )
    assert depth.delta.prev_id == 11_781_078_299_395
    assert DepthEvent(stream="btcusdt@depth@100ms", delta=depth_delta()).venue_tag is None
    kline = KlineEvent(
        stream="btcusdt@kline_1m",
        symbol="BTCUSDT",
        interval="1m",
        bar=kline_bar(),
        closed=False,
        event_ms=1_791_619_556_294,
    )
    assert kline.closed is False
    session = SessionEvent(stream="tradingSession", state=session_state())
    assert session.state.is_no_trading
    unknown = UnknownEvent(stream="btcusdt@aggTrade", event_type="aggTrade")
    assert UnknownEvent(stream=None, event_type=None).event_type is None
    assert unknown.event_type == "aggTrade"
    bad = MalformedFrame(stream=None, reason="no envelope", sample='{"e":"bookTicker"')
    assert bad.stream is None


@pytest.mark.parametrize(
    "stream", ["", "has space", "new\nline", "x" * (MAX_PARAM_CHARS + 1), None, 3, "tab\there"]
)
def test_a_data_event_needs_a_real_stream_name(stream: Any) -> None:
    with pytest.raises(ValueError, match="stream is not a stream name"):
        BookTopEvent(stream=stream, top=book_top())
    with pytest.raises(ValueError, match="stream is not a stream name"):
        SessionEvent(stream=stream, state=session_state())


def test_the_stream_names_of_the_wire_are_all_accepted() -> None:
    for name in (
        "!bookTicker",
        "!markPrice@arr@1s",
        "btcusdt@depth@100ms",
        "btcusdt_261225@bookTicker",
        "btcusd_perp@kline_15m",
        "币安人生usdt@bookTicker",
        "tradingSession",
    ):
        assert BookTopEvent(stream=name, top=book_top()).stream == name


def test_events_refuse_parts_of_the_wrong_type() -> None:
    wrong: Any = "not a top"
    with pytest.raises(ValueError, match="top is not a BookTop"):
        BookTopEvent(stream=STREAM, top=wrong)
    with pytest.raises(ValueError, match="delta is not a DepthDelta"):
        DepthEvent(stream=STREAM, delta=wrong)
    with pytest.raises(ValueError, match="state is not a SessionState"):
        SessionEvent(stream=STREAM, state=wrong)
    with pytest.raises(ValueError, match="bar is not a KlineBar"):
        KlineEvent(
            stream=STREAM, symbol="BTCUSDT", interval="1m", bar=wrong, closed=True, event_ms=1
        )
    with pytest.raises(ValueError, match="pair must be printable text"):
        BookTopEvent(stream=STREAM, top=book_top(), pair="BTC\nUSDT")
    with pytest.raises(ValueError, match="venue_tag must be a non-negative int"):
        DepthEvent(stream=STREAM, delta=depth_delta(), venue_tag=-1)


def test_a_mark_price_array_keeps_the_good_elements_and_counts_the_bad() -> None:
    ticks = (mark_tick(), mark_tick(symbol="ETHUSDT"))
    event = MarkPriceEvents(
        stream="!markPrice@arr@1s",
        ticks=ticks,
        is_array=True,
        rejected=3,
        samples=("a", "b", "c"),
    )
    assert len(event.ticks) == 2
    assert event.rejected == 3
    assert MarkPriceEvents(stream="!markPrice@arr@1s", ticks=(), is_array=True).ticks == ()


def test_a_single_mark_price_object_has_exactly_one_tick_and_no_rejection() -> None:
    single = MarkPriceEvents(stream="btcusdt@markPrice@1s", ticks=(mark_tick(),), is_array=False)
    assert single.rejected == 0
    with pytest.raises(ValueError, match="exactly one tick"):
        MarkPriceEvents(stream="btcusdt@markPrice@1s", ticks=(), is_array=False)
    with pytest.raises(ValueError, match="exactly one tick"):
        MarkPriceEvents(
            stream="btcusdt@markPrice@1s", ticks=(mark_tick(), mark_tick()), is_array=False
        )
    with pytest.raises(ValueError, match="exactly one tick"):
        MarkPriceEvents(
            stream="btcusdt@markPrice@1s", ticks=(mark_tick(),), is_array=False, rejected=1
        )


@pytest.mark.parametrize(
    "fields",
    [
        {"samples": ("a", "b", "c", "d")},  # at most three kept samples
        {"samples": ("x" * (MAX_SAMPLE_CHARS + 1),)},
        {"samples": ("bad\nsample",)},
        {"samples": ["a"]},
        {"samples": (1,)},
        {"rejected": -1},
        {"rejected": True},
        {"ticks": [mark_tick()]},
        {"ticks": ("BTCUSDT",)},
    ],
)
def test_a_mark_price_event_keeps_at_most_three_printable_shortened_samples(
    fields: dict[str, Any],
) -> None:
    base: dict[str, Any] = {"stream": "!markPrice@arr@1s", "ticks": (), "is_array": True}
    base.update(fields)
    with pytest.raises(ValueError, match=r"\S"):
        MarkPriceEvents(**base)


@pytest.mark.parametrize(
    "fields",
    [
        {"symbol": ""},
        {"interval": ""},
        {"interval": "x" * (MAX_SAMPLE_CHARS + 1)},
        {"closed": 1},
        {"closed": None},
        {"event_ms": -1},
        {"event_ms": True},
    ],
)
def test_a_kline_event_refuses_what_a_frame_cannot_hold(fields: dict[str, Any]) -> None:
    base: dict[str, Any] = {
        "stream": "btcusdt@kline_1m",
        "symbol": "BTCUSDT",
        "interval": "1m",
        "bar": kline_bar(),
        "closed": True,
        "event_ms": 1,
    }
    base.update(fields)
    with pytest.raises(ValueError, match=r"\S"):
        KlineEvent(**base)


def test_unknown_and_malformed_frames_keep_only_short_printable_text() -> None:
    with pytest.raises(ValueError, match="event_type"):
        UnknownEvent(stream=None, event_type="x" * (MAX_SAMPLE_CHARS + 1))
    with pytest.raises(ValueError, match="reason"):
        MalformedFrame(stream=None, reason="bad\x00", sample="")
    with pytest.raises(ValueError, match="sample"):
        MalformedFrame(stream=None, reason="r", sample="s" * (MAX_SAMPLE_CHARS + 1))
    with pytest.raises(ValueError, match="stream is not a stream name"):
        MalformedFrame(stream="two words", reason="r", sample="")
    assert MalformedFrame(stream=None, reason="", sample="").sample == ""


def test_decoded_frames_are_frozen_slotted_and_keyword_only() -> None:
    events: list[Any] = [
        ControlReply(kind=ControlReplyKind.ACK),
        BookTopEvent(stream=STREAM, top=book_top()),
        DepthEvent(stream=STREAM, delta=depth_delta()),
        MarkPriceEvents(stream=STREAM, ticks=(), is_array=True),
        SessionEvent(stream=STREAM, state=session_state()),
        UnknownEvent(stream=None, event_type=None),
        MalformedFrame(stream=None, reason="r", sample=""),
    ]
    for event in events:
        first_field = dataclasses.fields(event)[0].name
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(event, first_field, None)
        assert not hasattr(event, "__dict__")
        with pytest.raises(TypeError):
            type(event)(*[None] * len(dataclasses.fields(event)))


def test_the_decoded_frame_type_is_the_closed_union_of_supported_variants() -> None:
    members = typing.get_args(DecodedFrame.__value__)
    assert {member.__name__ for member in members} == {
        "AggregateTradeEvent",
        "Ticker24hEvents",
        "ControlReply",
        "BookTopEvent",
        "DepthEvent",
        "PartialDepthEvent",
        "MarkPriceEvents",
        "KlineEvent",
        "SessionEvent",
        "UnknownEvent",
        "MalformedFrame",
    }


# --- REST failures -------------------------------------------------------------------------------


def test_the_rest_fault_vocabulary_is_the_planned_one() -> None:
    assert [member.name for member in MarketRestFault] == [
        "THROTTLED",
        "BANNED",
        "BUDGET_REFUSED",
        "TIMEOUT",
        "UNREACHABLE",
        "REJECTED",
        "SERVER_ERROR",
        "UNREADABLE",
    ]


def test_a_rest_error_carries_the_fault_the_status_the_wait_and_the_exchange_code() -> None:
    error = MarketRestError(
        MarketRestFault.THROTTLED, "rate limit", http_status=429, retry_after_ns=30_000_000_000
    )
    assert isinstance(error, Exception)
    assert str(error) == "rate limit"
    assert error.fault is MarketRestFault.THROTTLED
    assert error.http_status == 429
    assert error.retry_after_ns == 30_000_000_000
    assert error.exchange_code is None
    rejected = MarketRestError(MarketRestFault.REJECTED, "invalid symbol", exchange_code=-1121)
    assert rejected.exchange_code == -1121
    assert rejected.http_status is None
    assert rejected.retry_after_ns is None


# --- the small ports -----------------------------------------------------------------------------


def test_the_null_sink_takes_a_record_and_keeps_nothing() -> None:
    sink: MarketEventSink = NullSink()
    record = book_top().to_record()
    sink.record(record)
    sink.record({})
    assert not vars(NullSink())
    assert NullSink().record(record) is None  # type: ignore[func-returns-value]


# --- Protocol surfaces ---------------------------------------------------------------------------


def methods_of(protocol: type) -> dict[str, Any]:
    return {
        name: member
        for name, member in vars(protocol).items()
        if not name.startswith("_") and inspect.isfunction(member)
    }


SURFACES: dict[type, set[str]] = {
    MarketRest: {
        "fetch_listing",
        "fetch_depth",
        "fetch_klines",
        "fetch_book_tickers",
        "fetch_mark_prices",
        "fetch_trading_schedule",
        "fetch_server_time",
    },
    StreamCatalog: {
        "build_all_tickers",
        "build_aggregate_trade",
        "build_book_ticker",
        "build_all_book_tickers",
        "build_depth",
        "build_partial_depth",
        "build_mark_price",
        "build_all_mark_prices",
        "build_kline",
        "build_trading_session",
        "route_for",
        "canary_for",
        "plan_frames",
    },
    QuoteStatistics24hRest: {"fetch_usdm_quote_statistics_24h_observed"},
    StreamDecoder: {"decode"},
    StreamEnvelopeReader: {"stream_name"},
    ListingSource: {"listing", "record", "fetched_mono_ns"},
    Waiter: {"wait_until"},
    RateLimitSink: {"record_throttle", "ban"},
    MarketEventSink: {"record"},
    MarketView: {"symbol", "symbols", "book", "verdict", "global_verdict"},
}
WRITE_WORDS = re.compile(
    r"(?i)place|cancel|modify|amend|withdraw|transfer|listen|submit|send|post|put|delete|create"
    r"|update|leverage|^set_|^change_|^enable_|^disable_|^adjust_|^close_|^write_|^open"
)


@pytest.mark.parametrize("protocol", sorted(SURFACES, key=str))
def test_every_protocol_has_exactly_the_planned_methods_and_no_write_verb(protocol: type) -> None:
    names = set(methods_of(protocol))
    assert names == SURFACES[protocol]
    assert not [name for name in names if WRITE_WORDS.search(name)]


def test_the_rest_port_is_seven_coroutines_named_fetch() -> None:
    methods = methods_of(MarketRest)
    assert all(name.startswith("fetch_") for name in methods)
    assert all(inspect.iscoroutinefunction(method) for method in methods.values())
    assert list(inspect.signature(methods["fetch_klines"]).parameters) == [
        "self",
        "venue",
        "symbol",
        "timeframe",
        "limit",
        "end_ms",
    ]
    assert list(inspect.signature(methods["fetch_depth"]).parameters) == [
        "self",
        "venue",
        "symbol",
        "limit",
    ]
    assert list(inspect.signature(methods["fetch_trading_schedule"]).parameters) == ["self"]


def test_only_the_waiter_is_a_coroutine_among_the_other_ports() -> None:
    for protocol in (
        StreamCatalog,
        StreamDecoder,
        StreamEnvelopeReader,
        ListingSource,
        RateLimitSink,
    ):
        assert not any(inspect.iscoroutinefunction(m) for m in methods_of(protocol).values())
    assert not any(inspect.iscoroutinefunction(m) for m in methods_of(MarketView).values())
    assert not any(inspect.iscoroutinefunction(m) for m in methods_of(MarketEventSink).values())
    assert inspect.iscoroutinefunction(methods_of(Waiter)["wait_until"])


def test_the_catalog_signature_pins_the_speeds_and_the_canary() -> None:
    methods = methods_of(StreamCatalog)
    assert list(inspect.signature(methods["build_depth"]).parameters) == [
        "self",
        "symbol",
        "speed_ms",
    ]
    assert list(inspect.signature(methods["build_partial_depth"]).parameters) == [
        "self",
        "symbol",
        "speed_ms",
    ]
    assert list(inspect.signature(methods["build_all_mark_prices"]).parameters) == [
        "self",
        "speed_s",
    ]
    canary = inspect.signature(methods["canary_for"])
    assert list(canary.parameters) == [
        "self",
        "host",
        "route",
        "reference_symbol",
        "depth_speed_ms",
        "mark_speed_s",
    ]
    assert canary.parameters["depth_speed_ms"].kind is inspect.Parameter.KEYWORD_ONLY
    assert all(p.default is inspect.Parameter.empty for p in canary.parameters.values())


def test_the_ports_module_has_no_default_value_in_a_signature_and_no_float() -> None:
    tree = ast.parse(PORTS.read_text(encoding="utf-8"))
    floats = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, float)
    ]
    assert floats == []
    protocols = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(isinstance(base, ast.Name) and base.id == "Protocol" for base in node.bases)
    ]
    assert {protocol.name for protocol in protocols} == {port.__name__ for port in SURFACES}
    for protocol in protocols:
        for method in protocol.body:
            if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef):
                assert not method.args.defaults, (protocol.name, method.name)
                assert all(default is None for default in method.args.kw_defaults)


def test_the_ports_module_imports_only_l0_and_does_no_io() -> None:
    imported = imported_modules(PORTS)
    roots = {name.split(".")[0] for name in imported}
    assert not roots & IO_ROOTS
    assert "json" not in roots
    assert "trader" not in roots
    assert {name for name in imported if name.startswith("trader_domain")} <= {
        "trader_domain.contract_family",
        "trader_domain.market_models",
        "trader_domain.market_quality",
        "trader_domain.order_book",
        "trader_domain.stream_seam",
        "trader_domain.trade_display",
    }


def test_the_module_exports_what_the_plan_names() -> None:
    for name in (
        "MarketRest",
        "StreamCatalog",
        "StreamDecoder",
        "StreamEnvelopeReader",
        "ListingSource",
        "Waiter",
        "RateLimitSink",
        "MarketEventSink",
        "NullSink",
        "MarketView",
        "ControlReply",
        "BookTopEvent",
        "DepthEvent",
        "PartialDepthEvent",
        "MarkPriceEvents",
        "KlineEvent",
        "SessionEvent",
        "UnknownEvent",
        "MalformedFrame",
    ):
        assert hasattr(market_ports, name), name


# --- the Protocols can be implemented as written (mypy proves the assignments) -------------------


class FakeRest:
    """Seven reads that answer from canned values: the shape of a ``MarketRest`` implementation."""

    async def fetch_listing(self, venue: ContractVenue) -> Listing:
        return Listing(venue=venue, records=(), fetched_utc_ns=FETCHED_UTC_NS)

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        del venue, symbol
        return DepthSnapshot(
            last_update_id=1,
            event_ms=1,
            tx_ms=1,
            bids=((Decimal(1), Decimal(1)),),
            asks=((Decimal(2), Decimal(1)),),
            requested_limit=limit,
        )

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        return KlinePage(
            venue=venue,
            symbol=symbol,
            interval=timeframe,
            bars=(),
            forming_dropped=False,
            requested_limit=limit,
            end_ms=end_ms,
            fetched_utc_ns=FETCHED_UTC_NS,
        )

    async def fetch_book_tickers(self, venue: ContractVenue) -> BookTopBatch:
        return BookTopBatch(venue=venue, tops=(), rejected_rows=0, fetched_utc_ns=FETCHED_UTC_NS)

    async def fetch_mark_prices(self, venue: ContractVenue) -> MarkPriceBatch:
        return MarkPriceBatch(venue=venue, ticks=(), rejected_rows=0, fetched_utc_ns=FETCHED_UTC_NS)

    async def fetch_trading_schedule(self) -> TradingSchedule:
        return TradingSchedule(sessions=(), fetched_utc_ns=FETCHED_UTC_NS)

    async def fetch_server_time(self) -> int:
        raise MarketRestError(MarketRestFault.TIMEOUT, "scripted timeout")


class FakeCatalog:
    def build_book_ticker(self, symbol: str) -> str:
        return f"{symbol.lower()}@bookTicker"

    def build_all_book_tickers(self) -> str:
        return "!bookTicker"

    def build_all_tickers(self) -> str:
        return "!ticker@arr"

    def build_aggregate_trade(self, symbol: str) -> str:
        return f"{symbol.lower()}@aggTrade"

    def build_depth(self, symbol: str, speed_ms: int) -> str:
        return f"{symbol.lower()}@depth@{speed_ms}ms"

    def build_partial_depth(self, symbol: str, speed_ms: int) -> str:
        return f"{symbol.lower()}@depth20@{speed_ms}ms"

    def build_mark_price(self, symbol: str, speed_s: int) -> str:
        return f"{symbol.lower()}@markPrice@{speed_s}s"

    def build_all_mark_prices(self, speed_s: int) -> str:
        return f"!markPrice@arr@{speed_s}s"

    def build_kline(self, symbol: str, interval: str) -> str:
        return f"{symbol.lower()}@kline_{interval}"

    def build_trading_session(self) -> str:
        return "tradingSession"

    def route_for(self, host: StreamHost, kind: StreamKind) -> StreamRoute:
        del host
        return StreamRoute.PUBLIC if kind is StreamKind.DEPTH else StreamRoute.MARKET

    def canary_for(
        self,
        host: StreamHost,
        route: StreamRoute,
        reference_symbol: str | None,
        *,
        depth_speed_ms: int,
        mark_speed_s: int,
    ) -> str:
        del host, reference_symbol, depth_speed_ms, mark_speed_s
        return "!bookTicker" if route is StreamRoute.PUBLIC else "!markPrice@arr@1s"

    def plan_frames(self, names: Sequence[str]) -> tuple[tuple[str, ...], ...]:
        return (tuple(names),)


class FakeDecoder:
    def decode(self, text: str) -> DecodedFrame:
        return MalformedFrame(stream=None, reason="fake", sample=text[:10])


class FakeListingSource:
    def listing(self, venue: ContractVenue) -> Listing | None:
        del venue
        return None

    def record(self, symbol: str) -> ContractRecord | None:
        return make_record() if symbol == "BTCUSDT" else None

    def fetched_mono_ns(self, venue: ContractVenue) -> int | None:
        del venue
        return None


class FakeWaiter:
    def __init__(self) -> None:
        self.deadlines: list[int] = []

    async def wait_until(self, deadline_mono_ns: int) -> None:
        self.deadlines.append(deadline_mono_ns)


class FakeThrottles:
    def __init__(self) -> None:
        self.calls: list[tuple[StreamHost, int, int | None]] = []
        self.bans: list[int | None] = []

    def record_throttle(
        self, host_kind: StreamHost, http_status: int, retry_after_s: int | None
    ) -> int:
        self.calls.append((host_kind, http_status, retry_after_s))
        return retry_after_s or 0

    def ban(self, retry_after_s: int | None) -> None:
        self.bans.append(retry_after_s)


class FakeView:
    def __init__(self) -> None:
        self.snapshot = SymbolSnapshot(record=make_record())

    def symbol(self, symbol: str) -> SymbolSnapshot | None:
        return self.snapshot if symbol == "BTCUSDT" else None

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        if family in (None, ContractFamily.CRYPTO_PERPETUAL):
            return ("BTCUSDT",)
        return ()

    def book(self, symbol: str, levels: int | None) -> BookView | None:
        del symbol, levels
        return None

    def verdict(self, symbol: str) -> SymbolVerdict:
        return excluded_verdict(symbol, 0)

    def global_verdict(self) -> GlobalVerdict:
        return aggregate_global([], [], None, 0)


def test_the_fakes_satisfy_the_protocols_and_work_as_written() -> None:
    rest: MarketRest = FakeRest()
    catalog: StreamCatalog = FakeCatalog()
    decoder: StreamDecoder = FakeDecoder()
    source: ListingSource = FakeListingSource()
    waiter: Waiter = FakeWaiter()
    sink: RateLimitSink = FakeThrottles()
    view: MarketView = FakeView()

    async def run() -> None:
        listing = await rest.fetch_listing(ContractVenue.COIN_M)
        assert listing.venue is ContractVenue.COIN_M
        depth = await rest.fetch_depth(ContractVenue.USD_M, "BTCUSDT", 100)
        assert depth.requested_limit == 100
        page = await rest.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "15m", 499, None)
        assert (page.interval, page.requested_limit) == ("15m", 499)
        assert (await rest.fetch_book_tickers(ContractVenue.USD_M)).tops == ()
        assert (await rest.fetch_mark_prices(ContractVenue.USD_M)).ticks == ()
        assert (await rest.fetch_trading_schedule()).sessions == ()
        with pytest.raises(MarketRestError) as caught:
            await rest.fetch_server_time()
        assert caught.value.fault is MarketRestFault.TIMEOUT
        await waiter.wait_until(10)

    asyncio.run(run())
    gc.collect()
    assert catalog.build_depth("BTCUSDT", 100) == "btcusdt@depth@100ms"
    assert catalog.build_partial_depth("BTCUSDT", 100) == "btcusdt@depth20@100ms"
    assert catalog.route_for(StreamHost.FSTREAM, StreamKind.DEPTH) is StreamRoute.PUBLIC
    assert catalog.plan_frames(["a", "b"]) == (("a", "b"),)
    assert isinstance(decoder.decode("{}"), MalformedFrame)
    assert source.record("BTCUSDT") is not None
    assert source.record("ETHUSDT") is None
    assert sink.record_throttle(StreamHost.DSTREAM, 429, 30) == 30
    sink.ban(None)
    assert view.symbol("BTCUSDT") is not None
    assert view.symbol("ETHUSDT") is None
    assert view.symbols(None) == ("BTCUSDT",)
    assert view.symbols(ContractFamily.COIN_M_PERPETUAL) == ()
    assert view.book("BTCUSDT", 5) is None
    unknown = view.verdict("NOSUCHUSDT")
    assert unknown.excluded
    assert not unknown.gate_open  # never None, never open: a missing answer cannot pass
    assert view.global_verdict().state is GlobalState.UNKNOWN  # nothing supplied: not OK
    assert captured_listing("fapi").get("BTCUSDT") is not None


def test_a_mapping_is_what_a_sink_receives() -> None:
    received: list[Mapping[str, str | int]] = []

    class Collecting:
        def record(self, record: Mapping[str, str | int]) -> None:
            received.append(record)

    sink: MarketEventSink = Collecting()
    sink.record(book_top().to_record())
    sink.record(mark_tick().to_record())
    assert [item["kind"] for item in received] == ["book_top", "mark_price"]
