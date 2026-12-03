"""Stream names, the route table and the canaries of Binance Futures (Phase 3, task T7).

The names are what the exchange acknowledges ANY string for and then answers with silence, so the
tests pin the exact text of every template (typed here, not computed from the code under test), the
rules that make a silent name impossible (lower-case ASCII symbol, no ``@250ms``, no ``@3s``, no
``kline_1s``, no path), the route of every kind, the canary of every connection and the frame plan.
Every expectation about the wire comes from the live runs of 2026-10-10 (data/README.md).
"""

import ast
import datetime
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import pytest

import trader.adapters.binance.stream_names as stream_names_module
from trader.adapters.binance.stream_names import (
    CANARIES,
    MARK_SUFFIX_BY_SPEED_S,
    MAX_STREAMS_PER_CONNECTION,
    PER_SYMBOL_KINDS,
    ROUTE_RULES,
    ROUTES_VERIFIED_ON,
    STREAM_ROUTES,
    BinanceStreamCatalog,
    ascii_lower,
    kind_of,
)
from trader_domain.candles import TIMEFRAMES, Timeframe
from trader_domain.market_models import StreamHost, StreamKind
from trader_domain.stream_seam import (
    MAX_PARAM_CHARS,
    MAX_PARAMS_PER_FRAME,
    ControlDialect,
    ControlMethod,
    StreamControl,
    StreamRoute,
    encode_control,
)

if TYPE_CHECKING:
    from trader_domain.market_ports import StreamCatalog

MODULE = Path(stream_names_module.__file__ or "")
BINANCE_ROUTES = tuple(route for route in StreamRoute if route.dialect is ControlDialect.BINANCE)
"""The routes of the Binance hosts (multi-venue plan MV5 appended the Bybit and OKX routes)."""
CATALOG = BinanceStreamCatalog()
FIVE_CHINESE_SYMBOLS = ("币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT")
"""The five Chinese-named TRADING symbols of 2026-10-10 (they appear in the captured arrays)."""
HOSTILE_SYMBOLS = (
    "BTCUSDT",
    "btcusdt",
    "BtCuSdT",
    "BTCUSDT_261225",
    "BTCUSD_PERP",
    "1000SHIBUSDT",
    "İUSDT",
    "A" * 64,
    *FIVE_CHINESE_SYMBOLS,
)
EXPECTED_TAILS = frozenset(
    {
        "bookTicker",
        "depth",
        "depth@100ms",
        "depth@500ms",
        "depth20@100ms",
        "depth20@500ms",
        "markPrice",
        "markPrice@1s",
        "kline_1m",
        "kline_3m",
        "kline_5m",
        "kline_15m",
        "kline_30m",
        "kline_1h",
        "kline_4h",
        "kline_1d",
    }
)
"""Every text that may follow the symbol in a name: typed from the live runs, not from the code."""


def all_names(symbol: str) -> Iterator[str]:
    """Every name the per-symbol templates can build for ``symbol``."""
    yield CATALOG.build_book_ticker(symbol)
    for speed_ms in (100, 250, 500):
        yield CATALOG.build_depth(symbol, speed_ms)
    for speed_ms in (100, 500):
        yield CATALOG.build_partial_depth(symbol, speed_ms)
    for speed_s in (1, 3):
        yield CATALOG.build_mark_price(symbol, speed_s)
    for frame in TIMEFRAMES:
        yield CATALOG.build_kline(symbol, frame.value)


# --- the catalog is the L0 port --------------------------------------------------------------


def test_the_catalog_is_a_stream_catalog_for_the_type_checker_and_at_run_time() -> None:
    catalog: StreamCatalog = BinanceStreamCatalog()
    assert catalog.build_all_book_tickers() == "!bookTicker"
    assert catalog.route_for(StreamHost.FSTREAM, StreamKind.DEPTH) is StreamRoute.PUBLIC


def test_the_public_surface_builds_and_answers_and_never_sends() -> None:
    public = {name for name in dir(BinanceStreamCatalog) if not name.startswith("_")}
    assert public == {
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
        "kind_of",
        "route_for",
        "canary_for",
        "plan_frames",
    }


# --- exact templates ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        (lambda c: c.build_book_ticker("BTCUSDT"), "btcusdt@bookTicker"),
        (lambda c: c.build_book_ticker("btcusdt"), "btcusdt@bookTicker"),
        (lambda c: c.build_book_ticker("BTCUSDT_261225"), "btcusdt_261225@bookTicker"),
        (lambda c: c.build_book_ticker("BTCUSD_PERP"), "btcusd_perp@bookTicker"),
        (lambda c: c.build_book_ticker("1000SHIBUSDT"), "1000shibusdt@bookTicker"),
        (lambda c: c.build_all_book_tickers(), "!bookTicker"),
        (lambda c: c.build_depth("BTCUSDT", 100), "btcusdt@depth@100ms"),
        (lambda c: c.build_depth("BTCUSDT", 500), "btcusdt@depth@500ms"),
        (lambda c: c.build_depth("BTCUSDT", 250), "btcusdt@depth"),
        (lambda c: c.build_partial_depth("BTCUSDT", 100), "btcusdt@depth20@100ms"),
        (lambda c: c.build_partial_depth("BTCUSDT", 500), "btcusdt@depth20@500ms"),
        (lambda c: c.build_mark_price("BTCUSDT", 1), "btcusdt@markPrice@1s"),
        (lambda c: c.build_mark_price("BTCUSDT", 3), "btcusdt@markPrice"),
        (lambda c: c.build_all_mark_prices(1), "!markPrice@arr@1s"),
        (lambda c: c.build_all_mark_prices(3), "!markPrice@arr"),
        (lambda c: c.build_trading_session(), "tradingSession"),
    ],
)
def test_every_template_gives_exactly_the_text_the_exchange_delivers_on(
    call: Callable[[BinanceStreamCatalog], str], expected: str
) -> None:
    assert call(CATALOG) == expected


@pytest.mark.parametrize(
    ("interval", "expected"),
    [
        ("1m", "btcusdt@kline_1m"),
        ("3m", "btcusdt@kline_3m"),
        ("5m", "btcusdt@kline_5m"),
        ("15m", "btcusdt@kline_15m"),
        ("30m", "btcusdt@kline_30m"),
        ("1h", "btcusdt@kline_1h"),
        ("4h", "btcusdt@kline_4h"),
        ("1d", "btcusdt@kline_1d"),
    ],
)
def test_the_eight_kline_frames_and_only_they_have_a_name(interval: str, expected: str) -> None:
    assert CATALOG.build_kline("BTCUSDT", interval) == expected


def test_a_timeframe_member_is_an_interval_text_too() -> None:
    assert CATALOG.build_kline("BTCUSDT", Timeframe.H1) == "btcusdt@kline_1h"
    assert [frame.value for frame in TIMEFRAMES] == [
        "1m",
        "3m",
        "5m",
        "15m",
        "30m",
        "1h",
        "4h",
        "1d",
    ]


@pytest.mark.parametrize(
    "interval", ["1s", "1M", "1w", "2m", "", "1H", "15", "m", " 1m", "1m ", "kline_1m", 1, None]
)
def test_a_kline_interval_outside_the_eight_is_refused(interval: Any) -> None:
    with pytest.raises(ValueError, match="kline intervals"):
        CATALOG.build_kline("BTCUSDT", interval)


@pytest.mark.parametrize(
    "speed", [0, 1, 50, 99, 101, 200, 249, 251, 1000, -100, True, 100.0, "100", None]
)
def test_a_depth_speed_outside_100_250_500_is_refused(speed: Any) -> None:
    with pytest.raises(ValueError, match="depth speed"):
        CATALOG.build_depth("BTCUSDT", speed)


@pytest.mark.parametrize("speed", [0, 2, 4, 5, 10, 1000, -1, True, 1.0, 3.0, "1", None])
def test_a_mark_price_speed_outside_1_and_3_is_refused(speed: Any) -> None:
    with pytest.raises(ValueError, match="mark price speed"):
        CATALOG.build_mark_price("BTCUSDT", speed)
    with pytest.raises(ValueError, match="mark price speed"):
        CATALOG.build_all_mark_prices(speed)


def test_the_default_speed_has_no_suffix_because_the_suffix_is_silent() -> None:
    """LIVE 2026-10-10: ``@250ms`` and ``@3s`` are acknowledged and deliver nothing."""
    assert CATALOG.build_depth("BTCUSDT", 250) == "btcusdt@depth"
    assert "@250ms" not in CATALOG.build_depth("BTCUSDT", 250)
    assert CATALOG.build_mark_price("BTCUSDT", 3) == "btcusdt@markPrice"
    assert "@3s" not in CATALOG.build_mark_price("BTCUSDT", 3)
    assert "@3s" not in CATALOG.build_all_mark_prices(3)
    assert MARK_SUFFIX_BY_SPEED_S[3] == ""


# --- symbols: lower-case ASCII only, non-ASCII letters round-trip ---------------------------------


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [
        ("币安人生USDT", "币安人生usdt@bookTicker"),
        ("我踏马来了USDT", "我踏马来了usdt@bookTicker"),
        ("龙虾USDT", "龙虾usdt@bookTicker"),
        ("牛来USDT", "牛来usdt@bookTicker"),
        ("哈基米USDT", "哈基米usdt@bookTicker"),
        ("İUSDT", "İusdt@bookTicker"),
        ("ΣΣUSDT", "ΣΣusdt@bookTicker"),
    ],
)
def test_a_non_ascii_letter_is_kept_and_only_ascii_letters_are_lowered(
    symbol: str, expected: str
) -> None:
    assert CATALOG.build_book_ticker(symbol) == expected


def test_ascii_lower_is_not_str_lower() -> None:
    """``str.lower`` changes U+0130 into two characters and Greek capitals into small letters."""
    assert "İ".lower() != "İ"
    assert ascii_lower("İ") == "İ"
    assert ascii_lower("ΣΣ") == "ΣΣ"
    assert ascii_lower("BTCUSDT_261225") == "btcusdt_261225"
    assert ascii_lower("") == ""


def test_ascii_lower_changes_exactly_the_26_capital_letters() -> None:
    characters = [chr(code) for code in range(128)]
    changed = [char for char in characters if ascii_lower(char) != char]
    assert changed == [chr(code) for code in range(ord("A"), ord("Z") + 1)]
    assert all(ascii_lower(char) == char.lower() for char in characters)


@pytest.mark.parametrize(
    "symbol",
    [
        "",
        " ",
        "BTC USDT",
        "BTC@USDT",
        "!BTCUSDT",
        "BTC/USDT",
        "BTC?x=1",
        'BTC"USDT',
        "BTC\\USDT",
        "BTC\nUSDT",
        "BTC\tUSDT",
        "BTC-USDT",
        "BTC.USDT",
        "BTC#",
        "A" * 65,
        None,
        5,
        b"BTCUSDT",
        ["BTCUSDT"],
    ],
)
def test_a_symbol_that_could_change_the_meaning_of_a_name_is_refused(symbol: Any) -> None:
    builders: list[Callable[[Any], str]] = [
        CATALOG.build_book_ticker,
        lambda s: CATALOG.build_depth(s, 100),
        lambda s: CATALOG.build_partial_depth(s, 100),
        lambda s: CATALOG.build_mark_price(s, 1),
        lambda s: CATALOG.build_kline(s, "1m"),
    ]
    for build in builders:
        with pytest.raises(ValueError, match="symbol"):
            build(symbol)


def test_the_longest_symbol_still_gives_a_name_the_control_frame_accepts() -> None:
    for name in all_names("A" * 64):
        assert len(name) <= MAX_PARAM_CHARS


# --- no template can make a silent or unsafe name ------------------------------------------------


def test_no_template_can_produce_a_silent_or_unsafe_name() -> None:
    seen_tails: set[str] = set()
    for symbol in HOSTILE_SYMBOLS:
        for name in all_names(symbol):
            head, _, tail = name.partition("@")
            seen_tails.add(tail)
            assert not any("A" <= char <= "Z" for char in head), name
            assert "@250ms" not in name
            assert "@3s" not in name
            assert "kline_1s" not in name
            assert not any(char in name for char in '/?#"\\ \t\n'), name
            assert len(name) <= MAX_PARAM_CHARS
            assert kind_of(name) is not None
    assert seen_tails == EXPECTED_TAILS


def test_the_universe_wide_names_are_fixed_texts_without_a_symbol() -> None:
    names = {
        CATALOG.build_all_book_tickers(),
        CATALOG.build_all_mark_prices(1),
        CATALOG.build_all_mark_prices(3),
        CATALOG.build_trading_session(),
    }
    assert names == {"!bookTicker", "!markPrice@arr@1s", "!markPrice@arr", "tradingSession"}


# --- classification ------------------------------------------------------------------------------


def test_kind_of_names_the_kind_of_every_name_a_template_builds() -> None:
    expected = {
        "btcusdt@bookTicker": StreamKind.BOOK_TICKER,
        "!bookTicker": StreamKind.ALL_BOOK_TICKERS,
        "!ticker@arr": StreamKind.ALL_TICKERS,
        "btcusdt@aggTrade": StreamKind.AGGREGATE_TRADE,
        "btcusdt@depth": StreamKind.DEPTH,
        "btcusdt@depth@100ms": StreamKind.DEPTH,
        "btcusdt@depth@500ms": StreamKind.DEPTH,
        "btcusdt@depth20@100ms": StreamKind.PARTIAL_DEPTH,
        "btcusdt@depth20@500ms": StreamKind.PARTIAL_DEPTH,
        "btcusdt@markPrice": StreamKind.MARK_PRICE,
        "btcusdt@markPrice@1s": StreamKind.MARK_PRICE,
        "!markPrice@arr": StreamKind.ALL_MARK_PRICES,
        "!markPrice@arr@1s": StreamKind.ALL_MARK_PRICES,
        "btcusdt@kline_15m": StreamKind.KLINE,
        "tradingSession": StreamKind.TRADING_SESSION,
        "币安人生usdt@bookTicker": StreamKind.BOOK_TICKER,
        "btcusd_perp@depth@100ms": StreamKind.DEPTH,
    }
    for name, kind in expected.items():
        assert kind_of(name) is kind, name
        assert CATALOG.kind_of(name) is kind


@pytest.mark.parametrize(
    "name",
    [
        "BTCUSDT@bookTicker",
        "btcusdt@BookTicker",
        "btcusdt@bookticker",
        "btcusdt@depth@250ms",
        "btcusdt@depth@50ms",
        "btcusdt@markPrice@3s",
        "btcusdt@markPrice@2s",
        "btcusdt@kline_1s",
        "btcusdt@kline_1M",
        "btcusdt@kline_2m",
        "btcusdt@depth5@500ms",
        "btcusdt@depth20@250ms",
        "btcusdt@ticker",
        "btcusdt@miniTicker",
        "btcusdt@forceOrder",
        "!bookTicker@x",
        "!markPrice@arr@3s",
        "!markPrice",
        "!ticker@arr@1s",
        "!forceOrder@arr",
        "/public/stream",
        "/private/ws/abc",
        " btcusdt@bookTicker",
        "btcusdt@bookTicker ",
        "btcusdt @bookTicker",
        "btc usdt@bookTicker",
        "",
        "@bookTicker",
        "btcusdt@",
        "btcusdt@@bookTicker",
        "btcusdt",
        "tradingsession",
        "TradingSession",
        None,
        5,
        b"btcusdt@bookTicker",
    ],
)
def test_kind_of_is_exact_and_everything_else_is_none(name: Any) -> None:
    assert kind_of(name) is None


def test_per_symbol_kinds_are_the_kinds_whose_name_starts_with_a_symbol() -> None:
    assert StreamKind.MARK_PRICE.value == "MARK_PRICE"
    assert (
        frozenset(
            {
                StreamKind.BOOK_TICKER,
                StreamKind.DEPTH,
                StreamKind.PARTIAL_DEPTH,
                StreamKind.MARK_PRICE,
                StreamKind.KLINE,
                StreamKind.AGGREGATE_TRADE,
            }
        )
        == PER_SYMBOL_KINDS
    )


# --- the route table ----------------------------------------------------------------------------

EXPECTED_ROUTES = {
    StreamKind.BOOK_TICKER: StreamRoute.PUBLIC,
    StreamKind.ALL_BOOK_TICKERS: StreamRoute.PUBLIC,
    StreamKind.DEPTH: StreamRoute.PUBLIC,
    StreamKind.PARTIAL_DEPTH: StreamRoute.PUBLIC,
    StreamKind.MARK_PRICE: StreamRoute.MARKET,
    StreamKind.ALL_MARK_PRICES: StreamRoute.MARKET,
    StreamKind.ALL_TICKERS: StreamRoute.MARKET,
    StreamKind.AGGREGATE_TRADE: StreamRoute.MARKET,
    StreamKind.KLINE: StreamRoute.MARKET,
    StreamKind.TRADING_SESSION: StreamRoute.MARKET,
}
"""Typed from the live route probes of 2026-10-10 (plan section 1.2): PUBLIC = book streams."""


def test_every_kind_is_registered_under_exactly_one_route() -> None:
    kinds = [rule.kind for rule in ROUTE_RULES]
    assert sorted(kinds) == sorted(StreamKind)
    assert len(set(kinds)) == len(kinds)
    assert {rule.kind: rule.route for rule in ROUTE_RULES} == EXPECTED_ROUTES


def test_every_rule_names_the_day_it_was_verified_and_its_evidence() -> None:
    day = datetime.date.fromisoformat(ROUTES_VERIFIED_ON)
    assert day == datetime.date(2026, 10, 10)
    for rule in ROUTE_RULES:
        checked_dates = {
            StreamKind.ALL_TICKERS: datetime.date(2026, 11, 24),
            StreamKind.AGGREGATE_TRADE: datetime.date(2026, 11, 24),
            StreamKind.PARTIAL_DEPTH: datetime.date(2026, 12, 3),
        }
        expected_day = checked_dates.get(rule.kind, day)
        assert datetime.date.fromisoformat(rule.verified_on) == expected_day
        assert rule.evidence
    undocumented = [rule for rule in ROUTE_RULES if "UNDOCUMENTED" in rule.evidence]
    assert [rule.kind for rule in undocumented] == [StreamKind.TRADING_SESSION]


def test_the_same_table_applies_to_both_hosts() -> None:
    assert set(STREAM_ROUTES) == set(StreamHost)
    for host in StreamHost:
        assert dict(STREAM_ROUTES[host]) == EXPECTED_ROUTES
        for kind, route in EXPECTED_ROUTES.items():
            assert CATALOG.route_for(host, kind) is route


def test_the_route_table_cannot_be_changed_at_run_time() -> None:
    assert isinstance(STREAM_ROUTES, MappingProxyType)
    assert isinstance(STREAM_ROUTES[StreamHost.FSTREAM], MappingProxyType)
    with pytest.raises(TypeError):
        STREAM_ROUTES[StreamHost.FSTREAM][StreamKind.DEPTH] = StreamRoute.MARKET  # type: ignore[index]
    assert isinstance(CANARIES, MappingProxyType)
    assert isinstance(ROUTE_RULES, tuple)


@pytest.mark.parametrize(
    ("host", "kind"),
    [
        ("fstream", StreamKind.DEPTH),
        (StreamHost.FSTREAM, "DEPTH"),
        (StreamHost.FSTREAM, "depth"),
        (None, StreamKind.DEPTH),
        (StreamHost.DSTREAM, None),
        (1, 2),
        ("dstream", "KLINE"),
    ],
)
def test_route_for_refuses_anything_that_is_not_a_host_and_a_kind(host: Any, kind: Any) -> None:
    with pytest.raises(ValueError, match="must be a"):
        CATALOG.route_for(host, kind)


# --- the canaries -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("host", "route", "reference", "depth_ms", "mark_s", "expected"),
    [
        (StreamHost.FSTREAM, StreamRoute.PUBLIC, None, 100, 1, "!bookTicker"),
        (StreamHost.FSTREAM, StreamRoute.MARKET, None, 100, 1, "!markPrice@arr@1s"),
        (StreamHost.FSTREAM, StreamRoute.MARKET, None, 100, 3, "!markPrice@arr"),
        (StreamHost.DSTREAM, StreamRoute.PUBLIC, "BTCUSD_PERP", 100, 1, "btcusd_perp@depth@100ms"),
        (StreamHost.DSTREAM, StreamRoute.PUBLIC, "BTCUSD_PERP", 500, 1, "btcusd_perp@depth@500ms"),
        (StreamHost.DSTREAM, StreamRoute.PUBLIC, "BTCUSD_PERP", 250, 1, "btcusd_perp@depth"),
        (StreamHost.DSTREAM, StreamRoute.MARKET, "BTCUSD_PERP", 100, 1, "btcusd_perp@markPrice@1s"),
        (StreamHost.DSTREAM, StreamRoute.MARKET, "BTCUSD_PERP", 100, 3, "btcusd_perp@markPrice"),
    ],
)
def test_the_canary_of_each_connection_is_the_stream_that_flows_at_least_once_a_second(
    host: StreamHost,
    route: StreamRoute,
    reference: str | None,
    depth_ms: int,
    mark_s: int,
    expected: str,
) -> None:
    name = CATALOG.canary_for(host, route, reference, depth_speed_ms=depth_ms, mark_speed_s=mark_s)
    assert name == expected


def test_the_fstream_canaries_need_no_reference_symbol_and_ignore_one() -> None:
    for route in BINANCE_ROUTES:
        bare = CATALOG.canary_for(
            StreamHost.FSTREAM, route, None, depth_speed_ms=100, mark_speed_s=1
        )
        given = CATALOG.canary_for(
            StreamHost.FSTREAM, route, "BTCUSD_PERP", depth_speed_ms=100, mark_speed_s=1
        )
        assert bare == given


def test_the_dstream_canaries_need_a_reference_symbol() -> None:
    for route in BINANCE_ROUTES:
        with pytest.raises(ValueError, match="reference symbol"):
            CATALOG.canary_for(StreamHost.DSTREAM, route, None, depth_speed_ms=100, mark_speed_s=1)


def test_a_canary_with_a_bad_reference_symbol_or_speed_is_refused() -> None:
    with pytest.raises(ValueError, match="symbol"):
        CATALOG.canary_for(
            StreamHost.DSTREAM, StreamRoute.PUBLIC, "BTC USD", depth_speed_ms=100, mark_speed_s=1
        )
    with pytest.raises(ValueError, match="depth speed"):
        CATALOG.canary_for(
            StreamHost.DSTREAM,
            StreamRoute.PUBLIC,
            "BTCUSD_PERP",
            depth_speed_ms=251,
            mark_speed_s=1,
        )
    with pytest.raises(ValueError, match="mark price speed"):
        CATALOG.canary_for(
            StreamHost.FSTREAM, StreamRoute.MARKET, None, depth_speed_ms=100, mark_speed_s=2
        )


def test_the_canary_must_be_given_a_host_and_a_route_not_texts() -> None:
    with pytest.raises(ValueError, match="StreamHost"):
        CATALOG.canary_for(
            "fstream",  # type: ignore[arg-type]
            StreamRoute.PUBLIC,
            None,
            depth_speed_ms=100,
            mark_speed_s=1,
        )
    with pytest.raises(ValueError, match="StreamRoute"):
        CATALOG.canary_for(
            StreamHost.FSTREAM,
            "PUBLIC",  # type: ignore[arg-type]
            None,
            depth_speed_ms=100,
            mark_speed_s=1,
        )


def test_there_is_a_canary_for_each_of_the_four_connections_and_it_is_on_its_own_route() -> None:
    assert BINANCE_ROUTES == (StreamRoute.PUBLIC, StreamRoute.MARKET)
    assert set(CANARIES) == {(host, route) for host in StreamHost for route in BINANCE_ROUTES}
    for (host, route), rule in CANARIES.items():
        assert STREAM_ROUTES[host][rule.kind] is route, (host, route)
        assert rule.evidence
        name = CATALOG.canary_for(host, route, "BTCUSD_PERP", depth_speed_ms=100, mark_speed_s=1)
        assert kind_of(name) is rule.kind
        assert (rule.kind in PER_SYMBOL_KINDS) == rule.needs_reference_symbol


# --- the frame plan ------------------------------------------------------------------------------


def names(count: int) -> list[str]:
    return [CATALOG.build_book_ticker(f"S{index}USDT") for index in range(count)]


@pytest.mark.parametrize(
    ("count", "sizes"),
    [
        (0, ()),
        (1, (1,)),
        (49, (49,)),
        (50, (50,)),
        (51, (50, 1)),
        (100, (50, 50)),
        (101, (50, 50, 1)),
        (900, (50,) * 18),
    ],
)
def test_a_plan_is_cut_into_frames_of_at_most_50_names_in_order(
    count: int, sizes: tuple[int, ...]
) -> None:
    plan = CATALOG.plan_frames(names(count))
    assert tuple(len(frame) for frame in plan) == sizes
    assert [name for frame in plan for name in frame] == names(count)
    assert MAX_PARAMS_PER_FRAME == 50


def test_a_plan_beyond_900_streams_is_refused_and_900_is_the_soft_cap() -> None:
    assert MAX_STREAMS_PER_CONNECTION == 900
    assert MAX_STREAMS_PER_CONNECTION < 1024  # BX-RL-06 says 1024; 1050 was refused (LIVE)
    with pytest.raises(ValueError, match="at most 900"):
        CATALOG.plan_frames(names(901))
    with pytest.raises(ValueError, match="at most 900"):
        CATALOG.plan_frames(names(1050))


def test_a_name_twice_in_one_plan_is_refused() -> None:
    with pytest.raises(ValueError, match="twice"):
        CATALOG.plan_frames(["btcusdt@bookTicker", "ethusdt@bookTicker", "btcusdt@bookTicker"])


@pytest.mark.parametrize(
    "bad",
    [
        "BTCUSDT@bookTicker",
        "btcusdt@depth@250ms",
        "btcusdt@markPrice@3s",
        "btcusdt@kline_1s",
        "/private/ws/abc",
        "/public/stream",
        "",
        " ",
        "btcusdt@bookTicker\n",
        "x" * 200 + "@bookTicker",
        5,
        None,
        b"btcusdt@bookTicker",
    ],
)
def test_a_plan_refuses_a_name_that_no_template_builds(bad: Any) -> None:
    with pytest.raises(ValueError, match="not a stream name this catalog builds"):
        CATALOG.plan_frames(["btcusdt@bookTicker", bad])


@pytest.mark.parametrize("not_a_sequence", ["btcusdt@bookTicker", b"x", None, 5, {"a": 1}])
def test_a_plan_needs_a_list_or_a_tuple_of_names(not_a_sequence: Any) -> None:
    with pytest.raises(ValueError, match="sequence"):
        CATALOG.plan_frames(not_a_sequence)


def test_a_set_or_a_generator_is_not_a_plan_because_its_order_is_not_a_plan() -> None:
    with pytest.raises(ValueError, match="sequence"):
        CATALOG.plan_frames({"btcusdt@bookTicker"})  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="sequence"):
        CATALOG.plan_frames(name for name in ["btcusdt@bookTicker"])  # type: ignore[arg-type]


def test_a_tuple_is_a_plan_too() -> None:
    assert CATALOG.plan_frames(("btcusdt@bookTicker",)) == (("btcusdt@bookTicker",),)


def test_every_planned_frame_is_a_control_frame_the_seam_accepts_and_encodes() -> None:
    every_kind = [
        *all_names("BTCUSDT"),
        CATALOG.build_all_book_tickers(),
        CATALOG.build_all_mark_prices(1),
        CATALOG.build_trading_session(),
        *(CATALOG.build_book_ticker(symbol) for symbol in FIVE_CHINESE_SYMBOLS),
    ]
    for index, frame in enumerate(CATALOG.plan_frames(every_kind), start=1):
        control = StreamControl(ControlMethod.SUBSCRIBE, frame, index)
        wire = json.loads(encode_control(control))
        assert wire == {"method": "SUBSCRIBE", "params": list(frame), "id": index}


def test_a_plan_of_the_largest_names_still_fits_the_param_limit() -> None:
    big = [
        CATALOG.build_depth(f"{index:02d}" + "A" * 62, 100) for index in range(MAX_PARAMS_PER_FRAME)
    ]
    (frame,) = CATALOG.plan_frames(big)
    assert all(len(name) <= MAX_PARAM_CHARS for name in frame)
    StreamControl(ControlMethod.SUBSCRIBE, frame, 1)


# --- purity ---------------------------------------------------------------------------------------


def test_the_module_imports_only_the_pure_allow_list_and_nothing_that_does_io() -> None:
    allowed = {"re", "dataclasses", "enum", "types", "typing", "collections", "trader_domain"}
    forbidden = {"asyncio", "time", "logging", "os", "ssl", "socket", "websockets", "threading"}
    roots: set[str] = set()
    for node in ast.walk(ast.parse(MODULE.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            roots.add(node.module.split(".")[0])
    assert roots <= allowed
    assert not roots & forbidden


def test_the_module_defines_no_decimal_money_and_reads_no_clock() -> None:
    source = MODULE.read_text(encoding="utf-8")
    assert "Decimal" not in source
    assert "monotonic" not in source
    assert "time." not in source


# --- the cadence of every canary against the silence limit (wire finding W1) ---------------------

CAPTURED_MAX_GAP_MS = MappingProxyType(
    {
        "fstream/public !bookTicker": 420,
        "fstream/market !markPrice@arr@1s": 690,
        "fstream/market !markPrice@arr": 3290,  # UNVERIFIED: the 3 s array is assumed to keep the
        # cadence of the captured 3 s single stream
        "dstream/public btcusd_perp@depth@100ms": 218,
        "dstream/market btcusd_perp@markPrice@1s": 1100,
        "dstream/market btcusd_perp@markPrice": 3290,
    }
)
"""The largest gap between two frames of each canary in the captures of 2026-10-10 (plan,
Appendix A and D; wire audit W1 for the 3 s speed: median 2.999 s, maximum 3.29 s)."""


def test_the_dstream_mark_canary_flows_only_every_three_seconds_at_the_slow_speed() -> None:
    fast = CATALOG.canary_for(
        StreamHost.DSTREAM, StreamRoute.MARKET, "BTCUSD_PERP", depth_speed_ms=100, mark_speed_s=1
    )
    slow = CATALOG.canary_for(
        StreamHost.DSTREAM, StreamRoute.MARKET, "BTCUSD_PERP", depth_speed_ms=100, mark_speed_s=3
    )
    assert fast == "btcusd_perp@markPrice@1s"
    assert slow == "btcusd_perp@markPrice"  # no suffix: the 3 s stream
    assert CAPTURED_MAX_GAP_MS[f"dstream/market {fast}"] == 1100
    assert CAPTURED_MAX_GAP_MS[f"dstream/market {slow}"] == 3290


@pytest.mark.parametrize(("mark_speed_s", "silence_limit_ms"), [(1, 3000), (3, 3500)])
def test_every_canary_gap_of_the_captures_fits_under_the_silence_limit_its_speed_needs(
    mark_speed_s: int, silence_limit_ms: int
) -> None:
    """3000 ms is the registry default; 3500 is what ``trader.config.consistency`` demands at the
    3 s speed (its test is in tests/unit/config). Without that rule the 3 s canary (3.29 s) would
    read the link as dead on every frame."""
    names = {
        CATALOG.canary_for(
            host, route, "BTCUSD_PERP", depth_speed_ms=100, mark_speed_s=mark_speed_s
        )
        for host, route in CANARIES
    }
    gaps = [
        gap
        for label, gap in CAPTURED_MAX_GAP_MS.items()
        if label.split(" ", maxsplit=1)[1] in names
    ]
    assert len(gaps) == 4  # one gap for each of the four connections
    assert max(gaps) < silence_limit_ms


def test_readonly_display_names_plan_on_existing_market_route() -> None:
    ticker = CATALOG.build_all_tickers()
    trade = CATALOG.build_aggregate_trade("BTCUSDT")
    assert ticker == "!ticker@arr"
    assert trade == "btcusdt@aggTrade"
    assert CATALOG.plan_frames((ticker, trade)) == ((ticker, trade),)
    for host in StreamHost:
        assert CATALOG.route_for(host, StreamKind.ALL_TICKERS) is StreamRoute.MARKET
        assert CATALOG.route_for(host, StreamKind.AGGREGATE_TRADE) is StreamRoute.MARKET
