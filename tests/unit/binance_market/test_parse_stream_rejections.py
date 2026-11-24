"""What the stream decoder refuses, what it tolerates, and that it never raises (task T7).

Every table starts from a CAPTURED frame (tests/unit/binance_market/data) and breaks ONE thing, so a
refusal is the fault of that one thing. The decoder's contract is the closed ``DecodedFrame`` type:
a frame it cannot use is ``MalformedFrame`` (counted by the caller), a well-formed frame of a
kind it does not read is ``UnknownEvent``, and nothing is ever raised or silently skipped.
"""

import json
import random
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_market.support import (
    bare,
    data_object,
    dump,
    edited,
    envelope,
    load_samples,
    text_of,
    with_stream,
    without,
)
from trader.adapters.binance import parse_stream
from trader.adapters.binance.parse_stream import (
    MAX_DECIMAL_CHARS,
    MAX_REJECTED_FRACTION,
    REASON_AMBIGUOUS,
    REASON_ARRAY_SHAPE,
    REASON_BAD_DATA,
    REASON_BAD_REPLY_ITEM,
    REASON_BAD_STREAM,
    REASON_MISMATCH_EVENT,
    REASON_MISMATCH_SYMBOL,
    REASON_NO_ENVELOPE,
    REASON_NOT_JSON,
    REASON_NOT_OBJECT,
    REASON_NOT_TEXT,
    REASON_TOO_MANY_REJECTED,
    REASON_UNRECOGNISED,
    UNREADABLE_ERROR_CODE,
    BinanceStreamDecoder,
)
from trader_domain.market_models import MAX_SAMPLE_CHARS, MAX_SAMPLES, SessionType
from trader_domain.market_ports import (
    BookTopEvent,
    ControlReply,
    ControlReplyKind,
    DecodedFrame,
    DepthEvent,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    SessionEvent,
    UnknownEvent,
)
from trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents

DECODER = BinanceStreamDecoder()
REASON_NO_EVENT_TYPE_TEXT = "event type is missing"
BOOK = "usdm_perp_book_ticker"
DEPTH = "quarterly_depth"
MARK = "usdm_perp_mark_price"
KLINE = "usdm_perp_kline_closed"
SESSION = "session_EquityUpdate"
WRONG_TYPES: list[Any] = [True, 0, 1.5, [], {}]
"""Values of a type no field of a frame has (a bool, a number, an array, an object)."""
ALL_KINDS = (
    AggregateTradeEvent,
    Ticker24hEvents,
    BookTopEvent,
    ControlReply,
    DepthEvent,
    KlineEvent,
    MalformedFrame,
    MarkPriceEvents,
    SessionEvent,
    UnknownEvent,
)


def malformed(text: Any, reason: str | None = None, stream: str | None = None) -> MalformedFrame:
    """Decode ``text`` and require a ``MalformedFrame`` (with the reason and stream if given)."""
    result = DECODER.decode(text)
    assert isinstance(result, MalformedFrame), result
    if reason is not None:
        assert result.reason == reason
        assert result.stream == stream
    assert len(result.sample) <= MAX_SAMPLE_CHARS
    assert result.sample.isprintable()
    assert len(result.reason) <= MAX_SAMPLE_CHARS
    return result


def decoded(text: str) -> DecodedFrame:
    return DECODER.decode(text)


# --- the frame as a whole -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "{",
        "}",
        "nul",
        "{'a': 1}",
        "NaN",
        "Infinity",
        "-Infinity",
        "[1,2",
        "\x00",
        '{"a":1} x',
        '{"a":1}{"b":2}',
        '{"stream":"x"',
        "<html>404</html>",
        '{"stream":"btcusdt@bookTicker","data":{"E":NaN}}',
        '{"stream":"btcusdt@bookTicker","data":{"E":Infinity}}',
        pytest.param('{"x":' + "9" * 5000 + "}", id="integer-with-5000-digits"),
        pytest.param('{"x":' + "[" * 100_000 + "]" * 100_000 + "}", id="nested-100000-deep"),
    ],
)
def test_text_that_is_not_json_is_malformed(text: str) -> None:
    malformed(text, REASON_NOT_JSON)


@pytest.mark.parametrize(
    "text", ["null", "true", "123", "1.5", '"text"', "[]", "[1]", '[{"e":"markPriceUpdate"}]']
)
def test_json_that_is_not_an_object_is_malformed(text: str) -> None:
    malformed(text, REASON_NOT_OBJECT)


@pytest.mark.parametrize("value", [None, 5, 1.5, True, b"{}", bytearray(b"{}"), ["x"], {"a": 1}])
def test_input_that_is_not_text_is_malformed_and_never_an_exception(value: Any) -> None:
    result = malformed(value, REASON_NOT_TEXT)
    assert result.sample == ""


def test_a_frame_that_is_neither_a_data_frame_nor_a_reply_is_malformed() -> None:
    malformed("{}", REASON_UNRECOGNISED)
    malformed('{"a":1,"b":[2]}', REASON_UNRECOGNISED)
    malformed('{"id":1}', REASON_UNRECOGNISED)


def test_a_frame_with_a_stream_and_a_reply_is_ambiguous_and_malformed() -> None:
    malformed('{"stream":"btcusdt@bookTicker","result":null,"id":1}', REASON_AMBIGUOUS)
    malformed('{"stream":"x","error":{"code":1,"msg":"m"},"id":1}', REASON_AMBIGUOUS)


@pytest.mark.parametrize(
    "sample_id",
    [
        BOOK,
        DEPTH,
        MARK,
        KLINE,
        SESSION,
        "all_book_ticker_coinm",
        "coinm_dstream_depth",
        "chinese_book_ticker",
    ],
)
def test_a_data_frame_without_the_stream_envelope_is_malformed(sample_id: str) -> None:
    """The raw ``/ws`` form carries no stream name; the program asks for the combined form only."""
    malformed(bare(text_of(sample_id)), REASON_NO_ENVELOPE)


@pytest.mark.parametrize("stream", ["", " ", "a b", "a\nb", "a\tb", "x" * 129, 5, None, ["x"], {}])
def test_an_unusable_stream_name_makes_the_frame_malformed_without_a_stream(stream: Any) -> None:
    text = dump({"stream": stream, "data": data_object(text_of(BOOK))})
    malformed(text, REASON_BAD_STREAM, None)


@pytest.mark.parametrize("data", [None, 5, "x", True, 1.5])
def test_data_that_is_neither_an_object_nor_an_array_is_malformed_and_keeps_the_stream(
    data: Any,
) -> None:
    malformed(envelope("btcusdt@bookTicker", data), REASON_BAD_DATA, "btcusdt@bookTicker")
    malformed('{"stream":"btcusdt@bookTicker"}', REASON_BAD_DATA, "btcusdt@bookTicker")


def test_the_sample_of_a_malformed_frame_is_printable_and_short_whatever_the_frame_holds() -> None:
    result = malformed("\x00\x01\x02" + "x" * 500 + "\u2028")
    assert len(result.sample) == MAX_SAMPLE_CHARS
    assert result.sample.endswith("...")
    assert "\x00" not in result.sample
    chinese = malformed("币安人生" * 60)
    assert chinese.sample.startswith("币安人生")


# --- control replies ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "request_id"),
    [
        ('{"result":null,"id":0}', 0),
        ('{"result":null,"id":7}', 7),
        ('{"result":null,"id":9223372036854775807}', 2**63 - 1),
        ('{"result":null,"id":9223372036854775808}', None),
        ('{"result":null,"id":-1}', None),
        ('{"result":null,"id":1.5}', None),
        ('{"result":null,"id":true}', None),
        ('{"result":null,"id":"7"}', None),
        ('{"result":null,"id":[1]}', None),
        ('{"result":null,"id":{"a":1}}', None),
        ('{"result":null,"id":null}', None),
        ('{"result":null}', None),
    ],
)
def test_the_request_id_of_a_reply_is_an_integer_or_nothing(
    text: str, request_id: int | None
) -> None:
    assert decoded(text) == ControlReply(kind=ControlReplyKind.ACK, request_id=request_id)


@pytest.mark.parametrize(
    "text",
    [
        '{"error":"boom","id":3}',
        '{"error":{},"id":3}',
        '{"error":{"code":"2","msg":"x"},"id":3}',
        '{"error":{"code":true,"msg":5},"id":3}',
        '{"error":{"code":1.5},"id":3}',
        '{"error":null,"id":3}',
        '{"error":[],"id":3}',
        '{"error":0,"id":3}',
    ],
)
def test_an_unreadable_error_member_is_still_an_error_reply_and_never_an_acknowledgement(
    text: str,
) -> None:
    result = decoded(text)
    assert isinstance(result, ControlReply)
    assert result.kind is ControlReplyKind.ERROR
    assert result.error_code == UNREADABLE_ERROR_CODE
    assert result.request_id == 3


def test_an_error_reply_keeps_the_code_the_message_and_wins_over_a_result() -> None:
    assert decoded('{"error":{"code":2},"id":1}') == ControlReply(
        kind=ControlReplyKind.ERROR, request_id=1, error_code=2
    )
    both = decoded('{"error":{"code":4,"msg":"Too many subscriptions"},"result":null,"id":5}')
    assert both == ControlReply(
        kind=ControlReplyKind.ERROR,
        request_id=5,
        error_code=4,
        error_message="Too many subscriptions",
    )
    assert decoded('{"error":{"code":-1121,"msg":"Invalid symbol."}}') == ControlReply(
        kind=ControlReplyKind.ERROR,
        request_id=None,
        error_code=-1121,
        error_message="Invalid symbol.",
    )


def test_an_error_message_is_shortened_and_printable() -> None:
    result = decoded(dump({"error": {"code": 3, "msg": "bad\n\x00thing " + "y" * 300}, "id": 1}))
    assert isinstance(result, ControlReply)
    assert len(result.error_message) <= MAX_SAMPLE_CHARS
    assert result.error_message.isprintable()
    assert UNREADABLE_ERROR_CODE not in (2, 4)  # the two codes seen on the wire


@pytest.mark.parametrize(
    "text",
    [
        '{"result":true,"id":1}',
        '{"result":false,"id":1}',
        '{"result":0,"id":1}',
        '{"result":"","id":1}',
        '{"result":"ok","id":1}',
        '{"result":{},"id":1}',
        '{"result":{"a":1},"id":1}',
        '{"result":["a",5],"id":1}',
        '{"result":[null],"id":1}',
        '{"result":[""],"id":1}',
        '{"result":[["a"]],"id":1}',
        dump({"result": ["x" * 129], "id": 1}),
    ],
)
def test_a_result_that_is_not_null_or_a_list_of_names_is_malformed(text: str) -> None:
    malformed(text, REASON_BAD_REPLY_ITEM)


def test_a_listing_of_900_names_decodes_and_keeps_every_name_in_order() -> None:
    names = [f"s{index}usdt@bookTicker" for index in range(900)]
    result = decoded(dump({"result": names, "id": 31}))
    assert result == ControlReply(
        kind=ControlReplyKind.LISTING, request_id=31, streams=tuple(names)
    )


def test_a_reply_is_never_wrapped_so_a_wrapped_one_is_not_a_reply() -> None:
    wrapped = envelope("btcusdt@bookTicker", {"result": None, "id": 1})
    result = decoded(wrapped)
    assert isinstance(result, MalformedFrame)
    assert result.reason == REASON_NO_EVENT_TYPE_TEXT
    on_unknown = decoded(envelope("something", {"result": None, "id": 1}))
    assert on_unknown == UnknownEvent(stream="something", event_type=None)


# --- numbers --------------------------------------------------------------------------------------

UNSIGNED_PATHS = [
    (BOOK, ("data", "b")),
    (BOOK, ("data", "B")),
    (BOOK, ("data", "a")),
    (BOOK, ("data", "A")),
    (MARK, ("data", "p")),
    (MARK, ("data", "i")),
    (MARK, ("data", "P")),
    (KLINE, ("data", "k", "o")),
    (KLINE, ("data", "k", "h")),
    (KLINE, ("data", "k", "l")),
    (KLINE, ("data", "k", "c")),
    (KLINE, ("data", "k", "v")),
    (KLINE, ("data", "k", "q")),
    (KLINE, ("data", "k", "V")),
    (KLINE, ("data", "k", "Q")),
]
BAD_NUMBER_TEXTS = [
    "",
    " ",
    " 1",
    "1 ",
    "1\n",
    "\t1",
    "+1",
    "-1",
    "-0",
    "--1",
    "NaN",
    "nan",
    "NAN",
    "Infinity",
    "inf",
    "-inf",
    "1_0",
    "0x10",
    "1.",
    ".5",
    "1,5",
    "1e",
    "1e+",
    "1.2.3",
    "1e5.5",
    "1e999",
    "1e-999",
    "1e31",
    "1" * (MAX_DECIMAL_CHARS + 1),
    "1" * 41,
    "0." + "0" * 40 + "1",
    "\uff11\uff12",
    "\u0663",
    "\u0660.\u0665",
    "1e\uff11",
]
BAD_NUMBER_TYPES = [None, True, False, 0, 1, 5, -1, 1.5, 82784.3, [], {}, ["1"], {"v": "1"}]
GOOD_NUMBER_TEXTS = [
    "0",
    "0.0",
    "0.000",
    "1",
    "82784.30",
    "0.00000001",
    "1e-7",
    "1E+2",
    "1e30",
    "1" + "0" * 30,
]


@pytest.mark.parametrize(("sample_id", "path"), UNSIGNED_PATHS)
def test_a_number_text_that_is_not_strict_decimal_text_is_refused(
    sample_id: str, path: tuple[str, ...]
) -> None:
    base = text_of(sample_id)
    for bad in BAD_NUMBER_TEXTS:
        assert isinstance(decoded(edited(base, path, bad)), MalformedFrame), (path, bad)
    for bad_type in BAD_NUMBER_TYPES:
        assert isinstance(decoded(edited(base, path, bad_type)), MalformedFrame), (path, bad_type)


@pytest.mark.parametrize(("sample_id", "path"), [p for p in UNSIGNED_PATHS if p[0] != KLINE])
def test_a_strict_decimal_text_is_accepted_exactly_as_written(
    sample_id: str, path: tuple[str, ...]
) -> None:
    base = text_of(sample_id)
    for text in GOOD_NUMBER_TEXTS:
        result = decoded(edited(base, path, text))
        assert not isinstance(result, MalformedFrame), (path, text)
        if isinstance(result, BookTopEvent):
            field = {"b": result.top.bid, "B": result.top.bid_qty, "a": result.top.ask}.get(
                path[-1]
            )
            if field is not None:
                assert field == Decimal(text)
                assert field.as_tuple() == Decimal(text).as_tuple()  # the scale is kept


def test_the_funding_rate_is_the_one_signed_number_and_nothing_else_has_a_sign() -> None:
    base = text_of(MARK)
    path = ("data", "r")
    for text in ("-0.00000500", "0.00000000", "-0", "-1", "0.1"):
        result = decoded(edited(base, path, text))
        assert isinstance(result, MarkPriceEvents), text
        assert result.ticks[0].funding_rate == Decimal(text)
    for text in ("+0.1", "--1", "- 1", "-", "-.5", "", "NaN", "-NaN", "-inf", " -1", "1 "):
        assert isinstance(decoded(edited(base, path, text)), MalformedFrame), text
    for bad_type in WRONG_TYPES:
        assert isinstance(decoded(edited(base, path, bad_type)), MalformedFrame), bad_type


def test_a_zero_quantity_text_is_the_number_zero_and_keeps_its_scale() -> None:
    delta_text = text_of("usdm_perp_depth")
    result = decoded(delta_text)
    assert isinstance(result, DepthEvent)
    zeros = [level for level in result.delta.bids + result.delta.asks if level[1] == 0]
    assert len(zeros) == 2
    assert all(quantity.is_zero() and quantity.as_tuple().exponent == -3 for _, quantity in zeros)
    book = decoded(edited(text_of(BOOK), ("data", "B"), "0.000"))
    assert isinstance(book, BookTopEvent)
    assert book.top.bid_qty == 0
    assert not book.top.is_two_sided


def test_a_price_of_zero_and_a_crossed_top_are_carried_for_the_quality_rules_to_judge() -> None:
    zero = decoded(edited(text_of(BOOK), ("data", "b"), "0"))
    assert isinstance(zero, BookTopEvent)
    assert zero.top.bid == 0
    crossed = decoded(
        edited(edited(text_of(BOOK), ("data", "b"), "90000.00"), ("data", "a"), "80000.00")
    )
    assert isinstance(crossed, BookTopEvent)
    assert crossed.top.is_crossed


# --- the strict readers, by themselves ------------------------------------------------------------
# The records the decoder builds (BookTop, DepthDelta, ...) refuse a bad number a second time, so a
# weakened reader would still be caught one layer down. These tests call the readers directly: the
# first line of defence must hold on its own.


def test_the_number_reader_refuses_by_itself_what_the_records_would_refuse_anyway() -> None:
    for text in (
        "NaN",
        "nan",
        "Infinity",
        "-Infinity",
        "inf",
        "1e31",
        "1e-31",
        "1e999",
        "1" * 32,
        "1" * 41,
    ):
        with pytest.raises(ValueError, match="x is"):
            parse_stream._decimal(text, "x")
    for text in ("1" * 31, "1e30", "0." + "0" * 28 + "1", "0.00000001", "0"):
        assert parse_stream._decimal(text, "x") == Decimal(text)
    assert parse_stream._decimal("-0.5", "x", signed=True) == Decimal("-0.5")
    with pytest.raises(ValueError, match="x is"):
        parse_stream._decimal("-0.5", "x")


def test_the_integer_reader_refuses_by_itself_a_bool_a_float_text_and_a_value_out_of_range() -> (
    None
):
    assert parse_stream._int({"k": 5}, "k") == 5
    assert parse_stream._int({"k": 0}, "k") == 0
    bad_ints: list[Any] = [True, False, 1.0, 2.5, "5", None, -1, 2**63, [5], {}]
    for bad in bad_ints:
        with pytest.raises(ValueError, match="k is not an integer"):
            parse_stream._int({"k": bad}, "k")
    with pytest.raises(ValueError, match="k is not an integer"):
        parse_stream._int({}, "k")


def test_the_text_readers_refuse_by_themselves_anything_but_a_non_empty_string() -> None:
    assert parse_stream._text({"k": "BTCUSDT"}, "k") == "BTCUSDT"
    bad_texts: list[Any] = [True, 0, 1.5, None, "", [], {}]
    for bad in bad_texts:
        with pytest.raises(ValueError, match="k is not text"):
            parse_stream._text({"k": bad}, "k")
    assert parse_stream._optional_text({}, "k") is None
    assert parse_stream._optional_text({"k": ""}, "k") == ""
    with pytest.raises(ValueError, match="k is not text"):
        parse_stream._optional_text({"k": None}, "k")


# --- integers -------------------------------------------------------------------------------------

INT_PATHS = [
    (BOOK, ("data", "u")),
    (BOOK, ("data", "E")),
    (BOOK, ("data", "T")),
    (DEPTH, ("data", "U")),
    (DEPTH, ("data", "u")),
    (DEPTH, ("data", "pu")),
    (DEPTH, ("data", "E")),
    (DEPTH, ("data", "T")),
    (MARK, ("data", "T")),
    (MARK, ("data", "E")),
    (KLINE, ("data", "E")),
    (KLINE, ("data", "k", "t")),
    (KLINE, ("data", "k", "T")),
    (KLINE, ("data", "k", "n")),
    (SESSION, ("data", "E")),
    (SESSION, ("data", "t")),
    (SESSION, ("data", "T")),
]
BAD_INTS = [
    None,
    True,
    False,
    "1",
    "1.5",
    "",
    1.5,
    1e3,
    -1,
    2**63,
    2**64,
    [],
    {},
    [1],
    {"v": 1},
]


@pytest.mark.parametrize(("sample_id", "path"), INT_PATHS)
def test_an_integer_field_is_a_json_integer_in_range_and_never_a_bool_a_float_or_text(
    sample_id: str, path: tuple[str, ...]
) -> None:
    base = text_of(sample_id)
    for bad in BAD_INTS:
        assert isinstance(decoded(edited(base, path, bad)), MalformedFrame), (path, bad)
    assert isinstance(decoded(without(base, path)), MalformedFrame), path


def test_a_bool_is_never_an_integer() -> None:
    for sample_id, path in INT_PATHS:
        for flag in (True, False):
            assert isinstance(decoded(edited(text_of(sample_id), path, flag)), MalformedFrame)


def test_zero_and_the_int64_maximum_are_integers() -> None:
    top = decoded(edited(edited(text_of(BOOK), ("data", "u"), 0), ("data", "T"), 2**63 - 1))
    assert isinstance(top, BookTopEvent)
    assert (top.top.update_id, top.top.tx_ms) == (0, 2**63 - 1)
    flat = decoded(edited(text_of(MARK), ("data", "T"), 0))
    assert isinstance(flat, MarkPriceEvents)
    assert flat.ticks[0].next_funding_ms == 0


# --- required text, optional keys, the shape of levels --------------------------------------------

REQUIRED_TEXT = [
    (BOOK, ("data", "s")),
    (DEPTH, ("data", "s")),
    (MARK, ("data", "s")),
    (KLINE, ("data", "s")),
]
OPTIONAL_TEXT = [(BOOK, ("data", "ps")), (DEPTH, ("data", "ps"))]
OPTIONAL_INT = [(BOOK, ("data", "st")), (DEPTH, ("data", "st")), (MARK, ("data", "st"))]


@pytest.mark.parametrize(("sample_id", "path"), REQUIRED_TEXT)
def test_a_required_text_field_must_be_present_and_non_empty_text(
    sample_id: str, path: tuple[str, ...]
) -> None:
    base = text_of(sample_id)
    for bad in [*WRONG_TYPES, None, "", ["a"]]:
        assert isinstance(decoded(edited(base, path, bad)), MalformedFrame), (path, bad)
    assert isinstance(decoded(without(base, path)), MalformedFrame)


@pytest.mark.parametrize(
    "symbol", ["BTC USDT", "BTC\tUSDT", "BTC\u200bUSDT", "A" * 65, "\ud800", "BTC\u2028"]
)
def test_a_symbol_with_a_space_a_control_or_format_character_or_too_long_is_refused(
    symbol: str,
) -> None:
    for sample_id in (BOOK, DEPTH, MARK, KLINE):
        assert isinstance(
            decoded(edited(text_of(sample_id), ("data", "s"), symbol)), MalformedFrame
        )


@pytest.mark.parametrize(("sample_id", "path"), OPTIONAL_TEXT)
def test_the_pair_may_be_absent_but_a_present_one_must_be_text(
    sample_id: str, path: tuple[str, ...]
) -> None:
    base = text_of(sample_id)
    absent = decoded(without(base, path))
    assert not isinstance(absent, MalformedFrame)
    assert absent.pair is None if isinstance(absent, BookTopEvent | DepthEvent) else True
    for bad in [None, 5, *WRONG_TYPES]:
        assert isinstance(decoded(edited(base, path, bad)), MalformedFrame), bad


@pytest.mark.parametrize(("sample_id", "path"), OPTIONAL_INT)
def test_the_venue_tag_may_be_absent_but_a_present_one_must_be_an_integer(
    sample_id: str, path: tuple[str, ...]
) -> None:
    base = text_of(sample_id)
    absent = decoded(without(base, path))
    assert not isinstance(absent, MalformedFrame)
    if isinstance(absent, BookTopEvent):
        assert absent.top.venue_tag is None
    bad_tags: list[Any] = [None, True, False, "1", 1.5, -1, [], {}]  # 0 is a valid tag
    for bad in bad_tags:
        assert isinstance(decoded(edited(base, path, bad)), MalformedFrame), bad


def test_the_estimated_settle_price_and_the_funding_rate_may_be_absent() -> None:
    for key in ("P", "r"):
        result = decoded(without(text_of(MARK), ("data", key)))
        assert isinstance(result, MarkPriceEvents)
        tick = result.ticks[0]
        assert (tick.estimated_settle if key == "P" else tick.funding_rate) is None


BAD_LEVEL_SIDES: list[Any] = [
    None,
    5,
    "x",
    {},
    [["1"]],
    [["1", "2", "3"]],
    [[]],
    [["1", 2]],
    [[1, "2"]],
    [["x", "1"]],
    [[None, None]],
    [{"p": "1"}],
    ["1", "2"],
    [["0", "1"]],
    [["-1", "1"]],
    [["1", "-1"]],
    [["1", "1"], ["1", "2"]],
    [["1", ""]],
]


@pytest.mark.parametrize("side", ["b", "a"])
def test_a_side_of_a_depth_event_is_an_array_of_price_quantity_text_pairs(side: str) -> None:
    base = text_of(DEPTH)
    for bad in BAD_LEVEL_SIDES:
        assert isinstance(decoded(edited(base, ("data", side), bad)), MalformedFrame), bad
    assert isinstance(decoded(without(base, ("data", side))), MalformedFrame)


def test_empty_sides_are_a_valid_event_that_only_moves_the_ids() -> None:
    both = edited(edited(text_of(DEPTH), ("data", "b"), []), ("data", "a"), [])
    result = decoded(both)
    assert isinstance(result, DepthEvent)
    assert (result.delta.bids, result.delta.asks) == ((), ())


def test_depth_ids_must_be_ordered_the_way_an_exchange_sends_them() -> None:
    base = text_of(DEPTH)
    data = data_object(base)
    first_id, last_id = data["U"], data["u"]
    for key, value in (("pu", first_id), ("pu", first_id + 5), ("U", last_id + 1)):
        assert isinstance(decoded(edited(base, ("data", key), value)), MalformedFrame), key


# --- the event must match its stream --------------------------------------------------------------


def test_an_event_of_another_type_than_its_stream_is_malformed() -> None:
    pairs = {
        BOOK: "btcusdt@depth@100ms",
        DEPTH: "btcusdt_261225@bookTicker",
        MARK: "btcusdt@kline_1m",
        KLINE: "btcusdt@markPrice@1s",
    }
    for sample_id, stream in pairs.items():
        text = with_stream(text_of(sample_id), stream)
        malformed(text, REASON_MISMATCH_EVENT, stream)
    aggregate = with_stream(text_of(MARK), "!bookTicker")
    malformed(aggregate, REASON_MISMATCH_EVENT, "!bookTicker")


def test_an_event_of_another_kind_on_a_stream_the_catalog_names_is_malformed_not_unknown() -> None:
    stray = envelope("btcusdt@bookTicker", data_object(text_of("unknown_agg_trade_usdm")))
    malformed(stray, REASON_MISMATCH_EVENT, "btcusdt@bookTicker")


@pytest.mark.parametrize("sample_id", [BOOK, DEPTH, MARK, KLINE])
def test_the_symbol_of_the_event_must_be_the_symbol_in_the_stream_name(sample_id: str) -> None:
    stream = load_samples()[sample_id].stream
    assert stream is not None
    text = edited(text_of(sample_id), ("data", "s"), "ETHUSDT")
    if sample_id == KLINE:
        text = edited(text, ("data", "k", "s"), "ETHUSDT")
    malformed(text, REASON_MISMATCH_SYMBOL, stream)


def test_the_aggregate_streams_take_any_symbol() -> None:
    text = edited(text_of("all_book_ticker_usdm"), ("data", "s"), "ANYTHINGUSDT")
    result = decoded(text)
    assert isinstance(result, BookTopEvent)
    assert result.top.symbol == "ANYTHINGUSDT"


def test_a_stream_the_catalog_does_not_name_gives_an_unknown_event_whatever_the_payload() -> None:
    book = data_object(text_of(BOOK))
    for stream in ("btcusdt@depth5@500ms", "BTCUSDT@bookTicker", "btcusdt@x"):
        assert decoded(envelope(stream, book)) == UnknownEvent(
            stream=stream, event_type="bookTicker"
        )
        assert decoded(envelope(stream, {})) == UnknownEvent(stream=stream, event_type=None)
        assert decoded(envelope(stream, {"e": 5})) == UnknownEvent(stream=stream, event_type=None)
        assert decoded(envelope(stream, [])) == UnknownEvent(stream=stream, event_type=None)
        assert decoded(envelope(stream, [book])) == UnknownEvent(
            stream=stream, event_type="bookTicker"
        )
        assert decoded(envelope(stream, [1, 2])) == UnknownEvent(stream=stream, event_type=None)


def test_an_array_on_a_stream_that_sends_objects_is_malformed() -> None:
    row = data_object(text_of(MARK))
    for stream in (
        "btcusdt@bookTicker",
        "btcusdt@markPrice@1s",
        "btcusdt@kline_1m",
        "tradingSession",
    ):
        malformed(envelope(stream, [row]), REASON_ARRAY_SHAPE, stream)


def test_an_object_on_an_array_stream_is_one_tick_and_an_empty_array_is_no_tick() -> None:
    single = decoded(envelope("!markPrice@arr@1s", data_object(text_of(MARK))))
    assert isinstance(single, MarkPriceEvents)
    assert (single.is_array, len(single.ticks)) == (False, 1)
    empty = decoded(envelope("!markPrice@arr@1s", []))
    assert empty == MarkPriceEvents(stream="!markPrice@arr@1s", ticks=(), is_array=True)


# --- kline and session specifics ----------------------------------------------------------------


@pytest.mark.parametrize(
    "interval", ["1s", "1M", "1w", "2m", "", "1H", "kline_1m", " 1m", "1m ", 5, None, True, []]
)
def test_a_kline_interval_outside_the_eight_frames_is_malformed(interval: Any) -> None:
    assert isinstance(decoded(edited(text_of(KLINE), ("data", "k", "i"), interval)), MalformedFrame)


def test_a_kline_whose_interval_is_not_the_one_in_its_stream_name_is_malformed() -> None:
    text = with_stream(text_of(KLINE), "btcusdt@kline_5m")
    malformed(text, None)
    assert isinstance(decoded(text), MalformedFrame)
    ok = decoded(with_stream(edited(text_of(KLINE), ("data", "k", "i"), "5m"), "btcusdt@kline_5m"))
    assert isinstance(ok, KlineEvent)
    assert ok.interval == "5m"


@pytest.mark.parametrize("flag", [None, 0, 1, "true", "false", "x", [], {}, 1.0])
def test_the_closed_flag_is_a_json_boolean(flag: Any) -> None:
    assert isinstance(decoded(edited(text_of(KLINE), ("data", "k", "x"), flag)), MalformedFrame)


def test_the_kline_object_must_be_present_consistent_and_ordered() -> None:
    base = text_of(KLINE)
    for bad in [None, 5, "x", *WRONG_TYPES]:
        assert isinstance(decoded(edited(base, ("data", "k"), bad)), MalformedFrame)
    assert isinstance(decoded(without(base, ("data", "k"))), MalformedFrame)
    assert isinstance(decoded(edited(base, ("data", "k", "s"), "ETHUSDT")), MalformedFrame)
    assert isinstance(decoded(edited(base, ("data", "k", "l"), "99999.00")), MalformedFrame)
    assert isinstance(decoded(edited(base, ("data", "k", "h"), "1.00")), MalformedFrame)
    assert isinstance(decoded(edited(base, ("data", "k", "T"), 1)), MalformedFrame)
    without_symbol = decoded(without(base, ("data", "k", "s")))
    assert isinstance(without_symbol, KlineEvent)  # k.s is checked when present only


def test_a_session_of_an_unknown_type_text_survives_as_unknown_but_a_missing_type_does_not() -> (
    None
):
    unknown = decoded(edited(text_of(SESSION), ("data", "S"), "SOMETHING_NEW"))
    assert isinstance(unknown, SessionEvent)
    assert unknown.state.session_type is SessionType.UNKNOWN
    empty = decoded(edited(text_of(SESSION), ("data", "S"), ""))
    assert isinstance(empty, SessionEvent)
    assert empty.state.session_type is SessionType.UNKNOWN  # unknown is never a pass
    for bad in [None, *WRONG_TYPES]:
        assert isinstance(decoded(edited(text_of(SESSION), ("data", "S"), bad)), MalformedFrame)
    assert isinstance(decoded(without(text_of(SESSION), ("data", "S"))), MalformedFrame)
    reversed_window = edited(edited(text_of(SESSION), ("data", "t"), 9), ("data", "T"), 3)
    assert isinstance(decoded(reversed_window), MalformedFrame)


def test_a_trading_session_event_of_a_new_market_group_is_unknown_not_an_error() -> None:
    text = edited(text_of(SESSION), ("data", "e"), "CryptoUpdate")
    assert decoded(text) == UnknownEvent(stream="tradingSession", event_type="CryptoUpdate")
    stray = envelope("tradingSession", data_object(text_of(BOOK)))
    assert decoded(stray) == UnknownEvent(stream="tradingSession", event_type="bookTicker")
    on_other = with_stream(text_of(SESSION), "btcusdt@bookTicker")
    malformed(on_other, REASON_MISMATCH_EVENT, "btcusdt@bookTicker")


def test_an_object_without_an_event_type_depends_on_whether_the_stream_is_named() -> None:
    assert decoded(envelope("btcusdt@indexPrice", {"p": "1"})) == UnknownEvent(
        stream="btcusdt@indexPrice", event_type=None
    )
    no_type = without(text_of(BOOK), ("data", "e"))
    malformed(no_type, REASON_NO_EVENT_TYPE_TEXT, "btcusdt@bookTicker")


# --- rows of a mark price array -----------------------------------------------------------------


def array_of(bad_rows: set[int], count: int, *, extra: dict[int, Any] | None = None) -> str:
    """A mark price array of ``count`` rows (SYNTHETIC: the captured BTCUSDT row, new symbols)."""
    template = data_object(text_of(MARK))
    rows: list[Any] = []
    for index in range(count):
        row = dict(template, s=f"SYM{index}USDT")
        if index in bad_rows:
            row["p"] = "not a number"
        rows.append(row)
    for index, replacement in (extra or {}).items():
        rows[index] = replacement
    return envelope("!markPrice@arr@1s", rows)


def test_one_bad_row_is_counted_and_skipped_and_the_frame_survives() -> None:
    result = decoded(array_of({1}, 4))
    assert isinstance(result, MarkPriceEvents)
    assert result.is_array is True
    assert [tick.symbol for tick in result.ticks] == ["SYM0USDT", "SYM2USDT", "SYM3USDT"]
    assert result.rejected == 1
    assert len(result.samples) == 1
    assert "SYM1USDT" in result.samples[0]


def test_the_share_of_failing_rows_decides_between_a_survivor_and_a_malformed_frame() -> None:
    assert isinstance(decoded(array_of({0, 1}, 4)), MarkPriceEvents)  # half: not more than half
    malformed(array_of({0, 1, 2}, 4), REASON_TOO_MANY_REJECTED, "!markPrice@arr@1s")
    malformed(array_of({0, 1, 2, 3}, 4), REASON_TOO_MANY_REJECTED, "!markPrice@arr@1s")
    malformed(array_of({0}, 1), REASON_TOO_MANY_REJECTED, "!markPrice@arr@1s")
    assert MAX_REJECTED_FRACTION == 0.5


def test_at_most_three_samples_are_kept_and_each_is_short_and_printable() -> None:
    result = decoded(array_of({0, 2, 4, 6}, 10))
    assert isinstance(result, MarkPriceEvents)
    assert (result.rejected, len(result.ticks)) == (4, 6)
    assert len(result.samples) == MAX_SAMPLES == 3
    assert all(
        len(sample) <= MAX_SAMPLE_CHARS and sample.isprintable() for sample in result.samples
    )


def test_a_row_that_is_not_an_object_or_not_a_mark_price_update_is_a_rejected_row() -> None:
    other = dict(data_object(text_of(MARK)), e="aggTrade", s="OTHERUSDT")
    text = array_of(set(), 12, extra={0: other, 1: 5, 2: None, 3: ["x"], 4: "row"})
    result = decoded(text)
    assert isinstance(result, MarkPriceEvents)
    assert (len(result.ticks), result.rejected) == (7, 5)
    assert len(result.samples) == MAX_SAMPLES
    assert "OTHERUSDT" in result.samples[0]
    assert result.samples[1].endswith("int")
    assert result.samples[2].endswith("NoneType")


def test_a_failing_row_is_described_by_its_symbol_and_never_by_the_whole_row() -> None:
    row = dict(data_object(text_of(MARK)), s="币安人生USDT", p="x" * 500)
    result = decoded(array_of(set(), 3, extra={0: row}))
    assert isinstance(result, MarkPriceEvents)
    (sample,) = result.samples
    assert "币安人生USDT" in sample
    assert "x" * 50 not in sample
    assert len(sample) <= MAX_SAMPLE_CHARS


def test_a_deeply_nested_row_cannot_make_the_decoder_fail() -> None:
    nested: Any = "leaf"
    for _ in range(900):
        nested = [nested]
    text = array_of(set(), 4, extra={0: {"e": "markPriceUpdate", "s": nested}})
    assert isinstance(decoded(text), MarkPriceEvents)


@pytest.mark.parametrize("fraction", [0, 0.0, 1, 1.0, -0.1, 1.5, float("nan"), float("inf")])
def test_the_rejected_fraction_must_lie_strictly_between_0_and_1(fraction: float) -> None:
    with pytest.raises(ValueError, match="greater than 0 and less than 1"):
        BinanceStreamDecoder(fraction)


def test_a_stricter_or_a_laxer_fraction_changes_the_outcome_for_the_same_array() -> None:
    text = array_of({0}, 4)
    assert isinstance(BinanceStreamDecoder(0.5).decode(text), MarkPriceEvents)
    assert isinstance(BinanceStreamDecoder(0.2).decode(text), MalformedFrame)
    assert isinstance(BinanceStreamDecoder(0.99).decode(array_of({0, 1, 2}, 4)), MarkPriceEvents)
    assert isinstance(BinanceStreamDecoder(0.99).decode(array_of({0, 1, 2, 3}, 4)), MalformedFrame)


# --- tolerance: what may change without changing the result ---------------------------------------

TOLERANT_IDS = [
    BOOK,
    DEPTH,
    "usdm_perp_depth",
    MARK,
    KLINE,
    "tradfi_naver_kline_empty",
    SESSION,
    "coinm_dstream_book_ticker",
    "coinm_fstream_mark_price",
    "chinese_book_ticker",
    "all_book_ticker_coinm",
    "unknown_agg_trade_usdm",
]
EXTRA_KEYS = {
    "zz": 1,
    "nq": "0.001",
    "ap": "82786.2",
    "newObject": {"a": [1, {"b": None}]},
    "newList": [1, "2", None],
    "flag": True,
}


@pytest.mark.parametrize("sample_id", TOLERANT_IDS)
def test_unknown_keys_at_any_level_change_nothing(sample_id: str) -> None:
    base = text_of(sample_id)
    expected = decoded(base)
    assert not isinstance(expected, MalformedFrame)
    document = json.loads(base)
    document.update(EXTRA_KEYS)
    document["data"].update(EXTRA_KEYS)
    if isinstance(document["data"].get("k"), dict):
        document["data"]["k"].update(EXTRA_KEYS)
    assert decoded(dump(document)) == expected


@pytest.mark.parametrize("sample_id", TOLERANT_IDS)
def test_key_order_and_white_space_change_nothing(sample_id: str) -> None:
    base = text_of(sample_id)
    document = json.loads(base)
    assert decoded(json.dumps(document, sort_keys=True)) == decoded(base)
    assert decoded(json.dumps(document, indent=3)) == decoded(base)
    assert decoded(json.dumps(document, ensure_ascii=True)) == decoded(base)
    assert decoded("\n  " + base + "\n\t ") == decoded(base)


# --- the decoder never raises ------------------------------------------------------------


def mutate_text(rng: random.Random, text: str) -> str:
    """One random edit of the TEXT of a frame: delete, replace, truncate, duplicate or swap."""
    pool = '{}[]",:-0.e \x00\u5e01\ud800nulltrue'
    position = rng.randrange(len(text))
    match rng.randrange(5):
        case 0:
            return text[:position] + text[position + 1 :]
        case 1:
            return text[:position] + rng.choice(pool) + text[position + 1 :]
        case 2:
            return text[:position]
        case 3:
            end = min(len(text), position + rng.randrange(1, 30))
            return text[:end] + text[position:end] + text[end:]
        case _:
            other = rng.randrange(len(text))
            low, high = sorted((position, other))
            return text[:low] + text[high] + text[low + 1 : high] + text[low] + text[high + 1 :]


ATOMS: list[Any] = [
    None,
    True,
    False,
    0,
    -1,
    2**70,
    1.5,
    "",
    "x",
    "0",
    "-0.0",
    "NaN",
    [],
    {},
    [1],
    {"a": 1},
]


def mutate_value(rng: random.Random, document: Any) -> Any:
    """Replace one random value somewhere inside the parsed frame with a random JSON atom."""
    containers: list[tuple[Any, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                containers.append((node, key))
                walk(child)
        elif isinstance(node, list):
            for index, child in enumerate(node):
                containers.append((node, index))
                walk(child)

    walk(document)
    if not containers:
        return document
    parent, key = rng.choice(containers)
    parent[key] = rng.choice(ATOMS)
    return document


def test_random_edits_of_real_frames_always_give_a_decoded_frame_and_never_raise() -> None:
    rng = random.Random(20261010)  # noqa: S311 - a deterministic fuzz, not a secret
    sources = [item.text for item in load_samples().values() if len(item.text) < 3000]
    results: dict[type, int] = {}
    for _ in range(4000):
        text = rng.choice(sources)
        for _ in range(rng.randrange(1, 4)):
            text = mutate_text(rng, text) if text else text
        result = DECODER.decode(text)
        assert isinstance(result, ALL_KINDS)
        results[type(result)] = results.get(type(result), 0) + 1
        if isinstance(result, MalformedFrame):
            assert result.sample.isprintable()
            assert len(result.sample) <= MAX_SAMPLE_CHARS
            assert len(result.reason) <= MAX_SAMPLE_CHARS
    assert results.get(MalformedFrame, 0) > 0
    assert len(results) >= 4


def test_random_replacement_of_one_value_of_a_real_frame_never_raises_and_rarely_succeeds() -> None:
    rng = random.Random(7_102_026)  # noqa: S311 - a deterministic fuzz, not a secret
    sources = [item.text for item in load_samples().values() if len(item.text) < 3000]
    survivors = 0
    for _ in range(4000):
        document = mutate_value(rng, json.loads(rng.choice(sources)))
        result = DECODER.decode(dump(document))
        assert isinstance(result, ALL_KINDS)
        if isinstance(result, MalformedFrame):
            assert result.sample.isprintable()
        elif isinstance(result, BookTopEvent | DepthEvent | MarkPriceEvents | KlineEvent):
            survivors += 1
    assert survivors < 2000


def test_hostile_json_shapes_are_malformed_or_unknown_and_never_raise() -> None:
    shapes = [
        '{"stream":null,"data":null}',
        '{"stream":"btcusdt@bookTicker","data":{"e":"bookTicker","s":{"x":1}}}',
        '{"stream":"!markPrice@arr@1s","data":[[],{},null,1,"x",[[]]]}',
        '{"stream":"!markPrice@arr@1s","data":[{"e":"markPriceUpdate"}]}',
        '{"result":[],"id":null,"extra":{"result":1}}',
        '{"error":{"code":{"a":1},"msg":["x"]},"id":{"b":2}}',
        '{"stream":"x","data":{"e":"kline","k":{"i":{"x":1}}}}',
        '{"stream":"btcusdt@kline_1m","data":{"e":"kline","s":"BTCUSDT","k":{"i":"1m"}}}',
        '{"stream":"tradingSession","data":{"e":"EquityUpdate"}}',
        '{"stream":"tradingSession","data":{"e":["EquityUpdate"]}}',
        '{"stream":"btcusdt@depth@100ms","data":{"e":"depthUpdate","s":"BTCUSDT"}}',
    ]
    for text in shapes:
        assert isinstance(DECODER.decode(text), ALL_KINDS), text
