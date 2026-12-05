"""The shared market records at L0 (Phase 3, task T5): top, mark price, session, kline, listing.

The values come from frames and REST rows captured on Saturday 2026-10-10 (plan Appendix C and the
live-shapes samples; the source of each is named where it is used), not from the code under test.
The structural checks are tested at their boundaries; the judgements (a zero price is INVALID, a
crossed top is CROSSED) belong to the data-quality rules of task T9, so what is tested here is that
such a value is CARRIED, not refused.
"""

import dataclasses
import typing
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import (
    FETCHED_UTC_NS,
    IO_ROOTS,
    book_top,
    captured_listing,
    imported_modules,
    kline_bar,
    make_coin_m_record,
    make_record,
    mark_tick,
)
from trader_domain.contract_family import ContractFamily, ContractVenue, SessionGroup
from trader_domain.market_models import (
    MAX_INT64,
    MAX_SAMPLE_CHARS,
    MAX_SAMPLES,
    BookTop,
    BookTopBatch,
    DataSource,
    KlineBar,
    KlinePage,
    Listing,
    MarkPriceBatch,
    MarkPriceTick,
    SessionState,
    SessionType,
    StreamHost,
    StreamKind,
    SymbolSnapshot,
    TradingSchedule,
    parse_session_type,
    safe_sample,
    stream_host_for,
)
from trader_domain.order_book import BookState

MODELS = PROJECT_ROOT / "src" / "trader_domain" / "market_models.py"
CHINESE_SYMBOL = "币安人生USDT"
RECEIVED = 5_000_000_000


# --- vocabulary ----------------------------------------------------------------------------------


def test_vocabulary_members_are_exactly_the_planned_ones() -> None:
    assert [m.value for m in DataSource] == ["STREAM", "REST"]
    assert [m.value for m in SessionType] == [
        "PRE_MARKET",
        "REGULAR",
        "AFTER_MARKET",
        "OVERNIGHT",
        "NO_TRADING",
        "UNKNOWN",
    ]
    assert [m.value for m in StreamHost] == ["fstream", "dstream"]
    assert [m.name for m in StreamKind] == [
        "BOOK_TICKER",
        "ALL_BOOK_TICKERS",
        "DEPTH",
        "MARK_PRICE",
        "ALL_MARK_PRICES",
        "KLINE",
        "ALL_TICKERS",
        "AGGREGATE_TRADE",
        "TRADING_SESSION",
    ]


def test_session_type_text_is_normalised_and_unknown_is_unknown() -> None:
    assert parse_session_type("NO_TRADING") is SessionType.NO_TRADING
    assert parse_session_type(" REGULAR ") is SessionType.REGULAR
    for text in ("regular", "HOLIDAY", "", None, 1):
        assert parse_session_type(text) is SessionType.UNKNOWN


def test_usd_m_streams_always_use_fstream_and_coin_m_uses_the_configured_host() -> None:
    for host in StreamHost:
        assert stream_host_for(ContractVenue.USD_M, host) is StreamHost.FSTREAM
    assert stream_host_for(ContractVenue.COIN_M, StreamHost.DSTREAM) is StreamHost.DSTREAM
    assert stream_host_for(ContractVenue.COIN_M, StreamHost.FSTREAM) is StreamHost.FSTREAM


def test_safe_sample_is_printable_and_shortened() -> None:
    assert safe_sample("plain text") == "plain text"
    assert safe_sample("a\nb\tc\x00d") == "a?b?c?d"
    assert safe_sample("x" * 200) == "x" * (MAX_SAMPLE_CHARS - 3) + "..."
    assert len(safe_sample("x" * 200)) == MAX_SAMPLE_CHARS
    assert safe_sample("x" * 10, limit=10) == "x" * 10
    assert safe_sample("x" * 11, limit=10) == "x" * 7 + "..."
    assert safe_sample("币安人生USDT") == "币安人生USDT"
    assert MAX_SAMPLES == 3


# --- BookTop -------------------------------------------------------------------------------------


def test_a_captured_stream_top_is_two_sided_uncrossed_with_a_tiny_spread() -> None:
    top = book_top()
    assert top.is_two_sided
    assert not top.is_crossed
    assert top.mid == Decimal("82784.35")
    assert top.spread_bps == pytest.approx(0.0120796, rel=1e-4)
    assert (top.update_id, top.event_ms, top.tx_ms) == (11_781_078_308_680,) + (
        1_791_619_681_137,
    ) * 2


def test_a_coin_m_top_is_in_contracts_and_carries_its_tag() -> None:
    """Captured BTCUSD_PERP frame: the quantities are integer contracts, ``st`` is 2."""
    top = book_top(
        symbol="BTCUSD_PERP",
        bid=Decimal("82724.1"),
        bid_qty=Decimal(822),
        ask=Decimal("82724.2"),
        ask_qty=Decimal(5289),
        update_id=11_781_084_665_113,
        venue_tag=2,
    )
    assert top.venue_tag == 2
    assert top.is_two_sided
    assert top.spread_bps == pytest.approx(0.012088, rel=1e-3)


def test_a_zero_bid_row_of_an_expired_contract_is_carried_not_refused() -> None:
    """Captured REST row of BTCUSDT_260925 (expired): bid 0.0 and quantity 0.000 (D23)."""
    top = book_top(
        symbol="BTCUSDT_260925",
        bid=Decimal("0.0"),
        bid_qty=Decimal("0.000"),
        ask=Decimal("89550.0"),
        ask_qty=Decimal("0.006"),
        update_id=11_653_944_786_866,
        event_ms=1_790_323_298_753,
        tx_ms=1_790_323_298_753,
        source=DataSource.REST,
        venue_tag=None,
    )
    assert not top.is_two_sided
    assert not top.is_crossed
    assert top.mid is None
    assert top.spread_bps is None
    assert top.venue_tag is None
    assert top.source is DataSource.REST


def test_a_crossed_top_is_carried_and_reports_itself_crossed() -> None:
    crossed = book_top(bid=Decimal("100.5"), ask=Decimal("100.4"))
    assert crossed.is_crossed
    assert crossed.spread_bps is not None
    assert crossed.spread_bps < 0
    locked = book_top(bid=Decimal("100.5"), ask=Decimal("100.5"))
    assert locked.is_crossed
    assert locked.spread_bps == 0


def test_a_top_can_be_all_zero() -> None:
    empty = book_top(
        bid=Decimal(0), bid_qty=Decimal(0), ask=Decimal(0), ask_qty=Decimal(0), update_id=0
    )
    assert not empty.is_two_sided
    assert not empty.is_crossed
    assert empty.mid is None


ZERO_OR_POSITIVE = (Decimal(0), Decimal(5))


@pytest.mark.parametrize("bid", ZERO_OR_POSITIVE)
@pytest.mark.parametrize("bid_qty", ZERO_OR_POSITIVE)
@pytest.mark.parametrize("ask", ZERO_OR_POSITIVE)
@pytest.mark.parametrize("ask_qty", ZERO_OR_POSITIVE)
def test_a_top_is_two_sided_only_when_both_prices_and_both_quantities_are_above_zero(
    bid: Decimal, bid_qty: Decimal, ask: Decimal, ask_qty: Decimal
) -> None:
    """The four-way truth table: this predicate feeds the INVALID and MISSING_ORDER_BOOK verdicts,
    and a zero in ANY of the four numbers must make it False."""
    top = book_top(bid=bid, bid_qty=bid_qty, ask=ask, ask_qty=ask_qty)
    assert top.is_two_sided is all(value > 0 for value in (bid, bid_qty, ask, ask_qty))


@pytest.mark.parametrize(
    ("bid", "ask", "crossed"),
    [
        (Decimal("100.5"), Decimal("100.4"), True),
        (Decimal("100.5"), Decimal("100.5"), True),  # locked
        (Decimal("100.4"), Decimal("100.5"), False),
        (Decimal(0), Decimal("100.5"), False),  # one price missing is not a crossed top
        (Decimal("100.5"), Decimal(0), False),  # (a bid at or above a zero ask is not a cross)
        (Decimal(0), Decimal(0), False),
    ],
)
def test_a_top_is_crossed_only_when_both_prices_exist_and_the_bid_is_not_below_the_ask(
    bid: Decimal, ask: Decimal, crossed: bool
) -> None:
    assert book_top(bid=bid, ask=ask).is_crossed is crossed
    # the quantities do not matter to a cross: it is a statement about the two prices
    empty_sides = book_top(bid=bid, ask=ask, bid_qty=Decimal(0), ask_qty=Decimal(0))
    assert empty_sides.is_crossed is crossed


def test_a_chinese_symbol_is_a_valid_top_symbol() -> None:
    assert book_top(symbol=CHINESE_SYMBOL).symbol == CHINESE_SYMBOL


@pytest.mark.parametrize(
    "overrides",
    [
        {"symbol": ""},
        {"symbol": "BTC USDT"},
        {"symbol": "BTC\nUSDT"},
        {"symbol": "X" * 65},
        {"symbol": 7},
        {"bid": 82784.3},
        {"bid": "82784.30"},
        {"bid": 82784},
        {"bid": True},
        {"bid": Decimal("-0.1")},
        {"bid": Decimal("NaN")},
        {"ask": Decimal("Infinity")},
        {"bid_qty": Decimal(-1)},
        {"ask_qty": None},
        {"bid": Decimal("1E+40")},
        {"bid": Decimal("1" * 41)},
        {"update_id": -1},
        {"update_id": True},
        {"update_id": 1.0},
        {"update_id": MAX_INT64 + 1},
        {"event_ms": -1},
        {"tx_ms": "1"},
        {"venue_tag": True},
        {"venue_tag": -1},
        {"venue_tag": "1"},
        {"source": "STREAM"},
    ],
)
def test_a_top_that_no_exchange_row_could_make_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\S"):
        book_top(**overrides)


def test_the_refusal_names_the_field_and_never_the_value() -> None:
    with pytest.raises(ValueError, match="bid must be a finite Decimal"):
        book_top(bid=0.5)
    with pytest.raises(ValueError, match="bid must not be negative"):
        book_top(bid=Decimal(-5))
    with pytest.raises(ValueError, match="update_id must be an int"):
        book_top(update_id=True)


def test_a_top_is_frozen_slotted_hashable_and_keyword_only() -> None:
    top = book_top()
    with pytest.raises(dataclasses.FrozenInstanceError):
        top.bid = Decimal(1)  # type: ignore[misc]
    assert not hasattr(top, "__dict__")
    assert top == book_top()
    assert hash(top) == hash(book_top())
    assert top != book_top(update_id=11_781_078_308_681)
    positional: Any = BookTop
    with pytest.raises(TypeError):
        positional(
            "BTCUSDT", Decimal(1), Decimal(1), Decimal(2), Decimal(1), 1, 1, 1, DataSource.REST
        )


def test_a_top_record_is_canonical_flat_and_sorted() -> None:
    assert book_top().to_record() == {
        "ask": "82784.4",
        "ask_qty": "5.654",
        "bid": "82784.3",
        "bid_qty": "6.401",
        "event_ms": 1_791_619_681_137,
        "kind": "book_top",
        "source": "STREAM",
        "symbol": "BTCUSDT",
        "tx_ms": 1_791_619_681_137,
        "update_id": 11_781_078_308_680,
        "venue_tag": 1,
    }
    rest = book_top(source=DataSource.REST, venue_tag=None).to_record()
    assert "venue_tag" not in rest
    assert rest["source"] == "REST"
    record = book_top(bid=Decimal("82784.300")).to_record()
    assert list(record) == sorted(record)
    assert record == book_top(bid=Decimal("82784.3")).to_record()


# --- MarkPriceTick -------------------------------------------------------------------------------


def test_a_perpetual_mark_tick_has_a_funding_rate_and_a_next_funding_time() -> None:
    tick = mark_tick()
    assert tick.funding_rate == Decimal("-0.00000500")
    assert tick.next_funding_ms == 1_791_648_000_000
    assert tick.estimated_settle is None
    assert tick.source is DataSource.STREAM


def test_a_delivery_contract_tick_with_rate_zero_and_next_funding_zero_is_normal() -> None:
    """Captured BTCUSDT_261225 frame: ``r`` is 0.00000000 and ``T`` is 0 (live-shapes c1)."""
    tick = mark_tick(
        symbol="BTCUSDT_261225",
        mark=Decimal("83675.61390580"),
        index=Decimal("82830.84630435"),
        funding_rate=Decimal("0.00000000"),
        next_funding_ms=0,
    )
    assert tick.next_funding_ms == 0
    assert tick.funding_rate == 0
    assert tick.to_record()["next_funding_ms"] == 0
    assert tick.to_record()["funding_rate"] == "0"


def test_a_rest_mark_tick_carries_the_estimated_settle_price() -> None:
    """Captured premiumIndex row of BTCUSDT_261225 (usdm-rest 30): estimatedSettlePrice is set."""
    tick = MarkPriceTick(
        symbol="BTCUSDT_261225",
        mark=Decimal("83664.11856522"),
        index=Decimal("82824.42760870"),
        estimated_settle=Decimal("82775.86149842"),
        funding_rate=Decimal("0.00000000"),
        next_funding_ms=0,
        event_ms=1_791_619_499_003,
        source=DataSource.REST,
    )
    assert tick.estimated_settle == Decimal("82775.86149842")
    assert tick.venue_tag is None
    assert tick.to_record() == {
        "estimated_settle": "82775.86149842",
        "event_ms": 1_791_619_499_003,
        "funding_rate": "0",
        "index": "82824.4276087",
        "kind": "mark_price",
        "mark": "83664.11856522",
        "next_funding_ms": 0,
        "source": "REST",
        "symbol": "BTCUSDT_261225",
    }


def test_a_tick_without_a_funding_rate_leaves_it_out_of_the_record() -> None:
    record = mark_tick(funding_rate=None).to_record()
    assert "funding_rate" not in record
    assert record["kind"] == "mark_price"
    assert list(record) == sorted(record)


def test_a_zero_mark_is_carried_for_the_rules_to_judge() -> None:
    assert mark_tick(mark=Decimal(0)).mark == 0
    assert mark_tick(funding_rate=Decimal("-0.0075")).funding_rate == Decimal("-0.0075")


@pytest.mark.parametrize(
    "overrides",
    [
        {"symbol": ""},
        {"mark": Decimal(-1)},
        {"mark": 82786.2},
        {"mark": Decimal("NaN")},
        {"index": Decimal(-1)},
        {"index": None},
        {"estimated_settle": Decimal(-1)},
        {"estimated_settle": 1.5},
        {"funding_rate": 0.0001},
        {"funding_rate": Decimal("Infinity")},
        {"funding_rate": "0"},
        {"next_funding_ms": -1},
        {"next_funding_ms": None},
        {"event_ms": True},
        {"venue_tag": 1.0},
        {"source": None},
    ],
)
def test_a_tick_that_no_exchange_row_could_make_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\S"):
        mark_tick(**overrides)


def test_a_tick_is_frozen_and_slotted() -> None:
    tick = mark_tick()
    with pytest.raises(dataclasses.FrozenInstanceError):
        tick.mark = Decimal(1)  # type: ignore[misc]
    assert not hasattr(tick, "__dict__")
    assert tick == mark_tick()


# --- sessions ------------------------------------------------------------------------------------


def hk_session(kind: SessionType, start: int, end: int, event: int | None = None) -> SessionState:
    return SessionState(
        group=SessionGroup.HK_EQUITY, session_type=kind, start_ms=start, end_ms=end, event_ms=event
    )


def test_a_captured_session_event_is_no_trading() -> None:
    """Captured ``HK_EquityUpdate`` frame: t 1791532800000, T 1791768600000, S NO_TRADING."""
    state = hk_session(
        SessionType.NO_TRADING, 1_791_532_800_000, 1_791_768_600_000, 1_791_619_556_285
    )
    assert state.is_no_trading
    assert state.contains(1_791_619_556_285)
    assert state.to_record() == {
        "end_ms": 1_791_768_600_000,
        "event_ms": 1_791_619_556_285,
        "group": "HK_EQUITY",
        "kind": "session",
        "session_type": "NO_TRADING",
        "start_ms": 1_791_532_800_000,
    }
    assert "event_ms" not in hk_session(SessionType.REGULAR, 1, 2).to_record()
    assert not hk_session(SessionType.REGULAR, 1, 2).is_no_trading


def test_a_session_contains_its_start_and_not_its_end() -> None:
    state = hk_session(SessionType.REGULAR, 100, 200)
    assert [state.contains(moment) for moment in (99, 100, 199, 200)] == [False, True, True, False]
    assert hk_session(SessionType.REGULAR, 100, 100).contains(100) is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"group": SessionGroup.NONE},
        {"group": "EQUITY"},
        {"session_type": "REGULAR"},
        {"start_ms": 201},
        {"start_ms": -1},
        {"end_ms": True},
        {"event_ms": "1"},
    ],
)
def test_a_session_that_no_exchange_row_could_make_is_refused(overrides: dict[str, Any]) -> None:
    fields: dict[str, Any] = {
        "group": SessionGroup.EQUITY,
        "session_type": SessionType.REGULAR,
        "start_ms": 100,
        "end_ms": 200,
    }
    fields.update(overrides)
    with pytest.raises(ValueError, match=r"\S"):
        SessionState(**fields)


def captured_hk_schedule() -> TradingSchedule:
    """The first sessions of HK_EQUITY of the captured tradingSchedule (usdm-rest 43)."""
    rows = (
        (SessionType.NO_TRADING, 1_790_870_400_000, 1_790_904_600_000),
        (SessionType.REGULAR, 1_790_904_600_000, 1_790_913_600_000),
        (SessionType.NO_TRADING, 1_790_913_600_000, 1_790_917_200_000),
        (SessionType.REGULAR, 1_790_917_200_000, 1_790_928_000_000),
    )
    return TradingSchedule(
        sessions=tuple(hk_session(kind, start, end) for kind, start, end in rows),
        fetched_utc_ns=FETCHED_UTC_NS,
        update_ms=1_791_618_000_000,
    )


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (1_790_870_400_000, SessionType.NO_TRADING),
        (1_790_904_599_999, SessionType.NO_TRADING),
        (1_790_904_600_000, SessionType.REGULAR),
        (1_790_913_599_999, SessionType.REGULAR),
        (1_790_913_600_000, SessionType.NO_TRADING),
        (1_790_927_999_999, SessionType.REGULAR),
        (1_790_928_000_000, None),
        (1_790_870_399_999, None),
    ],
)
def test_the_schedule_finds_the_session_of_a_moment(
    moment: int, expected: SessionType | None
) -> None:
    found = captured_hk_schedule().state_at(SessionGroup.HK_EQUITY, moment)
    assert (found.session_type if found is not None else None) == expected


def test_the_schedule_does_not_answer_for_another_group_or_an_ambiguous_moment() -> None:
    schedule = captured_hk_schedule()
    assert schedule.state_at(SessionGroup.EQUITY, 1_790_904_600_000) is None
    overlapping = TradingSchedule(
        sessions=(
            hk_session(SessionType.REGULAR, 100, 300),
            hk_session(SessionType.NO_TRADING, 200, 400),
        ),
        fetched_utc_ns=FETCHED_UTC_NS,
    )
    assert overlapping.state_at(SessionGroup.HK_EQUITY, 150) is not None
    assert overlapping.state_at(SessionGroup.HK_EQUITY, 250) is None
    assert overlapping.update_ms is None


def test_a_schedule_refuses_what_is_not_sessions() -> None:
    bad: Any = [hk_session(SessionType.REGULAR, 1, 2)]
    with pytest.raises(ValueError, match="sessions must be a tuple of SessionState"):
        TradingSchedule(sessions=bad, fetched_utc_ns=1)
    with pytest.raises(ValueError, match="sessions must be a tuple of SessionState"):
        TradingSchedule(sessions=("EQUITY",), fetched_utc_ns=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="fetched_utc_ns"):
        TradingSchedule(sessions=(), fetched_utc_ns=-1)


# --- klines --------------------------------------------------------------------------------------


def test_a_captured_rest_kline_row_is_a_bar() -> None:
    bar = kline_bar()
    assert bar.close_time_ms - bar.open_time_ms == 59_999
    assert bar.trades == 716
    assert bar.low <= bar.close <= bar.high


def test_a_flat_zero_volume_bar_is_valid() -> None:
    """Captured USDBRLUSDT 1m rows: OHLC equal to the previous close, volume 0 and trades 0."""
    flat = kline_bar(
        open_time_ms=1_791_618_600_000,
        close_time_ms=1_791_618_659_999,
        open=Decimal("5.00410"),
        high=Decimal("5.00410"),
        low=Decimal("5.00410"),
        close=Decimal("5.00410"),
        volume=Decimal(0),
        quote_volume=Decimal(0),
        trades=0,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
    )
    assert flat.volume == 0
    assert flat.trades == 0


def test_a_coin_m_bar_keeps_contracts_in_the_volume_and_coin_in_the_quote_volume() -> None:
    """Captured BTCUSD_PERP stream bar: v is 353 contracts, q is 0.42671966 coin."""
    bar = kline_bar(
        open=Decimal("82724.1"),
        high=Decimal("82724.1"),
        low=Decimal("82724.1"),
        close=Decimal("82724.1"),
        volume=Decimal(353),
        quote_volume=Decimal("0.42671966"),
        trades=5,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
    )
    assert bar.volume == 353
    assert bar.quote_volume == Decimal("0.42671966")


@pytest.mark.parametrize(
    "overrides",
    [
        {"open_time_ms": -1},
        {"close_time_ms": 1_791_619_739_999},  # before the open time
        {"trades": -1},
        {"trades": True},
        {"open": Decimal(-1)},
        {"high": 82784.5},
        {"volume": Decimal("NaN")},
        {"quote_volume": None},
        {"taker_buy_volume": Decimal("-0.1")},
        {"low": Decimal(82790)},  # low above open, close and high
        {"high": Decimal("82781.00")},  # high below the open
        {"close": Decimal(82800)},  # close above the high
        {"open": Decimal(82700)},  # open below the low
    ],
)
def test_a_bar_that_no_exchange_could_have_sent_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\S"):
        kline_bar(**overrides)


def kline_page(**overrides: Any) -> KlinePage:
    fields: dict[str, Any] = {
        "venue": ContractVenue.USD_M,
        "symbol": "BTCUSDT",
        "interval": "1m",
        "bars": (
            kline_bar(),
            kline_bar(open_time_ms=1_791_619_800_000, close_time_ms=1_791_619_859_999),
        ),
        "forming_dropped": True,
        "requested_limit": 499,
        "end_ms": None,
        "fetched_utc_ns": FETCHED_UTC_NS,
    }
    fields.update(overrides)
    return KlinePage(**fields)


def test_a_short_page_is_complete_history_and_an_empty_page_is_valid() -> None:
    assert len(kline_page().bars) == 2  # fewer than the 499 asked for: a new listing
    assert kline_page(bars=(), forming_dropped=False).bars == ()
    assert kline_page(venue=ContractVenue.COIN_M, interval="1d").interval == "1d"


@pytest.mark.parametrize(
    "overrides",
    [
        {"venue": "USD_M"},
        {"symbol": ""},
        {"interval": ""},
        {"interval": "1 m"},
        {"interval": "123456789"},
        {"interval": 1},
        {"requested_limit": -1},
        {"requested_limit": 1},  # two bars for a limit of one
        {"end_ms": -5},
        {"fetched_utc_ns": True},
        {"bars": [kline_bar()]},
        {"bars": (kline_bar(), kline_bar())},  # the same open time twice
        {
            "bars": (
                kline_bar(open_time_ms=1_791_619_800_000, close_time_ms=1_791_619_859_999),
                kline_bar(),
            )
        },
    ],
)
def test_a_page_that_no_honest_answer_could_make_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\S"):
        kline_page(**overrides)


def test_batches_hold_unique_rest_rows() -> None:
    rest_top = book_top(source=DataSource.REST, venue_tag=None)
    batch = BookTopBatch(
        venue=ContractVenue.USD_M, tops=(rest_top,), rejected_rows=2, fetched_utc_ns=FETCHED_UTC_NS
    )
    assert batch.rejected_rows == 2
    rest_tick = mark_tick(source=DataSource.REST, venue_tag=None)
    marks = MarkPriceBatch(
        venue=ContractVenue.COIN_M, ticks=(rest_tick,), rejected_rows=0, fetched_utc_ns=1
    )
    assert marks.ticks == (rest_tick,)
    with pytest.raises(ValueError, match="twice"):
        BookTopBatch(
            venue=ContractVenue.USD_M,
            tops=(rest_top, rest_top),
            rejected_rows=0,
            fetched_utc_ns=1,
        )
    with pytest.raises(ValueError, match="twice"):
        MarkPriceBatch(
            venue=ContractVenue.USD_M,
            ticks=(rest_tick, rest_tick),
            rejected_rows=0,
            fetched_utc_ns=1,
        )
    with pytest.raises(ValueError, match="source REST"):
        BookTopBatch(
            venue=ContractVenue.USD_M, tops=(book_top(),), rejected_rows=0, fetched_utc_ns=1
        )
    with pytest.raises(ValueError, match="source REST"):
        MarkPriceBatch(
            venue=ContractVenue.USD_M, ticks=(mark_tick(),), rejected_rows=0, fetched_utc_ns=1
        )
    with pytest.raises(ValueError, match="rejected_rows"):
        BookTopBatch(venue=ContractVenue.USD_M, tops=(), rejected_rows=-1, fetched_utc_ns=1)


# --- the listing ---------------------------------------------------------------------------------


def test_the_captured_usd_m_listing_answers_by_symbol_and_family() -> None:
    listing = captured_listing("fapi")
    assert listing.venue is ContractVenue.USD_M
    assert len(listing.records) == 35
    btc = listing.get("BTCUSDT")
    assert btc is not None
    assert btc.symbol == "BTCUSDT"
    assert listing.get("BTCUSD_PERP") is None
    assert listing.get("") is None
    quarterlies = listing.by_family(ContractFamily.QUARTERLY_DELIVERY)
    assert [r.symbol for r in quarterlies] == [
        "BTCUSDT_261225",
        "ETHUSDT_261225",
        "BTCUSDT_270326",
        "ETHUSDT_270326",
    ]
    assert listing.by_family(ContractFamily.COIN_M_PERPETUAL) == ()
    assert "GAIBUSDT" not in {r.symbol for r in listing.trading()}
    assert "BTCUSDT" in {r.symbol for r in listing.trading()}
    assert listing.listed_symbols == {r.symbol for r in listing.records}


def test_the_captured_coin_m_listing_has_20_perpetuals_and_10_quarterlies() -> None:
    listing = captured_listing("dapi")
    assert len(listing.by_family(ContractFamily.COIN_M_PERPETUAL)) == 20
    assert len(listing.by_family(ContractFamily.COIN_M_DELIVERY)) == 10
    assert len(listing.trading()) == 30
    counts = listing.counts()
    assert counts[(ContractFamily.COIN_M_PERPETUAL, "TRADING")] == 20
    assert counts[(ContractFamily.COIN_M_DELIVERY, "TRADING")] == 10


def test_a_skipped_symbol_counts_as_listed_but_has_no_record() -> None:
    listing = Listing(
        venue=ContractVenue.USD_M,
        records=(make_record(),),
        fetched_utc_ns=FETCHED_UTC_NS,
        skipped_symbols=("BROKENUSDT",),
    )
    assert listing.get("BROKENUSDT") is None
    assert listing.listed_symbols == {"BTCUSDT", "BROKENUSDT"}
    assert [r.symbol for r in listing.trading()] == ["BTCUSDT"]


def test_an_empty_listing_is_valid() -> None:
    listing = Listing(venue=ContractVenue.COIN_M, records=(), fetched_utc_ns=1)
    assert listing.listed_symbols == frozenset()
    assert listing.trading() == ()
    assert dict(listing.counts()) == {}


def test_the_counts_split_by_family_and_raw_status() -> None:
    listing = Listing(
        venue=ContractVenue.USD_M,
        records=(
            make_record(),
            make_record(symbol="ETHUSDT", pair="ETHUSDT", base_asset="ETH"),
            make_record(symbol="OLDUSDT", pair="OLDUSDT", base_asset="OLD", status_raw="SETTLING"),
            make_record(symbol="NEWUSDT", pair="NEWUSDT", base_asset="NEW", status_raw="WEIRD"),
        ),
        fetched_utc_ns=FETCHED_UTC_NS,
    )
    assert dict(listing.counts()) == {
        (ContractFamily.CRYPTO_PERPETUAL, "TRADING"): 2,
        (ContractFamily.CRYPTO_PERPETUAL, "SETTLING"): 1,
        (ContractFamily.CRYPTO_PERPETUAL, "WEIRD"): 1,
    }
    assert [r.symbol for r in listing.trading()] == ["BTCUSDT", "ETHUSDT"]


@pytest.mark.parametrize(
    "build",
    [
        lambda: Listing(
            venue=ContractVenue.USD_M, records=(make_record(), make_record()), fetched_utc_ns=1
        ),
        lambda: Listing(venue=ContractVenue.COIN_M, records=(make_record(),), fetched_utc_ns=1),
        lambda: Listing(
            venue=ContractVenue.USD_M,
            records=(make_record(),),
            fetched_utc_ns=1,
            skipped_symbols=("BTCUSDT",),
        ),
        lambda: Listing(
            venue=ContractVenue.USD_M, records=(), fetched_utc_ns=1, skipped_symbols=("A", "A")
        ),
        lambda: Listing(venue=ContractVenue.USD_M, records=(), fetched_utc_ns=0),
        lambda: Listing.model_validate(
            {"venue": ContractVenue.USD_M, "records": (), "fetched_utc_ns": 1, "extra": 1}
        ),
    ],
)
def test_a_listing_that_no_exchange_could_make_is_refused(build: Any) -> None:
    with pytest.raises(ValidationError):
        build()


def test_a_listing_is_frozen() -> None:
    listing = captured_listing("dapi")
    with pytest.raises(ValidationError):
        listing.venue = ContractVenue.USD_M  # type: ignore[misc]


# --- the symbol snapshot -------------------------------------------------------------------------


def test_a_snapshot_pairs_each_component_with_its_received_reading() -> None:
    record = make_record()
    empty = SymbolSnapshot(record=record)
    assert empty.book_state is BookState.EMPTY
    assert empty.top is None
    assert empty.top_throttled is False
    full = SymbolSnapshot(
        record=record,
        top=book_top(),
        top_received_mono_ns=RECEIVED,
        top_throttled=True,
        mark=mark_tick(),
        mark_received_mono_ns=RECEIVED + 1,
        session=SessionState(
            group=SessionGroup.EQUITY, session_type=SessionType.NO_TRADING, start_ms=1, end_ms=2
        ),
        session_received_mono_ns=RECEIVED + 2,
        book_state=BookState.SYNCED,
        book_last_update_id=11_781_078_308_680,
    )
    assert full.top_throttled
    assert full.book_state is BookState.SYNCED


@pytest.mark.parametrize(
    "overrides",
    [
        {"top": book_top()},  # a top without its reading
        {"top_received_mono_ns": 1},  # a reading without its top
        {"mark": mark_tick()},
        {"mark_received_mono_ns": 1},
        {"top": book_top(symbol="ETHUSDT"), "top_received_mono_ns": 1},
        {"mark": mark_tick(symbol="ETHUSDT"), "mark_received_mono_ns": 1},
        {"top": book_top(), "top_received_mono_ns": -1},
        {"book_last_update_id": True},
    ],
)
def test_a_snapshot_that_does_not_hang_together_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\S"):
        SymbolSnapshot(record=make_record(), **overrides)


def test_a_snapshot_is_frozen_slotted_and_cannot_be_edited_in_place() -> None:
    snapshot = SymbolSnapshot(record=make_coin_m_record(symbol="BTCUSD_PERP"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        snapshot.top = None  # type: ignore[misc]
    assert not hasattr(snapshot, "__dict__")
    replaced = dataclasses.replace(
        snapshot, top=book_top(symbol="BTCUSD_PERP"), top_received_mono_ns=RECEIVED
    )
    assert snapshot.top is None
    assert replaced.top is not None


# --- surface and purity --------------------------------------------------------------------------


def test_no_price_or_quantity_field_is_a_float() -> None:
    for model in (BookTop, MarkPriceTick, KlineBar):
        hints = typing.get_type_hints(model)
        for name, hint in hints.items():
            assert "float" not in repr(hint), (model.__name__, name)
    assert typing.get_type_hints(BookTop)["bid"] is Decimal
    assert typing.get_type_hints(MarkPriceTick)["mark"] is Decimal
    assert typing.get_type_hints(KlineBar)["volume"] is Decimal


def test_the_module_does_no_io_reads_no_clock_and_imports_only_l0() -> None:
    imported = imported_modules(MODELS)
    roots = {name.split(".")[0] for name in imported}
    assert not roots & IO_ROOTS
    assert "trader" not in roots
    text = MODELS.read_text(encoding="utf-8")
    assert "now_utc_ns" not in text
    assert "monotonic_ns" not in text


def test_a_listing_equals_a_copy_whether_or_not_its_index_was_used() -> None:
    used = captured_listing("dapi")
    fresh = captured_listing("dapi")
    assert used.get("BTCUSD_PERP") is not None  # builds the cached index of `used` only
    assert used == fresh
    assert used.model_dump() == fresh.model_dump()
    assert hash(used.records) == hash(fresh.records)
