"""sbox's private sessions against loopback WebSocket fakes of the four venues (SI5, ATK-21).

Each session opens a real TLS WebSocket to its allow-listed host's loopback origin, logs on with
the SI4 values, subscribes with the fixed topic list and relays what the venue pushes. The fakes
record every frame sbox sends; the property tests show the outbound grammar never admits an order
operation.
"""

import json
import threading
from collections.abc import Callable, Iterator

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.safebox.gate.loopback import (
    CLOCK,
    LOOPBACK,
    Certs,
    HttpsFake,
    StaticKeys,
    VenueClock,
    WsFake,
    binance_key,
    binance_model,
    bybit_key,
    fake_binance,
    kraken_key,
    make_certs,
    okx_key,
)
from trader_safebox.gate.http import Connector, rehearsal_origins
from trader_safebox.gate.listenkey import KEEPALIVE_S, ListenKeys
from trader_safebox.gate.relay import Relay, Subscription
from trader_safebox.gate.senders import read_pool
from trader_safebox.gate.websock import (
    BYBIT_TOPICS,
    KRAKEN_FEEDS,
    STREAMS,
    PrivateSession,
    SessionError,
    StreamSpec,
    bybit_auth,
    kraken_challenge,
    kraken_subscribe,
    okx_login,
    outbound_allowed,
    ping_frame,
    relayable,
    subscribe_frames,
)
from trader_safebox.gate.weight import WeightBook
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.secret import Secret
from trader_safebox.wire import Venue

FB_UTC_NS = 1_790_000_000_000_000_000
SPEC = {spec.venue: spec for spec in reversed(STREAMS)}  # Binance: its USD_M stream
ORDER_OPS = (
    "order", "batch-orders", "cancel-order", "amend-order", "order.create", "order.cancel",
    "order.amend", "order.place", "sendorder", "cancelorder", "editorder", "unsubscribe",
    "cancel-batch-orders", "mass-cancel", "close-position",
)  # fmt: skip
SAFE_OPS = ("auth", "login", "subscribe", "ping", "challenge")


def keys() -> StaticKeys:
    return StaticKeys(
        {
            Venue.BINANCE: binance_key(),
            Venue.BYBIT: bybit_key(),
            Venue.OKX: okx_key(),
            Venue.KRAKEN: kraken_key(),
        }
    )


def wait_until(check: Callable[[], bool], timeout_s: float = 10.0) -> bool:
    deadline = CLOCK.monotonic_ns() + int(timeout_s * 1e9)
    pause = threading.Event()
    while not check():
        if CLOCK.monotonic_ns() > deadline:
            return False
        pause.wait(0.01)
    return True


class Collected:
    """Drains one relay subscription into a list (None is a gap)."""

    def __init__(self, subscription: Subscription) -> None:
        self.subscription = subscription
        self.items: list[str | None] = []

    def has(self, wanted: str | None) -> bool:
        self.items.extend(self.subscription.drain())
        return wanted in self.items


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("si5-certs"))


def session(  # noqa: PLR0913 - the seams of one session
    certs: Certs,
    spec: StreamSpec,
    ws: WsFake,
    relay: Relay,
    *,
    source: StaticKeys | None = None,
    listen: ListenKeys | None = None,
    clock: VenueClock | None = None,
    ping_s: float = 20,
) -> PrivateSession:
    return PrivateSession(
        spec,
        keys=source or keys(),
        relay=relay,
        context=certs.client(),
        origins=rehearsal_origins({spec.host: (LOOPBACK, ws.port)}),
        stamp_ms=lambda: CLOCK.now_utc_ns() // 1_000_000,
        clock=clock or CLOCK,
        listen_keys=listen,
        ping_s=ping_s,
    )


def running(target: PrivateSession) -> tuple[threading.Event, threading.Thread]:
    stop = threading.Event()
    thread = threading.Thread(target=target.run, args=(stop,), daemon=True)
    thread.start()
    return stop, thread


@pytest.fixture
def relay() -> Relay:
    return Relay()


# --- the outbound grammar ------------------------------------------------------------------------


def test_every_builder_makes_only_allowed_frames() -> None:
    frames = {
        Venue.BYBIT: [bybit_auth(bybit_key(), expires_ms=1), *subscribe_frames(Venue.BYBIT)],
        Venue.OKX: [okx_login(okx_key(), timestamp_s=1), *subscribe_frames(Venue.OKX)],
        Venue.KRAKEN: [
            kraken_challenge(kraken_key()),
            *kraken_subscribe(kraken_key(), challenge="abc"),
        ],
    }
    for venue, built in frames.items():
        ping = ping_frame(venue)
        for frame in [*built, *([ping] if ping is not None else [])]:
            assert outbound_allowed(venue, frame), (venue, frame)
    assert json.loads(subscribe_frames(Venue.BYBIT)[0])["args"] == list(BYBIT_TOPICS)
    assert len(frames[Venue.KRAKEN]) == 1 + len(KRAKEN_FEEDS)
    assert subscribe_frames(Venue.BINANCE) == ()
    assert ping_frame(Venue.BINANCE) is None
    assert ping_frame(Venue.KRAKEN) is None


@pytest.mark.parametrize(
    ("venue", "frame"),
    [
        (Venue.BYBIT, '{"op":"order.create","args":[{"symbol":"BTCUSDT"}]}'),
        (Venue.BYBIT, '{"op":"unsubscribe","args":["order"]}'),
        (Venue.BYBIT, '{"op":"subscribe","args":["order","orderbook.1.BTCUSDT"]}'),
        (Venue.BYBIT, '{"op":"ping","op":"order.create"}'),
        (Venue.BYBIT, '{"op":"auth","args":["k",1,"s"],"reqId":"x"}'),
        (Venue.OKX, '{"op":"order","args":[{"instId":"BTC-USDT-SWAP"}]}'),
        (Venue.OKX, '{"id":"1","op":"batch-orders","args":[]}'),
        (Venue.OKX, '{"op":"cancel-order","args":[{"clOrdId":"x"}]}'),
        (Venue.OKX, ('{"op":"login","args":[{"apiKey":"k","passphrase":"p","timestamp":"1",'
                     '"sign":"s","extra":"x"}]}')),
        (Venue.OKX, "pong"),
        (Venue.KRAKEN, ('{"event":"unsubscribe","feed":"fills","api_key":"k",'
                        '"original_challenge":"c","signed_challenge":"s"}')),
        (Venue.KRAKEN, ('{"event":"subscribe","feed":"book","api_key":"k",'
                        '"original_challenge":"c","signed_challenge":"s"}')),
        (Venue.KRAKEN, '{"event":"sendorder","api_key":"k"}'),
        (Venue.BINANCE, '{"method":"SUBSCRIBE","params":["btcusdt@aggTrade"],"id":1}'),
        (Venue.BINANCE, '{"method":"order.place","params":{}}'),
        (Venue.BYBIT, "not json"),
        (Venue.BYBIT, '{"op":"ping","x":NaN}'),
    ],
)  # fmt: skip
def test_order_operations_and_other_frames_are_never_allowed(venue: Venue, frame: str) -> None:
    assert not outbound_allowed(venue, frame)


_JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=8),
    lambda inner: (
        st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4)
    ),
    max_leaves=12,
)  # fmt: skip


@given(
    venue=st.sampled_from(list(Venue)),
    field=st.sampled_from(["op", "event", "method"]),
    op=st.sampled_from(ORDER_OPS + SAFE_OPS),
    args=_JSON,
    extra=st.dictionaries(st.sampled_from(["args", "feed", "api_key", "id"]), _JSON, max_size=3),
)
def test_property_no_outbound_order_operation_frame_is_ever_allowed(
    venue: Venue, field: str, op: str, args: object, extra: dict[str, object]
) -> None:
    frame = json.dumps({**extra, field: op, "args": args})
    if outbound_allowed(venue, frame):
        assert venue is not Venue.BINANCE
        assert op in SAFE_OPS


def test_the_venues_control_answers_are_not_relayed() -> None:
    assert not relayable(Venue.OKX, "pong")
    assert not relayable(Venue.BYBIT, '{"success":true,"op":"auth","conn_id":"c"}')
    assert not relayable(Venue.BYBIT, '{"success":true,"ret_msg":"pong","op":"ping"}')
    assert not relayable(Venue.KRAKEN, '{"event":"challenge","message":"m"}')
    assert relayable(Venue.BYBIT, '{"topic":"order","data":[]}')
    assert relayable(Venue.OKX, '{"arg":{"channel":"orders"},"data":[]}')
    assert relayable(Venue.BINANCE, '{"e":"ORDER_TRADE_UPDATE"}')


def test_a_stream_outside_the_allow_list_or_a_binance_stream_without_a_listen_key_is_refused(
    certs: Certs, relay: Relay
) -> None:
    for spec in (StreamSpec(Venue.BYBIT, "BYBIT_LINEAR", "evil.example.com", "/v5/private"),
                 StreamSpec(Venue.BYBIT, "BYBIT_LINEAR", "api.kraken.com", "/ws/v1"),
                 SPEC[Venue.BINANCE]):  # fmt: skip
        with pytest.raises(SessionError):
            PrivateSession(
                spec,
                keys=keys(),
                relay=relay,
                context=certs.client(),
                origins=rehearsal_origins({}),
                stamp_ms=lambda: 0,
                clock=CLOCK,
            )


# --- sessions ------------------------------------------------------------------------------------


@pytest.fixture
def bybit_ws(certs: Certs) -> Iterator[WsFake]:
    ws = WsFake(certs, Venue.BYBIT)
    yield ws
    ws.stop()


def test_bybit_authenticates_subscribes_pings_and_relays(
    certs: Certs, relay: Relay, bybit_ws: WsFake
) -> None:
    collected = Collected(relay.attach(Venue.BYBIT))
    stop, thread = running(session(certs, SPEC[Venue.BYBIT], bybit_ws, relay, ping_s=0.2))
    try:
        assert bybit_ws.subscribed.wait(10)
        event = '{"topic":"order","data":[{"orderLinkId":"x"}]}'
        bybit_ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert wait_until(lambda: '{"op":"ping"}' in bybit_ws.received)
    finally:
        stop.set()
        thread.join(10)
    assert wait_until(lambda: collected.has(None))
    received = list(bybit_ws.received)
    assert json.loads(received[0])["op"] == "auth"
    assert json.loads(received[1]) == {"op": "subscribe", "args": list(BYBIT_TOPICS)}
    assert all(outbound_allowed(Venue.BYBIT, frame) for frame in received)
    assert not [item for item in collected.items if item is not None and '"auth"' in item]


def test_a_refused_logon_ends_the_session_with_a_gap_and_subscribes_nothing(
    certs: Certs, relay: Relay, bybit_ws: WsFake
) -> None:
    wrong = HmacSigningKey(Secret(b"not-the-fake-secret"), bybit_key().api_key_id, None)
    collected = Collected(relay.attach(Venue.BYBIT))
    target = session(
        certs, SPEC[Venue.BYBIT], bybit_ws, relay, source=StaticKeys({Venue.BYBIT: wrong})
    )
    stop, thread = running(target)
    thread.join(10)
    stop.set()
    assert not thread.is_alive()
    assert wait_until(lambda: collected.has(None))
    assert [json.loads(frame)["op"] for frame in bybit_ws.received] == ["auth"]
    assert not bybit_ws.subscribed.is_set()


def test_okx_logs_in_before_it_subscribes_and_pings_with_its_text_ping(
    certs: Certs, relay: Relay
) -> None:
    ws = WsFake(certs, Venue.OKX)
    collected = Collected(relay.attach(Venue.OKX))
    stop, thread = running(session(certs, SPEC[Venue.OKX], ws, relay, ping_s=0.2))
    try:
        assert ws.subscribed.wait(10)
        event = '{"arg":{"channel":"orders","instType":"SWAP"},"data":[]}'
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert wait_until(lambda: "ping" in ws.received)
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert [json.loads(frame)["op"] for frame in ws.received[:2]] == ["login", "subscribe"]
    assert all(outbound_allowed(Venue.OKX, frame) for frame in ws.received)
    assert "pong" not in collected.items


def test_kraken_answers_its_challenge_and_subscribes_every_feed(certs: Certs, relay: Relay) -> None:
    ws = WsFake(certs, Venue.KRAKEN)
    collected = Collected(relay.attach(Venue.KRAKEN))
    stop, thread = running(session(certs, SPEC[Venue.KRAKEN], ws, relay))
    try:
        assert ws.subscribed.wait(10)
        event = '{"feed":"fills","fills":[]}'
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    sent = [json.loads(frame) for frame in ws.received]
    assert sent[0] == {"event": "challenge", "api_key": kraken_key().api_key_id}
    assert [frame["feed"] for frame in sent[1:]] == list(KRAKEN_FEEDS)
    assert not [item for item in collected.items if item is not None and "challenge" in item]


def test_the_binance_user_stream_uses_sbox_own_listen_key_and_sends_no_frame(
    certs: Certs, relay: Relay
) -> None:
    clock = VenueClock(utc_ns=FB_UTC_NS)
    venue = fake_binance(clock)
    server = HttpsFake(certs, binance_model(venue))
    ws = WsFake(certs, Venue.BINANCE, listen_keys=lambda: set(venue.listenkeys))
    pool = read_pool()
    listen = ListenKeys(
        keys=keys(),
        opener=Connector(
            context=certs.client(),
            origins=rehearsal_origins({"fapi.binance.com": (LOOPBACK, server.port)}),
            clock=clock,
        ),
        pool=pool,
        weights=WeightBook(),
        clock=clock,
    )
    collected = Collected(relay.attach(Venue.BINANCE))
    target = session(certs, SPEC[Venue.BINANCE], ws, relay, listen=listen, clock=clock)
    stop, thread = running(target)
    try:
        assert ws.subscribed.wait(10)
        (value,) = venue.listenkeys
        assert ws.paths == ["/ws/" + value]
        event = '{"e":"ORDER_TRADE_UPDATE","o":{"c":"x"}}'
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
        clock.advance((KEEPALIVE_S + 1) * 1_000_000_000)
        assert wait_until(lambda: [row.method for row in server.requests()] == ["POST", "PUT"])
    finally:
        stop.set()
        thread.join(10)
        pool.stop()
        ws.stop()
        server.stop()
    assert ws.received == []
    assert not [item for item in collected.items if item is not None and value in item]


def test_a_venue_without_a_key_opens_nothing_and_leaves_a_gap(
    certs: Certs, relay: Relay, bybit_ws: WsFake
) -> None:
    collected = Collected(relay.attach(Venue.BYBIT))
    target = session(certs, SPEC[Venue.BYBIT], bybit_ws, relay, source=StaticKeys({}))
    target.run(threading.Event())
    assert collected.has(None)
    assert bybit_ws.paths == []
    assert bybit_ws.received == []


def test_a_refused_okx_login_ends_the_session_before_any_subscribe(
    certs: Certs, relay: Relay
) -> None:
    ws = WsFake(certs, Venue.OKX)
    wrong = HmacSigningKey(Secret(b"not-the-fake-secret"), okx_key().api_key_id, Secret(b"p"))
    collected = Collected(relay.attach(Venue.OKX))
    try:
        target = session(certs, SPEC[Venue.OKX], ws, relay, source=StaticKeys({Venue.OKX: wrong}))
        target.run(threading.Event())
        assert collected.has(None)
        assert wait_until(ws.closed.is_set)
        assert [json.loads(frame)["op"] for frame in ws.received] == ["login"]
    finally:
        ws.stop()
