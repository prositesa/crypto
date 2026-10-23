"""The control messages of the venue dialects (multi-venue plan MV5; Kraken plan KR4).

Every expected text is written from a source, never derived from the code under test:

* BINANCE: the Phase 3 goldens (Appendix C of the Phase 3 plan; the texts the exchange accepted
  live on 2026-10-10), repeated here with the dialect named, so a change of the Binance bytes
  fails in this file as well as in tests/unit/domain/test_stream_seam.py.
* BYBIT and OKX: the frames this program sent and the venues answered in the keyless capture of
  2026-10-15 (LA-MV1, .cache/mv-design/fixtures/bybit/ws_control.json and
  okx/ws_control_public.json), with the request ids written as this seam writes them (decimal
  text); the plan text ``{"op":"ping"}`` for the Bybit PING and the captured text ``ping`` for OKX.
* KRAKEN: tests/unit/stream/test_kraken_dialect.py (KR4); here only the shared pins and bounds.
"""

import json
from typing import Any

import pytest

from trader_domain.stream_seam import (
    DIALECT_METHODS,
    MAX_OKX_FIELD_CHARS,
    MAX_PARAM_CHARS,
    MAX_PARAMS_PER_FRAME,
    OKX_ARG_KEYS,
    OKX_MAX_REQUEST_BYTES,
    ControlDialect,
    ControlMethod,
    OkxChannelArg,
    StreamControl,
    StreamRoute,
    encode_control,
)

BINANCE = ControlDialect.BINANCE
BYBIT = ControlDialect.BYBIT
OKX = ControlDialect.OKX
KRAKEN = ControlDialect.KRAKEN
CHINESE = "币安人生"  # the Chinese-named USD-M symbol of the non-ASCII addendum (2026-10-16)


def control(
    method: ControlMethod, params: tuple[str, ...], request_id: int, dialect: ControlDialect
) -> StreamControl:
    return StreamControl(method, params, request_id, dialect)


# --- the vocabulary ----------------------------------------------------------------------------


def test_the_dialects_are_the_four_venues_in_order() -> None:
    assert [member.value for member in ControlDialect] == ["BINANCE", "BYBIT", "OKX", "KRAKEN"]


def test_each_dialect_has_exactly_its_methods() -> None:
    assert dict(DIALECT_METHODS) == {
        BINANCE: {
            ControlMethod.SUBSCRIBE,
            ControlMethod.UNSUBSCRIBE,
            ControlMethod.LIST_SUBSCRIPTIONS,
        },
        BYBIT: {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE, ControlMethod.PING},
        OKX: {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE, ControlMethod.PING},
        KRAKEN: {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE},
    }


def test_a_control_without_a_dialect_is_a_binance_control() -> None:
    plain = StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    assert plain.dialect is BINANCE
    assert plain == control(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1, BINANCE)
    assert plain != control(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1, BYBIT)


@pytest.mark.parametrize("dialect", ["BYBIT", "bybit", None, 1, StreamRoute.OKX_PUBLIC])
def test_the_dialect_must_be_a_member_never_a_string(dialect: Any) -> None:
    with pytest.raises(TypeError, match="ControlDialect"):
        StreamControl(ControlMethod.SUBSCRIBE, ("tickers.BTCUSDT",), 1, dialect)


@pytest.mark.parametrize(
    ("method", "dialect"),
    [
        (ControlMethod.PING, BINANCE),
        (ControlMethod.LIST_SUBSCRIPTIONS, BYBIT),
        (ControlMethod.LIST_SUBSCRIPTIONS, OKX),
        (ControlMethod.PING, KRAKEN),
        (ControlMethod.LIST_SUBSCRIPTIONS, KRAKEN),
    ],
    ids=[
        "binance-has-no-ping",
        "bybit-cannot-list",
        "okx-cannot-list",
        "kraken-pings-at-the-protocol-level",
        "kraken-cannot-list",
    ],
)
def test_a_method_the_dialect_does_not_have_is_refused(
    method: ControlMethod, dialect: ControlDialect
) -> None:
    with pytest.raises(ValueError, match=f"the {dialect.value} dialect has no {method.value}"):
        control(method, (), 1, dialect)


@pytest.mark.parametrize("dialect", [BYBIT, OKX])
def test_a_ping_carries_no_parameter(dialect: ControlDialect) -> None:
    assert control(ControlMethod.PING, (), 3, dialect).params == ()
    with pytest.raises(ValueError, match="PING carries no parameters"):
        control(ControlMethod.PING, ("tickers.BTCUSDT",), 3, dialect)


@pytest.mark.parametrize("dialect", list(ControlDialect))
@pytest.mark.parametrize("method", [ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE])
def test_every_dialect_keeps_the_frame_bounds(
    dialect: ControlDialect, method: ControlMethod
) -> None:
    pattern = {
        BINANCE: "s{}usdt@bookTicker",
        BYBIT: "tickers.S{}USDT",
        OKX: "tickers:S{}-USDT-SWAP",
        KRAKEN: "book:PF_S{}USD",  # one feed per frame and each product once (KR4)
    }

    def names(count: int) -> tuple[str, ...]:
        return tuple(pattern[dialect].format(index) for index in range(count))

    with pytest.raises(ValueError, match="1 to 50"):
        control(method, (), 1, dialect)
    with pytest.raises(ValueError, match="1 to 50"):
        control(method, names(51), 1, dialect)
    assert len(control(method, names(50), 1, dialect).params) == 50
    for bad in ("two words", 'a"quote', "back\\slash", "tab\there"):
        with pytest.raises(ValueError, match="parameter 0"):
            control(method, (bad,), 1, dialect)


# --- BINANCE: byte-identical to Phase 3 --------------------------------------------------------

BINANCE_GOLDENS = [
    (
        control(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1, BINANCE),
        '{"method":"SUBSCRIBE","params":["btcusdt@bookTicker"],"id":1}',
    ),
    (
        control(ControlMethod.SUBSCRIBE, ("!bookTicker", "!markPrice@arr@1s"), 12, BINANCE),
        '{"method":"SUBSCRIBE","params":["!bookTicker","!markPrice@arr@1s"],"id":12}',
    ),
    (
        control(ControlMethod.UNSUBSCRIBE, ("ethusdt@depth@100ms",), 3, BINANCE),
        '{"method":"UNSUBSCRIBE","params":["ethusdt@depth@100ms"],"id":3}',
    ),
    (
        control(ControlMethod.LIST_SUBSCRIPTIONS, (), 2, BINANCE),
        '{"method":"LIST_SUBSCRIPTIONS","id":2}',
    ),
    (
        control(ControlMethod.SUBSCRIBE, (f"{CHINESE}usdt@bookTicker",), 5, BINANCE),
        '{"method":"SUBSCRIBE","params":["' + CHINESE + 'usdt@bookTicker"],"id":5}',
    ),
]


@pytest.mark.parametrize(
    ("message", "expected"),
    BINANCE_GOLDENS,
    ids=["subscribe", "two-streams", "unsubscribe", "list", "chinese-raw-utf8"],
)
def test_binance_frames_are_byte_identical_to_phase_3(
    message: StreamControl, expected: str
) -> None:
    assert encode_control(message).encode("utf-8") == expected.encode("utf-8")
    without_dialect = StreamControl(message.method, message.params, message.request_id)
    assert encode_control(without_dialect) == expected


# --- BYBIT --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (
            control(ControlMethod.SUBSCRIBE, ("tickers.BTCUSDT",), 1, BYBIT),
            '{"op":"subscribe","req_id":"1","args":["tickers.BTCUSDT"]}',
        ),
        (
            control(
                ControlMethod.SUBSCRIBE, ("orderbook.50.BTCUSDT", "orderbook.1.BTCUSDT"), 2, BYBIT
            ),
            '{"op":"subscribe","req_id":"2","args":["orderbook.50.BTCUSDT","orderbook.1.BTCUSDT"]}',
        ),
        (
            control(ControlMethod.UNSUBSCRIBE, ("kline.1.BTCUSDT",), 9_007_199_254_740_991, BYBIT),
            '{"op":"unsubscribe","req_id":"9007199254740991","args":["kline.1.BTCUSDT"]}',
        ),
        (control(ControlMethod.PING, (), 4, BYBIT), '{"op":"ping"}'),
        (
            control(ControlMethod.SUBSCRIBE, (f"tickers.{CHINESE}USDT",), 6, BYBIT),
            '{"op":"subscribe","req_id":"6","args":["tickers.' + CHINESE + 'USDT"]}',
        ),
    ],
    ids=["subscribe", "two-topics", "unsubscribe-largest-id", "ping", "chinese-raw-utf8"],
)
def test_bybit_frames_are_the_captured_shapes(message: StreamControl, expected: str) -> None:
    assert encode_control(message) == expected


def test_a_bybit_frame_has_the_keys_of_the_capture_in_their_order() -> None:
    sent = json.loads(encode_control(control(ControlMethod.SUBSCRIBE, ("tickers.X",), 7, BYBIT)))
    # LA-MV1 bybit/ws_control.json: {"op": "subscribe", "req_id": "sub-tickers", "args": [...]}
    assert list(sent) == ["op", "req_id", "args"]
    assert type(sent["req_id"]) is str
    assert sent["args"] == ["tickers.X"]


# --- OKX ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (
            control(ControlMethod.SUBSCRIBE, ("tickers:BTC-USDT-SWAP",), 1, OKX),
            '{"id":"1","op":"subscribe","args":[{"channel":"tickers","instId":"BTC-USDT-SWAP"}]}',
        ),
        (
            control(
                ControlMethod.SUBSCRIBE, ("bbo-tbt:BTC-USDT-SWAP", "books5:ETH-USDT-SWAP"), 2, OKX
            ),
            (
                '{"id":"2","op":"subscribe","args":[{"channel":"bbo-tbt","instId":"BTC-USDT-SWAP"},'
                '{"channel":"books5","instId":"ETH-USDT-SWAP"}]}'
            ),
        ),
        (
            control(ControlMethod.SUBSCRIBE, ("liquidation-orders:instType=SWAP",), 8, OKX),
            '{"id":"8","op":"subscribe","args":[{"channel":"liquidation-orders","instType":"SWAP"}]}',
        ),
        (
            control(ControlMethod.UNSUBSCRIBE, ("bbo-tbt:BTC-USDT-SWAP",), 3, OKX),
            '{"id":"3","op":"unsubscribe","args":[{"channel":"bbo-tbt","instId":"BTC-USDT-SWAP"}]}',
        ),
        (control(ControlMethod.PING, (), 4, OKX), "ping"),
    ],
    ids=["subscribe", "two-args", "inst-type-selector", "unsubscribe", "ping-is-text"],
)
def test_okx_frames_are_the_captured_shapes(message: StreamControl, expected: str) -> None:
    assert encode_control(message) == expected


def test_okx_args_are_json_objects_never_the_name_text() -> None:
    """Mutation M5-2 of the plan: the args sent as "channel:instId" strings."""
    sent = json.loads(
        encode_control(control(ControlMethod.SUBSCRIBE, ("tickers:BTC-USDT-SWAP",), 1, OKX))
    )
    # LA-MV1 okx/ws_control_public.json: {"id": "sub1", "op": "subscribe", "args": [{...}]}
    assert list(sent) == ["id", "op", "args"]
    assert sent["args"] == [{"channel": "tickers", "instId": "BTC-USDT-SWAP"}]
    assert all(type(arg) is dict for arg in sent["args"])
    assert "tickers:BTC-USDT-SWAP" not in encode_control(
        control(ControlMethod.SUBSCRIBE, ("tickers:BTC-USDT-SWAP",), 1, OKX)
    )


@pytest.mark.parametrize(
    ("arg", "name", "wire"),
    [
        (OkxChannelArg("tickers", inst_id="BTC-USDT-SWAP"), "tickers:BTC-USDT-SWAP",
         {"channel": "tickers", "instId": "BTC-USDT-SWAP"}),
        (OkxChannelArg("candle1m", inst_id="BTC-USDT-SWAP"), "candle1m:BTC-USDT-SWAP",
         {"channel": "candle1m", "instId": "BTC-USDT-SWAP"}),
        (OkxChannelArg("liquidation-orders", inst_type="SWAP"), "liquidation-orders:instType=SWAP",
         {"channel": "liquidation-orders", "instType": "SWAP"}),
        (OkxChannelArg("opt-summary", inst_family="BTC-USD"), "opt-summary:instFamily=BTC-USD",
         {"channel": "opt-summary", "instFamily": "BTC-USD"}),
        (OkxChannelArg("estimated-price", inst_type="FUTURES", inst_family="BTC-USD"),
         "estimated-price:instType=FUTURES,instFamily=BTC-USD",
         {"channel": "estimated-price", "instType": "FUTURES", "instFamily": "BTC-USD"}),
        (OkxChannelArg("tickers", inst_type="SWAP", inst_id="BTC-USDT-SWAP"),
         "tickers:instType=SWAP,instId=BTC-USDT-SWAP",
         {"channel": "tickers", "instType": "SWAP", "instId": "BTC-USDT-SWAP"}),
        (OkxChannelArg("status"), "status", {"channel": "status"}),
        (OkxChannelArg("funding-rate", inst_id="HOME-USD_UM_XPERP-310808"),
         "funding-rate:HOME-USD_UM_XPERP-310808",
         {"channel": "funding-rate", "instId": "HOME-USD_UM_XPERP-310808"}),
        (OkxChannelArg("tickers", inst_id=f"{CHINESE}-USDT-SWAP"), f"tickers:{CHINESE}-USDT-SWAP",
         {"channel": "tickers", "instId": f"{CHINESE}-USDT-SWAP"}),
    ],
    ids=["inst-id", "candle", "inst-type", "inst-family", "type-and-family", "type-and-id",
         "channel-only", "longest-captured-id", "chinese-inst-id"],
)  # fmt: skip
def test_an_okx_argument_has_one_name_and_its_document_object(
    arg: OkxChannelArg, name: str, wire: dict[str, str]
) -> None:
    assert arg.name == name
    assert OkxChannelArg.parse(name) == arg
    assert arg.wire() == wire
    assert list(arg.wire()) == ["channel", *(key for key in OKX_ARG_KEYS if key in wire)]


@pytest.mark.parametrize(
    "name",
    [
        "",
        ":BTC-USDT-SWAP",
        "tickers:",
        "tickers:instId=BTC-USDT-SWAP",  # the bare form is the only spelling of an id alone
        "tickers:instFamily=BTC-USD,instType=SWAP",  # keys out of the document order
        "tickers:instType=SWAP,instType=SWAP",
        "tickers:instType=SWAP,",
        "tickers:instType=",
        "tickers:uly=BTC-USD",
        "tickers:instType=SWAP,BTC-USDT-SWAP",
        "tickers:BTC:USDT",
        "tick ers:BTC-USDT-SWAP",
        "tickers:BTC USDT",
        "tickers.BTC-USDT-SWAP",  # a Bybit topic is not an OKX name
        '{"channel":"tickers","instId":"BTC-USDT-SWAP"}',
        "-tickers:BTC-USDT-SWAP",
        "tickers:-BTC",
        "x" * (MAX_OKX_FIELD_CHARS + 1),
        "tickers:" + "B" * (MAX_OKX_FIELD_CHARS + 1),
    ],
)
def test_any_other_okx_spelling_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="OKX"):
        OkxChannelArg.parse(name)
    if name:
        with pytest.raises(ValueError, match="parameter 0"):
            control(ControlMethod.SUBSCRIBE, (name,), 1, OKX)


@pytest.mark.parametrize(
    "fields",
    [
        {"channel": ""},
        {"channel": 1},
        {"channel": "tickers", "inst_id": ""},
        {"channel": "tickers", "inst_id": 5},
        {"channel": "tickers", "inst_type": "SW:AP"},
        {"channel": "tickers", "inst_family": "BTC,USD"},
        {"channel": "tickers", "inst_id": "BTC=USDT"},
        {"channel": "a" * MAX_OKX_FIELD_CHARS, "inst_type": "B" * MAX_OKX_FIELD_CHARS},
    ],
)
def test_an_okx_argument_refuses_a_field_that_is_not_a_short_token(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="OKX"):
        OkxChannelArg(**fields)


def test_the_longest_okx_name_is_a_stream_name_and_one_more_is_refused() -> None:
    assert (MAX_OKX_FIELD_CHARS, MAX_PARAM_CHARS) == (64, 128)
    longest = OkxChannelArg("c" * 64, inst_type="T" * 54)  # 64 + len(":instType=") + 54
    assert len(longest.name) == 128
    assert control(ControlMethod.SUBSCRIBE, (longest.name,), 1, OKX).params == (longest.name,)
    with pytest.raises(ValueError, match="longer than 128"):
        OkxChannelArg("c" * 64, inst_type="T" * 55)
    with pytest.raises(ValueError, match="OKX channel"):
        OkxChannelArg("c" * 65)
    assert OkxChannelArg("c", inst_id="I" * 64).inst_id == "I" * 64
    with pytest.raises(ValueError, match="OKX instId"):
        OkxChannelArg("c", inst_id="I" * 65)


SELECTOR_SETS = [
    ("inst_type",),
    ("inst_family",),
    ("inst_id",),
    ("inst_type", "inst_family"),
    ("inst_type", "inst_id"),
    ("inst_family", "inst_id"),
    ("inst_type", "inst_family", "inst_id"),
]


def fullest_argument(keys: tuple[str, ...]) -> OkxChannelArg:
    """A one-character channel and the selectors ``keys`` filled with CJK characters (3 UTF-8
    bytes each) as far as the field bound and the 128 characters of a stream name allow."""
    values = dict.fromkeys(keys, "币")
    for key in keys:
        while len(values[key]) < MAX_OKX_FIELD_CHARS:
            grown = {**values, key: values[key] + "币"}
            try:
                OkxChannelArg("c", **grown)
            except ValueError:  # the name would be longer than a stream name
                break
            values = grown
    return OkxChannelArg("c", **values)


def wire_bytes(arg: OkxChannelArg) -> int:
    return len(json.dumps(arg.wire(), ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def test_the_largest_okx_request_is_far_below_the_64_kb_of_the_venue() -> None:
    """DOC OKX "Subscribe": a request holds at most 64 KB. The frame bounds keep it far below.

    The largest argument has a one-character channel and the selectors instType and instId: its
    name ``c:instType=T,instId=I`` spends 19 of its 128 characters on the channel and the
    separators, so T and I hold 109 CJK characters (64 + 45, 3 UTF-8 bytes each), the most
    selector text of any selector set (instType and instFamily leave 105, instFamily and instId
    107, all three 97, one selector 64). Its object ``{"channel":"c","instType":T,"instId":I}``
    is 41 + 327 = 368 bytes. Fifty of them in an UNSUBSCRIBE with the largest id: 54 bytes of
    envelope, 49 commas and 18,400 bytes of arguments, 18,503 bytes, under a third of 65,536.
    """
    assert OKX_MAX_REQUEST_BYTES == 65_536
    largest = OkxChannelArg("c", inst_type="币" * 64, inst_id="币" * 45)
    assert len(largest.name) == MAX_PARAM_CHARS == 128
    assert wire_bytes(largest) == 368
    assert max(wire_bytes(fullest_argument(keys)) for keys in SELECTOR_SETS) == 368
    with pytest.raises(ValueError, match="longer than 128"):
        OkxChannelArg("c", inst_type="币" * 64, inst_id="币" * 46)
    names = (largest.name,) * MAX_PARAMS_PER_FRAME
    frame = encode_control(control(ControlMethod.UNSUBSCRIBE, names, 2**53 - 1, OKX))
    assert len(frame.encode("utf-8")) == 18_503
    assert len(frame.encode("utf-8")) < OKX_MAX_REQUEST_BYTES // 3
