"""``GET /fapi/v1/ticker/bookTicker`` without a symbol: parser, adapter method, budget, loopback.

The shape is that of Binance's own OpenAPI schema for the USD-M futures REST API (operation
``symbolOrderBookTicker``, read 2026-10-10): an array with one object per symbol when the symbol
is omitted; ``symbol``, ``bidPrice``, ``bidQty``, ``askPrice``, ``askQty`` as strings and ``time``
as an integer; weight 2 with a symbol and 5 without; the used-weight header of this endpoint is
documented as inaccurate (BX-RL-02). Every value in the tests is SYNTHETIC except the one documented
example row, which is typed from the schema.
"""

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import LoopbackRig, ScriptedRig, run_loopback, scripted_rig
from tests.unit.binance_read.scripted import query_of, response
from trader.adapters.base import ReadOnlyAdapterView
from trader.adapters.binance.endpoints import BOOK_TICKER, EXCHANGE_INFO, HostKind
from trader.adapters.binance.parse_market import (
    BOOK_ROW_NOTES_MAX,
    parse_book_tickers,
)
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.exchange_models import BookTicker
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

AS_OF = 1_791_504_000_000_000_000
BOOK = "/fapi/v1/ticker/bookTicker"
WEIGHT_HEADER = "X-MBX-USED-WEIGHT-1M"
CANARY = "CANARY-3b9e41c77d20-NOT-IN-A-NOTE"
NOTE_NAME_CHARS = 80
"""The most characters of a row's symbol a note shows (typed here, not read from the parser)."""

DOCUMENTED_EXAMPLE = {
    "symbol": "BTCUSDT",
    "bidPrice": "4.00000000",
    "bidQty": "431.00000000",
    "askPrice": "4.00000200",
    "askQty": "9.00000000",
    "time": 1589437530011,
}
"""The example row of the schema (typed from it; the values are the schema's, not a market)."""


def row(symbol: Any = "ABCUSDT", **overrides: Any) -> dict[str, Any]:
    """A valid row (``symbol`` may be given a wrong type on purpose)."""
    return fixtures.book_ticker_row(symbol, **overrides)


# --- the parser ---------------------------------------------------------------------------------


def test_the_documented_example_row_parses_exactly() -> None:
    parsed = parse_book_tickers([DOCUMENTED_EXAMPLE], AS_OF)
    assert parsed.skipped == ()
    (first,) = parsed.book.rows
    assert first == BookTicker(
        symbol="BTCUSDT",
        bid_price=Decimal("4.00000000"),
        bid_quantity=Decimal("431.00000000"),
        ask_price=Decimal("4.00000200"),
        ask_quantity=Decimal("9.00000000"),
        time_ms=1589437530011,
    )
    assert str(first.ask_price) == "4.00000200"  # a Decimal, with the digits of the text
    assert parsed.book.as_of_utc_ns == AS_OF


def test_every_row_is_kept_in_the_order_of_the_answer() -> None:
    parsed = parse_book_tickers(fixtures.book_ticker_body("CCCUSDT", "AAAUSDT", "BBBUSDT"), AS_OF)
    assert [item.symbol for item in parsed.book.rows] == ["CCCUSDT", "AAAUSDT", "BBBUSDT"]
    assert parsed.skipped == ()


def test_unknown_fields_are_tolerated_and_dropped() -> None:
    extra = row("ABCUSDT", lastUpdateId=9, newField={"a": [1, 2]}, E=1, T=2)
    parsed = parse_book_tickers([extra], AS_OF)
    assert [item.symbol for item in parsed.book.rows] == ["ABCUSDT"]
    assert parsed.skipped == ()


def test_zero_prices_and_quantities_are_valid_rows() -> None:
    """A quiet symbol may report a zero side; that is data, not a malformed row."""
    zero = row("ABCUSDT", bidPrice="0.00000000", bidQty="0.000", askPrice="0", askQty="0")
    parsed = parse_book_tickers([zero], AS_OF)
    assert parsed.book.rows[0].bid_price == 0
    assert parsed.skipped == ()


def test_non_ascii_symbols_are_kept() -> None:
    """BX-ENV-07: some real symbols are not ASCII."""
    parsed = parse_book_tickers([row("币安人生USDT")], AS_OF)
    assert parsed.book.rows[0].symbol == "币安人生USDT"


BAD_ROWS = {
    "not_an_object_text": "ABCUSDT",
    "not_an_object_number": 7,
    "not_an_object_null": None,
    "not_an_object_list": [row("ZZZUSDT")],
    "missing_symbol": {k: v for k, v in row().items() if k != "symbol"},
    "empty_symbol": row(symbol=""),
    "symbol_not_text": row(symbol=123),
    "symbol_lower_case": row(symbol="abcusdt"),
    "symbol_with_space": row(symbol="ABC USDT"),
    "symbol_with_control": row(symbol="ABC\x1b[31mUSDT"),
    "missing_bid_price": {k: v for k, v in row().items() if k != "bidPrice"},
    "missing_bid_qty": {k: v for k, v in row().items() if k != "bidQty"},
    "missing_ask_price": {k: v for k, v in row().items() if k != "askPrice"},
    "missing_ask_qty": {k: v for k, v in row().items() if k != "askQty"},
    "missing_time": {k: v for k, v in row().items() if k != "time"},
    "empty_price_text": row(bidPrice=""),
    "price_not_a_number": row(bidPrice=CANARY),
    "price_negative": row(askPrice="-1.5"),
    "price_nan_text": row(bidPrice="NaN"),
    "price_infinity_text": row(bidPrice="Infinity"),
    "price_a_float": row(bidPrice=100.1),
    "price_a_bool": row(bidPrice=True),
    "quantity_a_list": row(askQty=["1"]),
    "time_text": row(time="1589437530011"),
    "time_a_float": row(time=1.5),
    "time_a_bool": row(time=True),
    "time_negative": row(time=-1),
    "time_null": row(time=None),
}


@pytest.mark.parametrize("name", sorted(BAD_ROWS))
def test_a_malformed_row_is_left_out_and_noted_never_a_crash(name: str) -> None:
    body = [row("GOODUSDT"), BAD_ROWS[name], row("FINEUSDT")]
    parsed = parse_book_tickers(body, AS_OF)
    assert [item.symbol for item in parsed.book.rows] == ["GOODUSDT", "FINEUSDT"]
    (note,) = parsed.skipped
    assert CANARY not in note  # a note names a location and a reason, never a value
    assert "\x1b" not in note
    assert note.count("(") == 1  # "name (location:reason)"


def test_a_note_names_the_symbol_when_it_is_readable_and_the_row_number_when_not() -> None:
    body = [row("GOODUSDT"), row("BADUSDT", bidPrice="x"), "garbage"]
    parsed = parse_book_tickers(body, AS_OF)
    assert parsed.skipped[0].startswith("BADUSDT (bookTicker.bid_price:")
    assert parsed.skipped[1].startswith("row 2 (bookTicker[2]:not_an_object")


def test_a_second_row_of_a_symbol_is_left_out_and_the_first_is_kept() -> None:
    body = [row("ABCUSDT", bidPrice="1"), row("XYZUSDT"), row("ABCUSDT", bidPrice="2")]
    parsed = parse_book_tickers(body, AS_OF)
    assert [(item.symbol, item.bid_price) for item in parsed.book.rows] == [
        ("ABCUSDT", Decimal(1)),
        ("XYZUSDT", Decimal("100.10")),
    ]
    assert parsed.skipped == ("ABCUSDT (bookTicker.symbol:duplicate_symbol)",)


def test_a_symbol_of_hostile_text_cannot_drive_the_terminal_through_a_note() -> None:
    parsed = parse_book_tickers(
        [row("GOODUSDT"), row("EVIL\x1b]0;pwn\x07USDT", bidPrice="x")], AS_OF
    )
    (note,) = parsed.skipped
    assert "\x1b" not in note
    assert "\x07" not in note
    assert note.startswith("EVIL?]0;pwn?USDT (")


def test_a_symbol_of_thousands_of_characters_is_cut_to_80_in_a_note() -> None:
    """Review J05: the name is exchange-controlled text that goes into READ NOTES (up to 256)."""
    parsed = parse_book_tickers([row("A" * 1000, bidPrice="x"), row("OKUSDT")], AS_OF)
    (note,) = parsed.skipped
    name, separator, reason = note.partition(" (")
    assert name == "A" * NOTE_NAME_CHARS
    assert separator  # "name (location:reason)"
    assert reason.startswith("bookTicker.symbol:")  # a symbol that long is no symbol
    assert len(note) < 2 * NOTE_NAME_CHARS
    # the cut is made after the printable filter, so a long hostile name is both clean and short
    hostile = parse_book_tickers([row("\x1b" * 1000, bidPrice="x"), row("OKUSDT")], AS_OF)
    assert hostile.skipped[0].partition(" (")[0] == "?" * NOTE_NAME_CHARS


def test_a_name_of_exactly_80_characters_is_kept_whole() -> None:
    whole = "B" * NOTE_NAME_CHARS
    parsed = parse_book_tickers([row(whole, bidPrice="x"), row("OKUSDT")], AS_OF)
    assert parsed.skipped[0].partition(" (")[0] == whole


def test_the_notes_are_a_bounded_sample() -> None:
    body = [
        row("GOODUSDT"),
        *(row(f"BAD{n}USDT", bidPrice="x") for n in range(BOOK_ROW_NOTES_MAX + 40)),
    ]
    parsed = parse_book_tickers(body, AS_OF)
    assert len(parsed.book.rows) == 1
    assert len(parsed.skipped) == BOOK_ROW_NOTES_MAX


@pytest.mark.parametrize(
    ("raw", "location", "reason"),
    [
        ({"symbol": "ABCUSDT", "bidPrice": "1"}, "bookTicker", "not_an_array"),  # the single form
        ("text", "bookTicker", "not_an_array"),
        (None, "bookTicker", "not_an_array"),
        (7, "bookTicker", "not_an_array"),
        ([], "bookTicker", "none_parsed"),
        (["x", 1, None], "bookTicker", "none_parsed"),
        ([row(bidPrice="x")], "bookTicker", "none_parsed"),
    ],
)
def test_an_answer_that_is_not_a_book_is_a_parse_failure(
    raw: object, location: str, reason: str
) -> None:
    with pytest.raises(ParseFailure) as raised:
        parse_book_tickers(raw, AS_OF)
    assert (raised.value.location, raised.value.reason) == (location, reason)


# --- the endpoint row ---------------------------------------------------------------------------


def test_the_endpoint_row_has_the_documented_weights_and_is_public() -> None:
    assert BOOK_TICKER.path == BOOK
    assert (BOOK_TICKER.weight(symbol_given=True), BOOK_TICKER.weight(symbol_given=False)) == (2, 5)
    assert not BOOK_TICKER.signed
    assert BOOK_TICKER.host is HostKind.FUTURES
    assert BOOK_TICKER.weight_header_reliable is False
    assert EXCHANGE_INFO.weight_header_reliable is True
    assert "OpenAPI" in BOOK_TICKER.source  # where the shape and the weights were re-read
    assert fixtures.DOCUMENTED_WEIGHTS[BOOK] == (2, 5)


# --- the adapter method (scripted answers, no socket) -------------------------------------------


def test_the_read_needs_no_key_and_no_clock_offset_and_sends_one_plain_get() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(BOOK, response(fixtures.book_ticker_body("AAAUSDT", "BBBUSDT")))
        adapter = rig.adapter(signed=False)
        book = await adapter.book_tickers()
        assert {item.symbol for item in book.rows} == {"AAAUSDT", "BBBUSDT"}
        (request,) = rig.transport.requests
        assert request.path == BOOK
        assert request.method.value == "GET"
        assert query_of(request) == {}  # no symbol: the whole book; no timestamp, no signature
        assert not any(name.lower() == "x-mbx-apikey" for name, _ in request.headers)

    asyncio.run(scenario())


def test_the_whole_book_is_charged_five_to_the_futures_budget() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(BOOK, response(fixtures.book_ticker_body()))
        adapter = rig.adapter(signed=False)
        before = adapter.budget_snapshots()[HostKind.FUTURES].own_in_window
        await adapter.book_tickers()
        after = adapter.budget_snapshots()[HostKind.FUTURES]
        assert after.own_in_window - before == 5
        assert after.used_estimate >= 5

    asyncio.run(scenario())


def test_the_book_shares_the_pool_with_every_other_read() -> None:
    """Cap 8 (limit 10, fraction 0.8): a time read (1) and one book (5) fit, a second book not."""

    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(BOOK, response(fixtures.book_ticker_body()))
        adapter = rig.adapter(signed=False, ip_weight_limit_per_minute=10, ip_weight_fraction=0.8)
        await adapter.server_time_ms()
        await adapter.book_tickers()
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.book_tickers()
        assert raised.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert raised.value.outcome.rule == "local:weight_cap"
        assert rig.transport.paths().count(BOOK) == 1  # the refused read was never sent

    asyncio.run(scenario())


def test_a_429_on_the_book_throttles_the_next_read_like_any_other_read() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(
            BOOK,
            response(fixtures.error_body(-1003), status=429, headers=[("Retry-After", "30")]),
        )
        adapter = rig.adapter(signed=False)
        with pytest.raises(ExchangeReadError) as first:
            await adapter.book_tickers()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert first.value.outcome.retry_after_s == 30
        with pytest.raises(ExchangeReadError) as second:
            await adapter.server_time_ms()
        assert second.value.outcome.rule == "local:throttle_active"

    asyncio.run(scenario())


def test_a_418_on_the_book_bans_every_host() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(BOOK, response(fixtures.error_body(-1003), status=418))
        adapter = rig.adapter(signed=False)
        with pytest.raises(ExchangeReadError):
            await adapter.book_tickers()
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].banned_until_mono_ns is not None
        assert snapshots[HostKind.SPOT].banned_until_mono_ns is not None

    asyncio.run(scenario())


# --- the used-weight header of this endpoint is not adopted (BX-RL-02) --------------------------


async def _with_header(rig: ScriptedRig, path: str, body: object, value: str) -> None:
    rig.transport.on(path, response(body, headers=[(WEIGHT_HEADER, value)]))


def test_the_inaccurate_weight_header_of_the_book_is_neither_adopted_nor_counted_missing() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        await _with_header(rig, BOOK, fixtures.book_ticker_body(), "1")
        adapter = rig.adapter(signed=False)
        await adapter.book_tickers()
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.observed_used is None
        assert snapshot.own_in_window == 5
        assert snapshot.missing_weight_headers == 0
        assert snapshot.unreadable_weight_headers == 0

    asyncio.run(scenario())


def test_the_book_does_not_overwrite_the_counter_an_accurate_read_reported() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        await _with_header(rig, "/fapi/v1/exchangeInfo", fixtures.exchange_info_body(), "700")
        await _with_header(rig, BOOK, fixtures.book_ticker_body(), "3")
        adapter = rig.adapter(signed=False)
        await adapter.exchange_info()
        assert adapter.budget_snapshots()[HostKind.FUTURES].observed_used == 700
        await adapter.book_tickers()
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.observed_used == 700  # the book's "3" is ignored
        assert snapshot.used_estimate == 705  # the counter of the accurate read plus the book's 5

    asyncio.run(scenario())


def test_an_accurate_header_is_still_adopted_on_every_other_endpoint() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        await _with_header(rig, "/fapi/v1/exchangeInfo", fixtures.exchange_info_body(), "42")
        adapter = rig.adapter(signed=False)
        await adapter.exchange_info()
        assert adapter.budget_snapshots()[HostKind.FUTURES].observed_used == 42

    asyncio.run(scenario())


# --- failures are errors, never an empty book ---------------------------------------------------


@pytest.mark.parametrize("status", [500, 502, 503])
def test_a_server_error_is_an_error_not_an_empty_book(status: int) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(BOOK, response(b"", status=status))
        with pytest.raises(ExchangeReadError) as raised:
            await rig.adapter(signed=False).book_tickers()
        assert raised.value.operation == "book_ticker"

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("payload", "rule"),
    [
        (b"not json", "parse:json"),
        (b'{"symbol": "ABCUSDT"}', "parse:bookTicker:not_an_array"),
        (b"[]", "parse:bookTicker:none_parsed"),
        (b'[{"symbol": "ABCUSDT"}]', "parse:bookTicker:none_parsed"),
    ],
)
def test_an_answer_that_is_no_book_is_indeterminate(payload: bytes, rule: str) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(BOOK, response(payload))
        with pytest.raises(ExchangeReadError) as raised:
            await rig.adapter(signed=False).book_tickers()
        assert raised.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert raised.value.outcome.rule == rule

    asyncio.run(scenario())


def test_a_closed_adapter_refuses_the_read_and_sends_nothing() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(signed=False)
        await adapter.close()
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.book_tickers()
        assert raised.value.outcome.rule == "local:adapter_closed"
        assert rig.transport.requests == []

    asyncio.run(scenario())


# --- what the read noticed ----------------------------------------------------------------------


def test_rows_left_out_reach_the_diagnostics_and_the_next_failed_read_clears_them() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        body = [row("GOODUSDT"), row("BADUSDT", askQty="x")]
        rig.transport.on(BOOK, response(body))
        adapter = rig.adapter(signed=False)
        assert adapter.diagnostics().skipped_book_rows == ()
        await adapter.book_tickers()
        notes = adapter.diagnostics().skipped_book_rows
        assert len(notes) == 1
        assert notes[0].startswith("BADUSDT (bookTicker.ask_quantity:")
        rig.transport.on(BOOK, response(b"", status=500))
        with pytest.raises(ExchangeReadError):
            await adapter.book_tickers()
        assert adapter.diagnostics().skipped_book_rows == ()  # a stale note would mislead

    asyncio.run(scenario())


def test_the_read_only_view_delegates_the_book() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(BOOK, response(fixtures.book_ticker_body("AAAUSDT")))
        view = ReadOnlyAdapterView(rig.adapter(signed=False))
        book = await view.book_tickers()
        assert [item.symbol for item in book.rows] == ["AAAUSDT"]

    asyncio.run(scenario())


# --- on the wire (real stdlib transport, loopback fake) -----------------------------------------


def test_the_book_is_read_over_a_real_connection_and_weighs_five() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond(BOOK, fixtures.book_ticker_body("AAAUSDT", "BBBUSDT", "CCCUSDT"))
        adapter = rig.adapter(signed=False)
        book = await adapter.book_tickers()
        assert [item.symbol for item in book.rows] == ["AAAUSDT", "BBBUSDT", "CCCUSDT"]
        (request,) = rig.futures.requests_for(BOOK)
        assert request.method == "GET"
        assert request.query == {}
        assert not request.has_api_key_header
        assert rig.futures.used_weight == 5  # the fake counts by the documented table
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.own_in_window == 5
        assert snapshot.observed_used is None  # its header is not adopted
        assert rig.futures.methods_seen() == {"GET"}

    run_loopback(scenario)
