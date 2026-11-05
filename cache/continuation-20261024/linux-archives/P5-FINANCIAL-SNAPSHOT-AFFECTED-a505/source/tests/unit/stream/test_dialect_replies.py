"""The control replies of the Bybit and OKX dialects (multi-venue plan MV5).

The frames are the venues' own, copied from the keyless capture of 2026-10-15 (LA-MV1,
.cache/mv-design/fixtures/bybit/ws_control.json, ws_tickers_btcusdt.json, ws_all_liquidation.json,
okx/ws_control_public.json, ws_tickers_btc.json, ws_funding_rate_btc.json) as compact JSON, the
connection ids included. A capture request id such as ``sub-tickers`` is not one this seam writes,
so it reads as None; the same frame with a decimal id reads as that id.
"""

import json
from typing import Any

import pytest

from trader_domain.stream_seam import (
    MAX_DETAIL_CHARS,
    MAX_REPLY_CHARS,
    MAX_REQUEST_ID,
    OKX_PONG_TEXT,
    ControlDialect,
    ControlMethod,
    DialectReply,
    DialectReplyKind,
    OkxChannelArg,
    decode_dialect_reply,
)

BYBIT = ControlDialect.BYBIT
OKX = ControlDialect.OKX
PONG = DialectReplyKind.PONG
ACK = DialectReplyKind.ACK
ERROR = DialectReplyKind.ERROR

BYBIT_CONN = '"conn_id":"db292mgppdlend16ae50-333td"'
BYBIT_SUBSCRIBED = (
    '{"success":true,"ret_msg":"",' + BYBIT_CONN + ',"req_id":"sub-tickers","op":"subscribe"}'
)
BYBIT_BAD_TOPIC = (
    '{"success":false,"ret_msg":"error:handler not found,topic:nosuchtopic.BTCUSDT",'
    + BYBIT_CONN
    + ',"req_id":"sub-bad","op":"subscribe"}'
)
BYBIT_PONG = '{"success":true,"ret_msg":"pong",' + BYBIT_CONN + ',"req_id":"ping-1","op":"ping"}'
BYBIT_UNSUBSCRIBED = (
    '{"success":true,"ret_msg":"",' + BYBIT_CONN + ',"req_id":"unsub-kline","op":"unsubscribe"}'
)
BYBIT_TICKER_DELTA = (
    '{"topic":"tickers.BTCUSDT","type":"delta","data":{"symbol":"BTCUSDT","ask1Price":"82267.10",'
    '"ask1Size":"0.596"},"cs":826695148967,"ts":1792105640329}'
)
BYBIT_LIQUIDATION = (
    '{"topic":"allLiquidation.ETHUSDT","type":"snapshot","ts":1792105682814,"data":[{"T":'
    '1792105682692,"s":"ETHUSDT","S":"Buy","v":"0.15","p":"2439.23"}]}'
)

OKX_SUBSCRIBED = (
    '{"id":"sub1","event":"subscribe","arg":{"channel":"tickers","instId":"BTC-USDT-SWAP"},'
    '"connId":"b737fa55"}'
)
OKX_LIQUIDATION_SUBSCRIBED = (
    '{"id":"sub8","event":"subscribe","arg":{"channel":"liquidation-orders","instType":"SWAP"},'
    '"connId":"b737fa55"}'
)
OKX_ERROR_MESSAGE = (
    "Subscribe failed, wrong URL or channel:nosuchchannel,instId:BTC-USDT-SWAP doesn't exist. "
    "Please use the correct URL, channel and parameters referring to API document."
)
OKX_ERROR = (
    '{"event":"error","msg":"' + OKX_ERROR_MESSAGE + '","code":"60018","connId":"b737fa55",'
    '"id":"bad1"}'
)
OKX_UNSUBSCRIBED = (
    '{"id":"unsub1","event":"unsubscribe","arg":{"channel":"bbo-tbt","instId":"BTC-USDT-SWAP"},'
    '"connId":"b737fa55"}'
)
OKX_TICKER = (
    '{"arg":{"channel":"tickers","instId":"BTC-USDT-SWAP"},"data":[{"instType":"SWAP","instId":'
    '"BTC-USDT-SWAP","last":"82240.7","lastSz":"18.05","askPx":"82240.7","askSz":"221.86","bidPx":'
    '"82240.6","bidSz":"3004.66","open24h":"81522","high24h":"82624.9","low24h":"79725.3",'
    '"sodUtc0":"81641.4","sodUtc8":"82383.6","volCcy24h":"113708.4764","vol24h":"11370847.64",'
    '"ts":"1792105732068"}]}'
)
OKX_FUNDING = (  # its data rows carry a "method" field: only the top level is read
    '{"arg":{"channel":"funding-rate","instId":"BTC-USDT-SWAP"},"data":[{"formulaType":"withRate",'
    '"fundingRate":"0.0000594692228891","method":"current_period","instId":"BTC-USDT-SWAP"}]}'
)


def with_id(frame: str, key: str, value: object) -> str:
    """The same frame with its request id replaced (key order kept)."""
    document = json.loads(frame)
    document[key] = value
    return json.dumps(document, separators=(",", ":"))


# --- Bybit ---------------------------------------------------------------------------------------


def test_the_captured_bybit_replies_are_read() -> None:
    assert decode_dialect_reply(BYBIT, BYBIT_SUBSCRIBED) == DialectReply(
        kind=ACK, method=ControlMethod.SUBSCRIBE
    )
    assert decode_dialect_reply(BYBIT, BYBIT_UNSUBSCRIBED) == DialectReply(
        kind=ACK, method=ControlMethod.UNSUBSCRIBE
    )
    assert decode_dialect_reply(BYBIT, BYBIT_PONG) == DialectReply(
        kind=PONG, method=ControlMethod.PING
    )
    assert decode_dialect_reply(BYBIT, BYBIT_BAD_TOPIC) == DialectReply(
        kind=ERROR,
        method=ControlMethod.SUBSCRIBE,
        error_message="error:handler not found,topic:nosuchtopic.BTCUSDT",
    )


def test_a_bybit_reply_gives_back_the_decimal_id_this_seam_wrote() -> None:
    reply = decode_dialect_reply(BYBIT, with_id(BYBIT_SUBSCRIBED, "req_id", "17"))
    assert reply is not None
    assert reply.request_id == 17
    pong = decode_dialect_reply(BYBIT, with_id(BYBIT_PONG, "req_id", ""))
    assert pong == DialectReply(kind=PONG, method=ControlMethod.PING)


@pytest.mark.parametrize(
    "frame",
    [
        BYBIT_TICKER_DELTA,
        BYBIT_LIQUIDATION,
        '{"success":true,"ret_msg":"",' + BYBIT_CONN + ',"op":"auth"}',  # MV19, not this seam
        '{"req_id":"","op":"pong","args":["1792105640329"],' + BYBIT_CONN + "}",  # private pong
        '{"success":"true","ret_msg":"","op":"subscribe"}',  # success is not a bool
        '{"success":true,"ret_msg":"","op":1}',
        OKX_PONG_TEXT,
        "",
        "[]",
        "not json",
        "[" * 2_000,
    ],
    ids=[
        "ticker-delta",
        "liquidation",
        "auth-op",
        "private-pong",
        "text-success",
        "number-op",
        "okx-pong-text",
        "empty",
        "array",
        "not-json",
        "deep-nesting",
    ],
)
def test_anything_else_on_a_bybit_connection_is_not_a_reply(frame: str) -> None:
    assert decode_dialect_reply(BYBIT, frame) is None


# --- OKX -----------------------------------------------------------------------------------------


def test_the_captured_okx_replies_are_read() -> None:
    assert decode_dialect_reply(OKX, OKX_PONG_TEXT) == DialectReply(
        kind=PONG, method=ControlMethod.PING
    )
    assert decode_dialect_reply(OKX, OKX_SUBSCRIBED) == DialectReply(
        kind=ACK, method=ControlMethod.SUBSCRIBE, names=("tickers:BTC-USDT-SWAP",)
    )
    assert decode_dialect_reply(OKX, OKX_LIQUIDATION_SUBSCRIBED) == DialectReply(
        kind=ACK, method=ControlMethod.SUBSCRIBE, names=("liquidation-orders:instType=SWAP",)
    )
    assert decode_dialect_reply(OKX, OKX_UNSUBSCRIBED) == DialectReply(
        kind=ACK, method=ControlMethod.UNSUBSCRIBE, names=("bbo-tbt:BTC-USDT-SWAP",)
    )
    assert decode_dialect_reply(OKX, OKX_ERROR) == DialectReply(
        kind=ERROR,
        method=None,
        error_code="60018",
        error_message=OKX_ERROR_MESSAGE[:MAX_DETAIL_CHARS],
    )


def test_an_okx_ack_names_the_argument_exactly_as_the_subscribe_did() -> None:
    sent = OkxChannelArg("tickers", inst_id="BTC-USDT-SWAP")
    reply = decode_dialect_reply(OKX, with_id(OKX_SUBSCRIBED, "id", "42"))
    assert reply is not None
    assert reply.request_id == 42
    assert reply.names == (sent.name,)


@pytest.mark.parametrize(
    "arg",
    [
        {"channel": "tickers", "instId": "BTC-USDT-SWAP", "uid": "1"},
        {"instId": "BTC-USDT-SWAP"},
        {"channel": "tickers", "instId": 5},
        {"channel": "tick ers"},
        "tickers:BTC-USDT-SWAP",
        None,
    ],
    ids=["unknown-key", "no-channel", "number", "space", "text", "none"],
)
def test_an_okx_ack_with_an_unreadable_argument_names_nothing(arg: Any) -> None:
    reply = decode_dialect_reply(OKX, with_id(OKX_SUBSCRIBED, "arg", arg))
    assert reply == DialectReply(kind=ACK, method=ControlMethod.SUBSCRIBE)


@pytest.mark.parametrize(
    "frame",
    [
        OKX_TICKER,
        OKX_FUNDING,
        '{"event":"notice","code":"64008","msg":"The connection will soon be closed","connId":"a"}',
        '{"event":"login","code":"0","msg":"","connId":"a"}',
        '{"event":"channel-conn-count","channel":"orders","connCount":"2","connId":"a"}',
        '{"event":1}',
        "PONG",
        "pong ",
        BYBIT_PONG,
        "",
        "[" * 2_000,
    ],
    ids=[
        "ticker",
        "funding-with-method-field",
        "notice",
        "login",
        "conn-count",
        "number-event",
        "upper-case-pong",
        "pong-with-space",
        "bybit-pong",
        "empty",
        "deep-nesting",
    ],
)
def test_anything_else_on_an_okx_connection_is_not_a_reply(frame: str) -> None:
    assert decode_dialect_reply(OKX, frame) is None


# --- both ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("dialect", [BYBIT, OKX])
def test_a_frame_longer_than_the_reply_bound_is_left_to_the_venue_decoder(
    dialect: ControlDialect,
) -> None:
    frame = {BYBIT: BYBIT_SUBSCRIBED, OKX: OKX_SUBSCRIBED}[dialect]
    padding = MAX_REPLY_CHARS - len(frame)
    assert padding > 0
    longest = frame[:-1] + "," + '"pad":"' + "x" * (padding - len(',"pad":""')) + '"}'
    assert len(longest) == MAX_REPLY_CHARS
    assert decode_dialect_reply(dialect, longest) is not None
    assert decode_dialect_reply(dialect, longest[:-2] + 'x"}') is None


def test_an_error_reply_gives_back_the_id_of_the_control_that_failed() -> None:
    """An OKX error names no method: its echoed id is the only way to tell which control failed."""
    okx = decode_dialect_reply(OKX, with_id(OKX_ERROR, "id", "42"))
    assert okx == DialectReply(
        kind=ERROR,
        method=None,
        request_id=42,
        error_code="60018",
        error_message=OKX_ERROR_MESSAGE[:MAX_DETAIL_CHARS],
    )
    bybit = decode_dialect_reply(BYBIT, with_id(BYBIT_BAD_TOPIC, "req_id", "17"))
    assert bybit == DialectReply(
        kind=ERROR,
        method=ControlMethod.SUBSCRIBE,
        request_id=17,
        error_message="error:handler not found,topic:nosuchtopic.BTCUSDT",
    )


ID_FRAMES = [
    (OKX, OKX_SUBSCRIBED, "id"),
    (OKX, OKX_ERROR, "id"),
    (BYBIT, BYBIT_SUBSCRIBED, "req_id"),
    (BYBIT, BYBIT_BAD_TOPIC, "req_id"),
    (BYBIT, BYBIT_PONG, "req_id"),
]


@pytest.mark.parametrize(
    ("dialect", "frame", "key"),
    ID_FRAMES,
    ids=["okx-ack", "okx-error", "bybit-ack", "bybit-error", "bybit-pong"],
)
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1", 1),
        ("9007199254740991", MAX_REQUEST_ID),
        ("9007199254740992", None),
        ("0", None),
        ("01", None),
        ("-1", None),
        ("1.0", None),
        (" 1", None),
        (chr(0xFF11), None),  # FULLWIDTH DIGIT ONE: a decimal to Python, not to this seam
        (1, None),
        (None, None),
        ("sub1", None),
    ],
)
def test_only_an_id_this_seam_writes_is_read_back(
    dialect: ControlDialect, frame: str, key: str, value: object, expected: int | None
) -> None:
    reply = decode_dialect_reply(dialect, with_id(frame, key, value))
    assert reply is not None
    assert reply.request_id == expected


def test_venue_texts_are_cut_and_made_printable() -> None:
    frame = with_id(BYBIT_BAD_TOPIC, "ret_msg", "line1\nline2 " + "y" * 300)
    reply = decode_dialect_reply(BYBIT, frame)
    assert reply is not None
    assert reply.error_message.startswith("line1?line2 y")
    assert len(reply.error_message) == MAX_DETAIL_CHARS
    assert reply.error_message.isascii()


def test_binance_replies_stay_with_the_binance_decoder() -> None:
    with pytest.raises(ValueError, match="BINANCE"):
        decode_dialect_reply(ControlDialect.BINANCE, '{"result":null,"id":1}')
    with pytest.raises(TypeError, match="ControlDialect"):
        decode_dialect_reply("OKX", OKX_PONG_TEXT)  # type: ignore[arg-type]


# --- the reply value -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "ACK", "method": ControlMethod.SUBSCRIBE},
        {"kind": ACK, "method": "SUBSCRIBE"},
        {"kind": PONG, "method": ControlMethod.SUBSCRIBE},
        {"kind": PONG, "method": None},
        {"kind": ACK, "method": ControlMethod.PING},
        {"kind": ACK, "method": None},
        {"kind": ERROR, "method": ControlMethod.LIST_SUBSCRIPTIONS},
        {"kind": ACK, "method": ControlMethod.SUBSCRIBE, "error_code": "60018"},
        {"kind": PONG, "method": ControlMethod.PING, "error_message": "x"},
        {"kind": PONG, "method": ControlMethod.PING, "names": ("tickers:BTC-USDT-SWAP",)},
        {"kind": ERROR, "method": None, "names": ("tickers:BTC-USDT-SWAP",)},
        {"kind": ACK, "method": ControlMethod.SUBSCRIBE, "names": ["a"]},
        {"kind": ACK, "method": ControlMethod.SUBSCRIBE, "names": ("",)},
        {"kind": ACK, "method": ControlMethod.SUBSCRIBE, "request_id": 0},
        {"kind": ACK, "method": ControlMethod.SUBSCRIBE, "request_id": True},
        {"kind": ERROR, "method": None, "error_message": "two\nlines"},
        {"kind": ERROR, "method": None, "error_code": "x" * (MAX_DETAIL_CHARS + 1)},
    ],
)
def test_an_incoherent_reply_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises((TypeError, ValueError)):
        DialectReply(**fields)
