"""The Kraken dialect of the stream seam (Kraken plan .cache/kr-design/PLAN.md, task KR4).

Every expected text is written from a source, never derived from the code under test:

* the DOC copies of 2026-10-16 (.cache/kr-design/account-costs-history/evidence/docs:
  exchange_guides_futures_websockets.md "Subscribe request", the book feed page
  exchange_api-reference_futures-websocket_book.md "Response Success" and "Response Error",
  exchange_guides_futures_ratelimits.md "Websocket Limits");
* the keyless public sessions of 2026-10-16 to wss://futures.kraken.com/ws/v1
  (.cache/kr-design/kraken-api/ws_probe.py, the frames it sent, and
  fixtures/ws_public_session.json and ws_errors_and_book_sol.json, the frames it received),
  copied here as compact JSON: the ``info`` greeting, ``subscribed`` for book, the two ``alert``
  answers (the DOC says ``error``), and one data frame of each public feed.

The frames are public market data; no key, challenge or private feed exists in this file except
as a name that must be REFUSED.
"""

import json
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    DIALECT_METHODS,
    KRAKEN_HEARTBEAT_FEED,
    KRAKEN_PRODUCT_FEEDS,
    KRAKEN_PUBLIC_FEEDS,
    MAX_KRAKEN_PRODUCT_CHARS,
    MAX_PARAMS_PER_FRAME,
    MAX_REPLY_CHARS,
    PING_RULES,
    SUBSCRIBE_BUDGET_RULES,
    BudgetKind,
    BudgetRule,
    ControlDialect,
    ControlMethod,
    DialectReply,
    DialectReplyKind,
    KrakenFeedArg,
    PingRule,
    PingTrigger,
    StreamControl,
    StreamRoute,
    SubscribeBudget,
    decode_dialect_reply,
    encode_control,
    next_ping_due_ns,
)

KRAKEN = ControlDialect.KRAKEN
SUBSCRIBE = ControlMethod.SUBSCRIBE
UNSUBSCRIBE = ControlMethod.UNSUBSCRIBE
ACK = DialectReplyKind.ACK
ERROR = DialectReplyKind.ERROR
START_UTC_NS = 1_792_122_978_765 * NS_PER_MS
CONNECTED = 70 * NS_PER_S

# The frames the keyless probe of 2026-10-16 SENT (ws_probe.py ``subs``), with one product list
# for book (the probe sent the same frame), as Python data.
PROBE_SUBSCRIBES: list[dict[str, object]] = [
    {"event": "subscribe", "feed": "heartbeat"},
    {"event": "subscribe", "feed": "book", "product_ids": ["PF_XBTUSD", "PF_ETHUSD"]},
    {"event": "subscribe", "feed": "ticker", "product_ids": ["PF_XBTUSD"]},
]

# Frames the probe RECEIVED (fixtures of 2026-10-16), compact JSON.
INFO = '{"event":"info","version":1}'
SUBSCRIBED_BOOK = '{"event":"subscribed","feed":"book","product_ids":["PF_SOLUSD"]}'
ALERT_PRODUCT = (
    '{"event":"alert","message":"Couldn\'t subscribe to invalid product `PF_NOSUCHUSD`"}'
)
ALERT_FEED = '{"event":"alert","message":"Couldn\'t subscribe to invalid feed"}'
BOOK_DELTA = (
    '{"feed":"book","product_id":"PF_SOLUSD","side":"buy","seq":9609383,"price":105.05,'
    '"qty":0.0,"timestamp":1792123260808}'
)
BOOK_SNAPSHOT = (
    '{"feed":"book_snapshot","product_id":"PF_ETHUSD","timestamp":1792122978765,"seq":31006909,'
    '"tickSize":null,"bids":[{"price":2437.9,"qty":0.164}],"asks":[{"price":2438.0,"qty":1.435}]}'
)
TICKER_LITE = (
    '{"premium":0.1,"product_id":"PF_ALGOUSD","feed":"ticker_lite","bid":0.11656,"ask":0.11669,'
    '"change":6.82,"volume":4122618.0,"tag":"perpetual","pair":"ALGO:USD","dtm":0,'
    '"maturityTime":0,"volumeQuote":462938.77165}'
)
TRADE = (
    '{"product_id":"PF_ONDOUSD","feed":"trade","uid":"9c3d62d1-6aea-4a5a-b0a3-de4ea97520fc",'
    '"side":"sell","type":"fill","time":1792122978852,"qty":1669.0,"price":0.4649,"seq":11571}'
)
HEARTBEAT = '{"feed":"heartbeat","time":1792122985816}'
# The DOC shapes (book feed page): the error the live service spells "alert", and the other ACKs.
DOC_ERROR = '{"event":"error","message":"Invalid product id"}'
DOC_UNSUBSCRIBED = '{"event":"unsubscribed","feed":"book","product_ids":["PF_XBTUSD"]}'
DOC_SUBSCRIBED_FAILED = '{"event":"subscribed_failed","feed":"book","product_ids":["PF_XBTUSD"]}'
DOC_UNSUBSCRIBED_FAILED = (
    '{"event":"unsubscribed_failed","feed":"book","product_ids":["PF_XBTUSD"]}'
)

# The private side of Kraken, which no Kraken stream name of this seam may hold (DOC: the private
# catalogue and the challenge event).
PRIVATE_FEEDS = [
    "open_orders",
    "open_orders_verbose",
    "open_position",
    "open_positions",
    "balances",
    "fills",
    "account_log",
    "notifications",
    "notifications_auth",
    "challenge",
]


def control(method: ControlMethod, *names: str, request_id: int = 1) -> StreamControl:
    return StreamControl(method, names, request_id, KRAKEN)


# --- the route, the methods and the ping rule ----------------------------------------------------


def test_the_kraken_route_is_the_derivatives_stream_endpoint() -> None:
    """DOC: wss://futures.kraken.com/ws/v1; one route, one dialect."""
    assert StreamRoute.KRAKEN_PUBLIC.path == "/ws/v1"
    assert StreamRoute.KRAKEN_PUBLIC.dialect is KRAKEN
    assert [route for route in StreamRoute if route.dialect is KRAKEN] == [
        StreamRoute.KRAKEN_PUBLIC
    ]


def test_kraken_subscribes_and_unsubscribes_and_has_no_ping_message() -> None:
    assert DIALECT_METHODS[KRAKEN] == {SUBSCRIBE, UNSUBSCRIBE}
    for method in (ControlMethod.PING, ControlMethod.LIST_SUBSCRIPTIONS):
        with pytest.raises(ValueError, match="the KRAKEN dialect has no"):
            StreamControl(method, (), 1, KRAKEN)


def test_kraken_pings_at_the_protocol_level_every_30_seconds_by_default() -> None:
    """KR4: a WebSocket protocol ping every venue.kraken.ws_ping_s (30); the heartbeat feed proves
    the connection alive. The caller sends no PING message, so no PING is ever due."""
    assert PING_RULES[KRAKEN] == PingRule(PingTrigger.PROTOCOL, 30_000)
    for last_ping, last_frame in ((None, None), (5 * NS_PER_S, None), (None, 9 * NS_PER_S)):
        due = next_ping_due_ns(
            KRAKEN,
            connected_mono_ns=CONNECTED,
            last_ping_mono_ns=last_ping,
            last_frame_mono_ns=last_frame,
        )
        assert due is None
    assert KRAKEN_HEARTBEAT_FEED == "heartbeat"
    assert KRAKEN_HEARTBEAT_FEED in KRAKEN_PUBLIC_FEEDS


@pytest.mark.parametrize("interval", [60_001, 120_000, 0, 999])
def test_a_protocol_ping_rule_outside_1_to_60_seconds_is_refused(interval: int) -> None:
    """Mutation K4-2: a ping interval above 60 s (Kraken closes the connection at 60 s)."""
    with pytest.raises(ValueError, match="interval_ms"):
        PingRule(PingTrigger.PROTOCOL, interval)
    assert PingRule(PingTrigger.PROTOCOL, 60_000).interval_ms == 60_000


# --- the feeds and the names ---------------------------------------------------------------------


def test_the_public_feeds_are_the_documented_five() -> None:
    assert {"book", "ticker", "ticker_lite", "trade"} == KRAKEN_PRODUCT_FEEDS
    assert {"book", "ticker", "ticker_lite", "trade", "heartbeat"} == KRAKEN_PUBLIC_FEEDS
    assert not KRAKEN_PUBLIC_FEEDS & set(PRIVATE_FEEDS)


@pytest.mark.parametrize(
    ("arg", "name"),
    [
        (KrakenFeedArg("book", "PF_XBTUSD"), "book:PF_XBTUSD"),
        (KrakenFeedArg("ticker", "PF_XBTUSD"), "ticker:PF_XBTUSD"),
        (KrakenFeedArg("ticker_lite", "PF_ALGOUSD"), "ticker_lite:PF_ALGOUSD"),
        (KrakenFeedArg("trade", "PF_ONDOUSD"), "trade:PF_ONDOUSD"),
        (KrakenFeedArg("heartbeat"), "heartbeat"),
        (KrakenFeedArg("book", "FF_XBTUSD_261225"), "book:FF_XBTUSD_261225"),
        (KrakenFeedArg("ticker", "PI_XBTUSD"), "ticker:PI_XBTUSD"),
        (KrakenFeedArg("ticker", "OF_XBTUSD_261030_100000_C"), "ticker:OF_XBTUSD_261030_100000_C"),
        (KrakenFeedArg("book", "PF_ANTHROPICXUSD"), "book:PF_ANTHROPICXUSD"),
    ],
    ids=["book", "ticker", "ticker-lite", "trade", "heartbeat", "dated", "inverse", "option",
         "longest-live-symbol"],
)  # fmt: skip
def test_a_kraken_argument_has_one_name(arg: KrakenFeedArg, name: str) -> None:
    assert arg.name == name
    assert KrakenFeedArg.parse(name) == arg


@pytest.mark.parametrize(
    "name",
    [
        "",
        "book",  # a product feed names its product
        "book:",
        ":PF_XBTUSD",
        "heartbeat:PF_XBTUSD",  # the heartbeat names none
        "heartbeat:",
        "BOOK:PF_XBTUSD",
        "book:pf_xbtusd",  # Kraken product ids are upper case
        "book:PF_XBTUSD:x",
        "book:PF__XBTUSD",
        "book:_PF_XBTUSD",
        "book:PF_XBTUSD_",
        "book:PF-XBTUSD",
        "book:PF_XBT USD",
        "book:" + "P" * (MAX_KRAKEN_PRODUCT_CHARS + 1),
        "tickers:BTC-USDT-SWAP",  # an OKX name
        "tickers.BTCUSDT",  # a Bybit topic
        "btcusdt@bookTicker",  # a Binance stream
        '{"feed":"book","product_ids":["PF_XBTUSD"]}',
        "book_snapshot:PF_XBTUSD",  # a message type, not a feed one subscribes
        *(f"{feed}:PF_XBTUSD" for feed in PRIVATE_FEEDS),
        *PRIVATE_FEEDS,
    ],
)
def test_any_other_kraken_spelling_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="Kraken"):
        KrakenFeedArg.parse(name)


@pytest.mark.parametrize("feed", PRIVATE_FEEDS)
def test_a_private_feed_can_never_be_subscribed_through_the_seam(feed: str) -> None:
    """The /ws/v1 route also serves the private feeds behind a signed challenge; the seam admits
    the public feeds only, whatever the caller writes (the private feeds are KR17's, in sbox)."""
    with pytest.raises(ValueError, match="Kraken feed"):
        KrakenFeedArg(feed, "PF_XBTUSD")
    with pytest.raises(ValueError, match="Kraken feed"):
        KrakenFeedArg(feed)
    for name in (feed, f"{feed}:PF_XBTUSD"):
        with pytest.raises(ValueError, match="parameter 0 is not a Kraken feed name"):
            control(SUBSCRIBE, name)


@pytest.mark.parametrize(
    "fields",
    [
        {"feed": 1},
        {"feed": "book", "product_id": 5},
        {"feed": "book", "product_id": None},
        {"feed": "heartbeat", "product_id": "PF_XBTUSD"},
        {"feed": "book", "product_id": "P" * (MAX_KRAKEN_PRODUCT_CHARS + 1)},
    ],
)
def test_a_kraken_argument_refuses_a_field_that_does_not_fit(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="Kraken"):
        KrakenFeedArg(**fields)


@pytest.mark.parametrize("name", [5, None, b"heartbeat", ["book:PF_XBTUSD"]])
def test_parse_refuses_what_is_not_text_with_a_value_error(name: Any) -> None:
    """``parse`` answers anything that is not a str with the ValueError of its contract, never an
    AttributeError or a TypeError from inside (review of KR4)."""
    with pytest.raises(ValueError, match="Kraken stream name is a string"):
        KrakenFeedArg.parse(name)


class _Text(str):
    """A str subclass: it may override equality and hashing, so the seam refuses it."""

    __slots__ = ()


def test_a_feed_or_a_product_must_be_exactly_a_str() -> None:
    with pytest.raises(ValueError, match="Kraken feed"):
        KrakenFeedArg(_Text("book"), "PF_XBTUSD")
    with pytest.raises(ValueError, match="Kraken product id"):
        KrakenFeedArg("book", _Text("PF_XBTUSD"))
    with pytest.raises(ValueError, match="Kraken feed"):
        KrakenFeedArg(_Text("heartbeat"))


def test_the_longest_product_id_is_a_stream_name() -> None:
    longest = KrakenFeedArg("ticker_lite", "P" * MAX_KRAKEN_PRODUCT_CHARS)
    assert MAX_KRAKEN_PRODUCT_CHARS == 64
    assert len(longest.name) == 76
    assert control(SUBSCRIBE, longest.name).params == (longest.name,)


# --- the frame rules -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("names", "message"),
    [
        (("book:PF_XBTUSD", "ticker:PF_XBTUSD"), "share one feed"),
        (("book:PF_XBTUSD", "heartbeat"), "share one feed"),
        (("book:PF_XBTUSD", "book:PF_XBTUSD"), "each product once"),
        (("heartbeat", "heartbeat"), "each product once"),
        (("book:PF_XBTUSD", "book:pf_ethusd"), "parameter 1 is not a Kraken feed name"),
    ],
    ids=["two-feeds", "heartbeat-with-a-feed", "repeated-product", "two-heartbeats", "bad-second"],
)
@pytest.mark.parametrize("method", [SUBSCRIBE, UNSUBSCRIBE])
def test_a_kraken_frame_names_one_feed_and_each_product_once(
    names: tuple[str, ...], message: str, method: ControlMethod
) -> None:
    with pytest.raises(ValueError, match=message):
        control(method, *names)


def test_a_kraken_frame_keeps_the_shared_bounds() -> None:
    fifty = tuple(f"trade:PF_S{index}USD" for index in range(MAX_PARAMS_PER_FRAME))
    assert len(control(SUBSCRIBE, *fifty).params) == 50
    with pytest.raises(ValueError, match="1 to 50"):
        control(SUBSCRIBE, *fifty, "trade:PF_LASTUSD")
    with pytest.raises(ValueError, match="1 to 50"):
        control(SUBSCRIBE)
    with pytest.raises(ValueError, match="request_id"):
        control(SUBSCRIBE, "heartbeat", request_id=0)


# --- the encoder ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (control(SUBSCRIBE, "heartbeat"), '{"event":"subscribe","feed":"heartbeat"}'),
        (
            control(SUBSCRIBE, "book:PF_XBTUSD", "book:PF_ETHUSD"),
            '{"event":"subscribe","feed":"book","product_ids":["PF_XBTUSD","PF_ETHUSD"]}',
        ),
        (
            control(SUBSCRIBE, "ticker:PF_XBTUSD"),
            '{"event":"subscribe","feed":"ticker","product_ids":["PF_XBTUSD"]}',
        ),
        (
            control(SUBSCRIBE, "ticker:PI_XBTUSD", "ticker:FI_ETHUSD_210625"),  # the DOC example
            '{"event":"subscribe","feed":"ticker","product_ids":["PI_XBTUSD","FI_ETHUSD_210625"]}',
        ),
        (
            control(SUBSCRIBE, "ticker_lite:PF_ALGOUSD"),
            '{"event":"subscribe","feed":"ticker_lite","product_ids":["PF_ALGOUSD"]}',
        ),
        (
            control(SUBSCRIBE, "trade:PF_ONDOUSD"),
            '{"event":"subscribe","feed":"trade","product_ids":["PF_ONDOUSD"]}',
        ),
        (
            control(UNSUBSCRIBE, "book:PF_SOLUSD"),
            '{"event":"unsubscribe","feed":"book","product_ids":["PF_SOLUSD"]}',
        ),
        (control(UNSUBSCRIBE, "heartbeat"), '{"event":"unsubscribe","feed":"heartbeat"}'),
    ],
    ids=["heartbeat", "book-two", "ticker", "doc-example", "ticker-lite", "trade", "unsubscribe",
         "unsubscribe-heartbeat"],
)  # fmt: skip
def test_kraken_frames_are_the_documented_shapes(message: StreamControl, expected: str) -> None:
    assert encode_control(message) == expected


def test_the_frames_are_the_ones_the_live_service_answered() -> None:
    """The probe of 2026-10-16 sent these frames (json.dumps with the default separators) and got
    ``subscribed`` for each: the seam's compact frames are the same JSON values, keys in order."""
    seam = [
        control(SUBSCRIBE, "heartbeat"),
        control(SUBSCRIBE, "book:PF_XBTUSD", "book:PF_ETHUSD"),
        control(SUBSCRIBE, "ticker:PF_XBTUSD"),
    ]
    for message, probe in zip(seam, PROBE_SUBSCRIBES, strict=True):
        sent = json.loads(encode_control(message))
        assert sent == probe
        assert list(sent) == list(probe)


def test_a_kraken_frame_carries_no_request_id() -> None:
    first = encode_control(control(SUBSCRIBE, "book:PF_XBTUSD", request_id=1))
    last = encode_control(control(SUBSCRIBE, "book:PF_XBTUSD", request_id=2**53 - 1))
    assert first == last
    assert "id" not in json.loads(first)


PRODUCT = st.from_regex(r"[A-Z0-9]{1,8}(?:_[A-Z0-9]{1,8}){0,3}", fullmatch=True)


@given(
    feed=st.sampled_from(sorted(KRAKEN_PRODUCT_FEEDS)),
    products=st.lists(PRODUCT, min_size=1, max_size=MAX_PARAMS_PER_FRAME, unique=True),
    method=st.sampled_from([SUBSCRIBE, UNSUBSCRIBE]),
)
def test_every_kraken_frame_is_a_public_subscription_and_nothing_else(
    feed: str, products: list[str], method: ControlMethod
) -> None:
    """A property: whatever public names a caller builds, the frame holds exactly the event, the
    public feed and its products in order; never a key, a challenge or an id."""
    names = tuple(KrakenFeedArg(feed, product).name for product in products)
    sent = json.loads(encode_control(control(method, *names)))
    assert list(sent) == ["event", "feed", "product_ids"]
    assert sent == {"event": method.value.lower(), "feed": feed, "product_ids": products}


# --- the replies ---------------------------------------------------------------------------------


def test_the_captured_kraken_replies_are_read() -> None:
    assert decode_dialect_reply(KRAKEN, SUBSCRIBED_BOOK) == DialectReply(
        kind=ACK, method=SUBSCRIBE, names=("book:PF_SOLUSD",)
    )
    assert decode_dialect_reply(KRAKEN, ALERT_PRODUCT) == DialectReply(
        kind=ERROR,
        method=None,
        error_message="Couldn't subscribe to invalid product `PF_NOSUCHUSD`",
    )
    assert decode_dialect_reply(KRAKEN, ALERT_FEED) == DialectReply(
        kind=ERROR, method=None, error_message="Couldn't subscribe to invalid feed"
    )


def test_the_documented_kraken_replies_are_read() -> None:
    """Plan law 13: the live ``alert`` and the DOC ``error`` are both an ERROR (a named test of
    the discrepancy); the failed events name their method and, like the ACK, their products (DOC
    "Response Success": the same fields for the four events; review of KR4)."""
    assert decode_dialect_reply(KRAKEN, DOC_ERROR) == DialectReply(
        kind=ERROR, method=None, error_message="Invalid product id"
    )
    assert decode_dialect_reply(KRAKEN, DOC_UNSUBSCRIBED) == DialectReply(
        kind=ACK, method=UNSUBSCRIBE, names=("book:PF_XBTUSD",)
    )
    assert decode_dialect_reply(KRAKEN, DOC_SUBSCRIBED_FAILED) == DialectReply(
        kind=ERROR, method=SUBSCRIBE, names=("book:PF_XBTUSD",)
    )
    assert decode_dialect_reply(KRAKEN, DOC_UNSUBSCRIBED_FAILED) == DialectReply(
        kind=ERROR, method=UNSUBSCRIBE, names=("book:PF_XBTUSD",)
    )


def test_a_failed_subscription_names_exactly_what_the_control_asked_for() -> None:
    """Review of KR4: a Kraken frame has no request id, so the names of a failed SUBSCRIBE or
    UNSUBSCRIBE are the only way to tell which subscription failed (the hub resubscribes or
    raises its alarm for exactly those). An unreadable or private argument names nothing, and an
    ``alert`` or ``error`` names no stream, as it names no method."""
    sent = control(SUBSCRIBE, "ticker:PF_XBTUSD", "ticker:PF_ETHUSD")
    frame = (
        '{"event":"subscribed_failed","feed":"ticker","product_ids":["PF_XBTUSD","PF_ETHUSD"],'
        '"message":"Subscription failed"}'
    )
    assert decode_dialect_reply(KRAKEN, frame) == DialectReply(
        kind=ERROR, method=SUBSCRIBE, names=sent.params, error_message="Subscription failed"
    )
    heartbeat = '{"event":"unsubscribed_failed","feed":"heartbeat"}'
    assert decode_dialect_reply(KRAKEN, heartbeat) == DialectReply(
        kind=ERROR, method=UNSUBSCRIBE, names=("heartbeat",)
    )
    for unreadable in (
        '{"event":"subscribed_failed","feed":"fills","product_ids":["PF_XBTUSD"]}',
        '{"event":"subscribed_failed","feed":"book","product_ids":{"PF_XBTUSD":1}}',
        '{"event":"subscribed_failed","feed":"book"}',
    ):
        assert decode_dialect_reply(KRAKEN, unreadable) == DialectReply(
            kind=ERROR, method=SUBSCRIBE
        )
    alert = '{"event":"alert","feed":"book","product_ids":["PF_XBTUSD"],"message":"x"}'
    assert decode_dialect_reply(KRAKEN, alert) == DialectReply(
        kind=ERROR, method=None, error_message="x"
    )


@pytest.mark.parametrize(
    ("fields", "accepted"),
    [
        ({"kind": ERROR, "method": SUBSCRIBE}, True),
        ({"kind": ERROR, "method": UNSUBSCRIBE}, True),
        ({"kind": ERROR, "method": SUBSCRIBE, "request_id": 7}, False),
        ({"kind": ERROR, "method": None}, False),
        ({"kind": ERROR, "method": ControlMethod.PING}, False),
    ],
)  # fmt: skip
def test_only_a_failed_subscription_without_an_id_may_name_streams(
    fields: dict[str, Any], accepted: bool
) -> None:
    """The reply invariant: an ACK names streams, and so does an ERROR of a SUBSCRIBE or an
    UNSUBSCRIBE that carries no request id (Kraken); an ERROR with an id (Bybit, OKX) is matched
    by its id, and one that names no method or answers a PING names no stream."""
    names = ("book:PF_XBTUSD",)
    if accepted:
        assert DialectReply(**fields, names=names).names == names
    else:
        with pytest.raises(ValueError, match="names a stream"):
            DialectReply(**fields, names=names)
    assert DialectReply(**fields).names == ()


def test_an_ack_names_each_product_as_the_subscribe_did() -> None:
    sent = control(SUBSCRIBE, "book:PF_XBTUSD", "book:PF_ETHUSD")
    frame = '{"event":"subscribed","feed":"book","product_ids":["PF_XBTUSD","PF_ETHUSD"]}'
    reply = decode_dialect_reply(KRAKEN, frame)
    assert reply is not None
    assert reply.names == sent.params
    heartbeat = decode_dialect_reply(KRAKEN, '{"event":"subscribed","feed":"heartbeat"}')
    assert heartbeat == DialectReply(kind=ACK, method=SUBSCRIBE, names=("heartbeat",))
    assert reply.request_id is None


@pytest.mark.parametrize(
    "frame",
    [
        '{"event":"subscribed"}',
        '{"event":"subscribed","feed":1}',
        '{"event":"subscribed","feed":"book"}',
        '{"event":"subscribed","feed":"book","product_ids":"PF_XBTUSD"}',
        '{"event":"subscribed","feed":"book","product_ids":"PFXBTUSD"}',
        '{"event":"subscribed","feed":"book","product_ids":{"PF_XBTUSD":1}}',
        '{"event":"subscribed","feed":"book","product_ids":[1]}',
        '{"event":"subscribed","feed":"book","product_ids":["pf_xbtusd"]}',
        '{"event":"subscribed","feed":"heartbeat","product_ids":["PF_XBTUSD"]}',
        '{"event":"subscribed","feed":"fills"}',
        '{"event":"subscribed","feed":"open_orders","product_ids":["PF_XBTUSD"]}',
    ],
    ids=["no-feed", "number-feed", "book-without-products", "products-text",
         "products-text-without-underscore", "products-object", "product-number", "lower-case",
         "heartbeat-with-product", "private-feed", "private-feed-products"],
)  # fmt: skip
def test_an_ack_with_an_unreadable_or_private_argument_names_nothing(frame: str) -> None:
    assert decode_dialect_reply(KRAKEN, frame) == DialectReply(kind=ACK, method=SUBSCRIBE)


@pytest.mark.parametrize(
    "frame",
    [
        INFO,
        BOOK_DELTA,
        BOOK_SNAPSHOT,
        TICKER_LITE,
        TRADE,
        HEARTBEAT,  # liveness and the clock: the venue's decoder reads it
        '{"event":"challenge","message":"c100b894-1729-464d-ace1-52dbce11db42"}',
        '{"event":"subscribe","feed":"book","product_ids":["PF_XBTUSD"]}',  # our own frame
        '{"event":1}',
        '{"event":["subscribed"]}',  # an unhashable event never raises (review of KR4)
        '{"event":{"subscribed":1}}',
        "pong",
        "",
        "[]",
        "not json",
        "[" * 2_000,
    ],
    ids=["info", "book-delta", "book-snapshot", "ticker-lite", "trade", "heartbeat", "challenge",
         "echo-of-a-request", "number-event", "list-event", "object-event", "okx-pong", "empty",
         "array", "not-json",
         "deep-nesting"],
)  # fmt: skip
def test_anything_else_on_a_kraken_connection_is_not_a_reply(frame: str) -> None:
    assert decode_dialect_reply(KRAKEN, frame) is None


def test_a_kraken_frame_longer_than_the_reply_bound_is_left_to_the_venue_decoder() -> None:
    padding = MAX_REPLY_CHARS - len(SUBSCRIBED_BOOK)
    longest = SUBSCRIBED_BOOK[:-1] + ',"pad":"' + "x" * (padding - len(',"pad":""')) + '"}'
    assert len(longest) == MAX_REPLY_CHARS
    assert decode_dialect_reply(KRAKEN, longest) is not None
    assert decode_dialect_reply(KRAKEN, longest[:-2] + 'x"}') is None


def test_a_kraken_message_is_cut_and_made_printable() -> None:
    frame = json.dumps({"event": "alert", "message": "line1\nline2 " + "y" * 300})
    reply = decode_dialect_reply(KRAKEN, frame)
    assert reply is not None
    assert reply.error_message.startswith("line1?line2 y")
    assert reply.error_message.isascii()
    assert decode_dialect_reply(KRAKEN, '{"event":"alert","message":5}') == DialectReply(
        kind=ERROR, method=None
    )


# --- the budget ----------------------------------------------------------------------------------


def budget() -> tuple[SubscribeBudget, ManualClock]:
    clock = ManualClock(START_UTC_NS, start_monotonic_ns=CONNECTED)
    return SubscribeBudget(KRAKEN, clock), clock


def test_kraken_has_its_own_budget_of_100_requests_a_second() -> None:
    """DOC "Websocket Limits": Requests 100, replenish period 1 second."""
    assert SUBSCRIBE_BUDGET_RULES[KRAKEN] == BudgetRule(BudgetKind.REQUESTS_PER_SECOND, 100)
    meter, _ = budget()
    assert meter.rule is SUBSCRIBE_BUDGET_RULES[KRAKEN]
    assert meter.args_chars == 0


def test_kraken_admits_100_requests_in_a_second_and_refuses_the_101st() -> None:
    meter, clock = budget()
    for index in range(100):
        method = SUBSCRIBE if index % 2 else UNSUBSCRIBE
        assert meter.try_acquire(control(method, f"trade:PF_S{index}USD"))
        clock.advance_ns(5 * NS_PER_MS)  # 100 requests in 0.5 s
    assert meter.try_acquire(control(SUBSCRIBE, "heartbeat")) is False
    # the first request was at 0 s; it stops counting at exactly 1 s
    clock.advance_ns(500 * NS_PER_MS - 1)
    assert meter.try_acquire(control(SUBSCRIBE, "heartbeat")) is False
    clock.advance_ns(1)
    assert meter.try_acquire(control(SUBSCRIBE, "heartbeat"))
    assert meter.try_acquire(control(SUBSCRIBE, "heartbeat")) is False


def test_a_refused_kraken_request_does_not_extend_the_window() -> None:
    meter, clock = budget()
    for _ in range(100):
        assert meter.try_acquire(control(SUBSCRIBE, "heartbeat"))
    for _ in range(9):
        clock.advance_ns(100 * NS_PER_MS)
        assert meter.try_acquire(control(SUBSCRIBE, "heartbeat")) is False
    clock.advance_ns(100 * NS_PER_MS)
    assert sum(meter.try_acquire(control(SUBSCRIBE, "heartbeat")) for _ in range(150)) == 100


def test_the_kraken_budget_refuses_a_control_of_another_dialect() -> None:
    meter, _ = budget()
    other = StreamControl(SUBSCRIBE, ("tickers:BTC-USDT-SWAP",), 1, ControlDialect.OKX)
    with pytest.raises(ValueError, match="dialect"):
        meter.try_acquire(other)
