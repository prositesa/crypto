"""sbox's private sessions against loopback WebSocket fakes of the four venues (SI5, ATK-21).

Each session opens a real TLS WebSocket to its allow-listed host's loopback origin, logs on with
the SI4 values, subscribes with the fixed topic list and relays what the venue pushes. The fakes
record every frame sbox sends; the property tests show the outbound grammar never admits an order
operation.
"""

import json
import ssl
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.safebox.gate.fakes import Events
from tests.safebox.gate.loopback import (
    CLOCK,
    CONN_COUNT_ERROR,
    KRAKEN_CHALLENGE,
    LOOPBACK,
    SUBSCRIBE_REFUSED,
    Certs,
    DocFakeBinance,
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
from trader_safebox.gate import websock
from trader_safebox.gate.http import Connector, rehearsal_origins
from trader_safebox.gate.listenkey import KEEPALIVE_S, ListenKeys
from trader_safebox.gate.relay import Relay, Subscription
from trader_safebox.gate.senders import read_pool
from trader_safebox.gate.websock import (
    BYBIT_TOPICS,
    HEALTHY_S,
    KRAKEN_FEEDS,
    OKX_BUSINESS,
    OKX_SWAP,
    STREAMS,
    Liveness,
    PrivateSession,
    SessionError,
    Streams,
    StreamSpec,
    business_subscribe_frames,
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
from trader_safebox.sign import wsauth
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.secret import Secret
from trader_safebox.wire import Venue

FB_UTC_NS = 1_790_000_000_000_000_000
S_NS = 1_000_000_000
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


def pause(seconds: float) -> None:
    threading.Event().wait(seconds)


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
    liveness: Liveness | None = None,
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
        liveness=liveness,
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


@pytest.mark.parametrize(
    ("venue", "frame"),
    [
        (Venue.KRAKEN, ('{"event":"subscribed","feed":"fills","api_key":"k",'
                        '"original_challenge":"c","signed_challenge":"s"}')),
        (Venue.KRAKEN, ('{"event":"unsubscribed","feed":"fills","api_key":"k",'
                        '"original_challenge":"c","signed_challenge":"s"}')),
        (Venue.KRAKEN, '{"event":"subscribed_failed","feed":"fills","api_key":"k"}'),
        (Venue.KRAKEN, '{"event":"unsubscribed_failed","feed":"fills"}'),
        (Venue.KRAKEN, '{"event":"pong"}'),
        (Venue.KRAKEN, '{"feed":"fills","api_key":"k"}'),
        (Venue.KRAKEN, '{"feed":"fills","original_challenge":"c"}'),
        (Venue.KRAKEN, '{"feed":"fills","signed_challenge":"s"}'),
        (Venue.BINANCE, '{"e":"listenKeyExpired","E":1,"listenKey":"abc"}'),
        (Venue.BINANCE, '{"e":"listenKeyExpired","E":1}'),
        (Venue.BINANCE, '{"e":"ACCOUNT_UPDATE","listenKey":"abc"}'),
    ],
)  # fmt: skip
def test_answers_that_echo_a_session_secret_are_never_relayed(venue: Venue, frame: str) -> None:
    assert not relayable(venue, frame)
    assert relayable(Venue.KRAKEN, '{"feed":"fills","fills":[]}')
    assert relayable(Venue.KRAKEN, '{"event":"info","version":1}')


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


class TlsUse:
    """Which threads are inside each client TLS connection's recv, send or sendall at a time."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._lock = threading.Lock()
        self._inside: dict[int, Counter[int]] = {}
        self.calls = 0
        self.overlaps: list[str] = []
        for name in ("recv", "send", "sendall"):
            monkeypatch.setattr(ssl.SSLSocket, name, self._watched(name))

    def _watched(self, name: str) -> Callable[..., object]:
        original = getattr(ssl.SSLSocket, name)

        def watched(sock: ssl.SSLSocket, *args: object, **kwargs: object) -> object:
            if sock.server_side:  # the fake venue's side
                return original(sock, *args, **kwargs)
            me = threading.get_ident()
            with self._lock:
                threads = self._inside.setdefault(id(sock), Counter())
                if any(count for thread, count in threads.items() if thread != me):
                    self.overlaps.append(name)
                threads[me] += 1
                self.calls += 1
            try:
                return original(sock, *args, **kwargs)
            finally:
                with self._lock:
                    threads[me] -= 1

        return watched


def test_a_session_never_uses_its_tls_connection_from_two_threads_at_once(
    certs: Certs, relay: Relay, bybit_ws: WsFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OpenSSL does not allow one SSL object to be used by two threads at once, and websockets'
    sync client reads in a thread of its own while the session writes. On a plain SSLSocket a TLS
    1.3 NewSessionTicket read during the opening request lost the request (the handshake waited
    out OPEN_TIMEOUT_S; 57 of 3,000 loopback handshakes) or crashed the process (SIGSEGV). Every
    read and write of a session's TLS connection is serialised (SerialTls): no two threads are
    ever inside it at once while the session authenticates, subscribes, pings and relays."""
    use = TlsUse(monkeypatch)
    collected = Collected(relay.attach(Venue.BYBIT))
    stop, thread = running(session(certs, SPEC[Venue.BYBIT], bybit_ws, relay, ping_s=0.05))
    events = [f'{{"topic":"order","data":[{{"orderLinkId":"{n}"}}]}}' for n in range(20)]
    try:
        assert bybit_ws.subscribed.wait(10)
        for event in events:
            bybit_ws.push(event)
        assert wait_until(lambda: all(collected.has(event) for event in events))
        assert wait_until(lambda: bybit_ws.received.count('{"op":"ping"}') >= 5)
    finally:
        stop.set()
        thread.join(10)
    assert not thread.is_alive()
    assert use.calls > len(events)
    assert use.overlaps == []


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
    """The fake answers each subscribe as Kraken does, echoing the API key, the challenge and the
    signed challenge; none of them reaches core, nor a later frame that holds one of them."""
    api_key, signed = wsauth.kraken(kraken_key(), challenge=KRAKEN_CHALLENGE)
    ws = WsFake(certs, Venue.KRAKEN)
    collected = Collected(relay.attach(Venue.KRAKEN))
    stop, thread = running(session(certs, SPEC[Venue.KRAKEN], ws, relay))
    try:
        assert ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))  # live: every feed acknowledged
        collected.items.clear()
        ws.push(json.dumps({"feed": "notifications_auth", "notifications": [{"note": signed}]}))
        event = '{"feed":"fills","fills":[]}'
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert collected.items == [None, event]  # the frame with the secret: withheld, a gap
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    sent = [json.loads(frame) for frame in ws.received]
    assert sent[0] == {"event": "challenge", "api_key": kraken_key().api_key_id}
    assert [frame["feed"] for frame in sent[1:]] == list(KRAKEN_FEEDS)
    relayed = [item for item in collected.items if item is not None]
    for secret in (api_key, KRAKEN_CHALLENGE, signed, "challenge", "api_key"):
        assert not [item for item in relayed if secret in item], secret


@dataclass
class BinanceWorld:
    clock: VenueClock
    venue: DocFakeBinance
    server: HttpsFake
    ws: WsFake
    weights: WeightBook
    listen: ListenKeys

    def methods(self) -> list[str]:
        return [row.method for row in self.server.requests()]

    def hold(self, retry_after_s: int) -> None:
        now_ms = self.clock.monotonic_ns() // 1_000_000
        headers = {"Retry-After": str(retry_after_s)}
        self.weights.note_response(Venue.BINANCE, status=429, headers=headers, now_ms=now_ms)

    def session(self, certs: Certs, relay: Relay) -> PrivateSession:
        spec = SPEC[Venue.BINANCE]
        return session(certs, spec, self.ws, relay, listen=self.listen, clock=self.clock)

    def relaying(self, collected: Collected) -> None:
        """Wait until the session relays (its keepalive clock is set from here on)."""
        assert self.ws.subscribed.wait(10)
        event = '{"e":"ORDER_TRADE_UPDATE","o":{"c":"sync"}}'
        self.ws.push(event)
        assert wait_until(lambda: collected.has(event))


@pytest.fixture
def binance(certs: Certs) -> Iterator[BinanceWorld]:
    clock = VenueClock(utc_ns=FB_UTC_NS)
    venue = fake_binance(clock)
    server = HttpsFake(certs, binance_model(venue))
    ws = WsFake(certs, Venue.BINANCE, listen_keys=lambda: set(venue.listenkeys))
    pool = read_pool()
    weights = WeightBook()
    listen = ListenKeys(
        keys=keys(),
        opener=Connector(
            context=certs.client(),
            origins=rehearsal_origins({"fapi.binance.com": (LOOPBACK, server.port)}),
            clock=clock,
        ),
        pool=pool,
        weights=weights,
        events=Events(),
        clock=clock,
    )
    yield BinanceWorld(clock, venue, server, ws, weights, listen)
    pool.stop()
    ws.stop()
    server.stop()


def test_the_binance_user_stream_uses_sbox_own_listen_key_and_sends_no_frame(
    certs: Certs, relay: Relay, binance: BinanceWorld
) -> None:
    collected = Collected(relay.attach(Venue.BINANCE))
    stop, thread = running(binance.session(certs, relay))
    try:
        assert binance.ws.subscribed.wait(10)
        (value,) = binance.venue.listenkeys
        assert binance.ws.paths == ["/private/ws/" + value]  # USD-M (p5 PLAN E9, DOC)
        event = '{"e":"ORDER_TRADE_UPDATE","o":{"c":"x"}}'
        binance.ws.push(event)
        assert wait_until(lambda: collected.has(event))
        binance.clock.advance((KEEPALIVE_S + 1) * S_NS)
        assert wait_until(lambda: binance.methods() == ["POST", "PUT"])
    finally:
        stop.set()
        thread.join(10)
    assert binance.ws.received == []
    assert not [item for item in collected.items if item is not None and value in item]


def test_listen_key_expired_is_never_relayed_and_ends_the_session(
    certs: Certs, relay: Relay, binance: BinanceWorld
) -> None:
    collected = Collected(relay.attach(Venue.BINANCE))
    stop, thread = running(binance.session(certs, relay))
    try:
        assert binance.ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))  # live: the stream is open
        collected.items.clear()
        (value,) = binance.venue.listenkeys
        binance.ws.push(json.dumps({"e": "ACCOUNT_UPDATE", "note": value}))
        event = '{"e":"ORDER_TRADE_UPDATE","o":{"c":"x"}}'
        binance.ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert collected.items == [None, event]  # the frame with the key: withheld, a gap
        binance.ws.push(json.dumps({"e": "listenKeyExpired", "E": 1, "listenKey": value}))
        thread.join(10)
        assert not thread.is_alive()  # ended by itself: the next session creates a new key
    finally:
        stop.set()
        thread.join(10)
    assert collected.has(None)
    assert collected.items == [None, event, None]
    assert binance.ws.received == []


def test_a_keepalive_the_venue_refuses_ends_the_session(
    certs: Certs, relay: Relay, binance: BinanceWorld
) -> None:
    collected = Collected(relay.attach(Venue.BINANCE))
    stop, thread = running(binance.session(certs, relay))
    try:
        binance.relaying(collected)
        binance.clock.advance(61 * 60 * S_NS)  # the key lapsed (60 min) before its keepalive
        thread.join(10)
        assert not thread.is_alive()
    finally:
        stop.set()
        thread.join(10)
    assert binance.methods() == ["POST", "PUT"]
    assert collected.has(None)


def test_a_keepalive_due_during_a_g18_hold_waits_for_its_end(
    certs: Certs, relay: Relay, binance: BinanceWorld
) -> None:
    collected = Collected(relay.attach(Venue.BINANCE))
    stop, thread = running(binance.session(certs, relay))
    try:
        binance.relaying(collected)
        binance.hold(retry_after_s=2_000)  # held until 2,010 s from now
        binance.clock.advance((KEEPALIVE_S + 1) * S_NS)  # the keepalive is due, but held
        pause(1.5)
        assert binance.methods() == ["POST"]
        assert thread.is_alive()  # a hold is not a lapsed key: the session goes on
        binance.clock.advance(300 * S_NS)  # the hold ended; the key (60 min) still lives
        assert wait_until(lambda: binance.methods() == ["POST", "PUT"])
        pause(0.6)
        assert thread.is_alive()
    finally:
        stop.set()
        thread.join(10)


def test_streams_wait_out_a_g18_hold_before_the_next_binance_session(
    certs: Certs, relay: Relay, binance: BinanceWorld
) -> None:
    collected = Collected(relay.attach(Venue.BINANCE))
    binance.hold(retry_after_s=2_000)
    streams = Streams([binance.session(certs, relay)], pauses_s=(0.01,))
    streams.start()
    try:
        assert wait_until(lambda: collected.has(None))
        pause(0.5)
    finally:
        streams.stop()
    collected.has(None)
    assert collected.items == [None]  # one session, refused with zero bytes; then the hold
    assert binance.server.requests() == []
    assert binance.server.connections == 0
    assert binance.ws.paths == []


def test_a_frame_outside_the_grammar_is_refused_before_it_is_sent(
    certs: Certs, relay: Relay, bybit_ws: WsFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = '{"op":"order.create","args":[{"symbol":"BTCUSDT"}]}'
    monkeypatch.setattr(websock, "subscribe_frames", lambda _venue: (order,))
    collected = Collected(relay.attach(Venue.BYBIT))
    stop, thread = running(session(certs, SPEC[Venue.BYBIT], bybit_ws, relay))
    thread.join(5)
    stop.set()
    thread.join(10)
    assert collected.has(None)
    assert [json.loads(frame)["op"] for frame in bybit_ws.received] == ["auth"]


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


# --- MV19: the OKX business session (orders-algo) ------------------------------------------------


def test_each_okx_session_may_send_only_its_own_fixed_channel_list() -> None:
    (business,) = business_subscribe_frames()
    (private,) = subscribe_frames(Venue.OKX)
    assert json.loads(business)["args"] == [{"channel": "orders-algo", "instType": "SWAP"}]
    assert [arg["channel"] for arg in json.loads(private)["args"]] == [
        "orders", "positions", "balance_and_position", "account",
    ]  # fmt: skip
    assert outbound_allowed(Venue.OKX, business, segment=OKX_BUSINESS)
    assert not outbound_allowed(Venue.OKX, business)
    assert not outbound_allowed(Venue.OKX, private, segment=OKX_BUSINESS)
    assert outbound_allowed(Venue.OKX, okx_login(okx_key(), timestamp_s=1), segment=OKX_BUSINESS)
    assert outbound_allowed(Venue.OKX, "ping", segment=OKX_BUSINESS)
    for operation in ORDER_OPS:
        refused = json.dumps({"op": operation, "args": []})
        assert not outbound_allowed(Venue.OKX, refused, segment=OKX_BUSINESS)
    okx = [(spec.segment, spec.host, spec.path) for spec in STREAMS if spec.venue is Venue.OKX]
    assert okx == [
        ("OKX_SWAP", "ws.okx.com", "/ws/v5/private"),
        (OKX_BUSINESS, "ws.okx.com", "/ws/v5/business"),
    ]


def test_m19_3_the_okx_business_session_logs_in_then_subscribes_orders_algo(
    certs: Certs, relay: Relay
) -> None:
    """M19-3: without the business login no algo update arrives; sbox logs in on the business
    session as on the private one, subscribes orders-algo and relays it on the OKX subscription."""
    spec = next(spec for spec in STREAMS if spec.segment == OKX_BUSINESS)
    ws = WsFake(certs, Venue.OKX)
    collected = Collected(relay.attach(Venue.OKX))
    stop, thread = running(session(certs, spec, ws, relay, ping_s=0.2))
    try:
        assert ws.subscribed.wait(10)
        event = '{"arg":{"channel":"orders-algo","instType":"SWAP"},"data":[]}'
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert wait_until(lambda: "ping" in ws.received)
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert ws.paths == ["/ws/v5/business"]
    assert [json.loads(frame)["op"] for frame in ws.received[:2]] == ["login", "subscribe"]
    assert json.loads(ws.received[1])["args"] == [{"channel": "orders-algo", "instType": "SWAP"}]
    assert all(outbound_allowed(Venue.OKX, frame, segment=OKX_BUSINESS) for frame in ws.received)
    assert collected.has(None)  # its end is a gap of the venue (core runs FULL again)


# --- MV19 review: subscribe answers, refusals, and the gap when the stream is live again ---------


def spec_of(segment: str) -> StreamSpec:
    return next(spec for spec in STREAMS if spec.segment == segment)


def ends_by_itself(target: PrivateSession) -> bool:
    """Runs ``target`` with no stop; True when it returned on its own within 10 s."""
    stop, thread = running(target)
    thread.join(10)
    ended = not thread.is_alive()
    stop.set()
    thread.join(10)
    return ended


def test_the_stream_is_live_again_after_the_subscribe_answer_and_says_so_with_a_gap(
    certs: Certs, relay: Relay, bybit_ws: WsFake
) -> None:
    """L-F: core's FULL run must start with the stream buffering, so the relay gets a gap once
    the venue acknowledged the subscribe (and before any frame of the session); the answer itself
    is sbox's and never relayed."""
    collected = Collected(relay.attach(Venue.BYBIT))
    stop, thread = running(session(certs, SPEC[Venue.BYBIT], bybit_ws, relay))
    try:
        assert bybit_ws.subscribed.wait(10)
        event = '{"topic":"order","data":[]}'
        bybit_ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert collected.items == [None, event]
    finally:
        stop.set()
        thread.join(10)
    assert collected.has(None)
    assert collected.items == [None, event, None]


@pytest.mark.parametrize(
    ("segment", "logon"),
    [("BYBIT_LINEAR", "auth"), (OKX_SWAP, "login"), (OKX_BUSINESS, "login")],
)
def test_a_refused_subscribe_ends_the_session_and_it_is_never_live(
    certs: Certs, relay: Relay, segment: str, logon: str
) -> None:
    """A refused subscribe (Bybit success false, OKX error event; the business session too) ends
    the session: one gap, nothing relayed, and the next session subscribes again; never a
    session that runs on with no subscription while the venue looks live."""
    spec = spec_of(segment)
    ws = WsFake(certs, spec.venue, refuse=SUBSCRIBE_REFUSED)
    collected = Collected(relay.attach(spec.venue))
    try:
        assert ends_by_itself(session(certs, spec, ws, relay))
        assert wait_until(ws.closed.is_set)
    finally:
        ws.stop()
    assert collected.has(None)
    assert collected.items == [None]
    assert [json.loads(frame)["op"] for frame in ws.received] == [logon, "subscribe"]


@pytest.mark.parametrize("segment", [OKX_SWAP, OKX_BUSINESS])
def test_an_okx_connection_count_error_after_the_acknowledgement_ends_the_session(
    certs: Certs, relay: Relay, segment: str
) -> None:
    """OKX's 30-connections-per-channel limit: the usual acknowledgement, then
    channel-conn-count-error (the subscription is terminated). sbox ends the session; the error
    is not relayed, the venue gets its gap."""
    ws = WsFake(certs, Venue.OKX, refuse=CONN_COUNT_ERROR)
    collected = Collected(relay.attach(Venue.OKX))
    try:
        assert ends_by_itself(session(certs, spec_of(segment), ws, relay))
    finally:
        ws.stop()
    assert collected.has(None)
    assert collected.items
    assert all(item is None for item in collected.items)


@pytest.mark.parametrize(
    ("segment", "refusal"),
    [
        ("BYBIT_LINEAR", '{"success":false,"ret_msg":"x","op":"subscribe","conn_id":"c1"}'),
        (OKX_SWAP, '{"event":"error","code":"60018","msg":"x","connId":"c1"}'),
        (OKX_BUSINESS, '{"event":"channel-conn-count-error","channel":"orders-algo"}'),
    ],
)
def test_a_refusal_after_the_session_is_live_ends_it(
    certs: Certs, relay: Relay, segment: str, refusal: str
) -> None:
    spec = spec_of(segment)
    ws = WsFake(certs, spec.venue)
    collected = Collected(relay.attach(spec.venue))
    stop, thread = running(session(certs, spec, ws, relay))
    try:
        assert ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))  # live
        ws.push(refusal)
        thread.join(10)
        assert not thread.is_alive()
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert collected.has(None)
    assert refusal not in collected.items


def test_the_okx_stream_is_live_again_only_when_both_of_its_sessions_are(
    certs: Certs, relay: Relay
) -> None:
    """The private and the business session feed one core stream: its gap (core's FULL run)
    follows only when both are subscribed, so algo updates are buffered before the REST reads."""
    private, business = spec_of(OKX_SWAP), spec_of(OKX_BUSINESS)
    liveness = Liveness((private, business))
    private_ws, business_ws = WsFake(certs, Venue.OKX), WsFake(certs, Venue.OKX)
    collected = Collected(relay.attach(Venue.OKX))
    first = session(certs, private, private_ws, relay, liveness=liveness)
    second = session(certs, business, business_ws, relay, liveness=liveness)
    stop_first, thread_first = running(first)
    stop_second: threading.Event | None = None
    thread_second: threading.Thread | None = None
    try:
        assert private_ws.subscribed.wait(10)
        event = '{"arg":{"channel":"orders","instType":"SWAP"},"data":[]}'
        private_ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert collected.items == [event]  # the private half alone: not live yet, no gap
        stop_second, thread_second = running(second)
        assert business_ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))
        assert collected.items == [event, None]  # both subscribed: the stream is live again
    finally:
        for stop, thread in ((stop_first, thread_first), (stop_second, thread_second)):
            if stop is not None and thread is not None:
                stop.set()
                thread.join(10)
        private_ws.stop()
        business_ws.stop()


def test_liveness_waits_for_every_session_of_one_core_stream() -> None:
    specs = {spec.segment: spec for spec in STREAMS}
    live = Liveness(STREAMS)
    assert not live.up(specs[OKX_BUSINESS])
    assert live.up(specs[OKX_SWAP])
    live.down(specs[OKX_BUSINESS])
    assert not live.up(specs[OKX_SWAP])
    assert live.up(specs[OKX_BUSINESS])
    assert live.up(specs["USD_M"])  # each Binance segment is its own core stream
    assert live.up(specs["BYBIT_LINEAR"])


class ScriptedSession:
    """A session whose runs end at once, healthy or not as scripted (then never healthy)."""

    def __init__(self, healthy: list[bool]) -> None:
        self.healthy = healthy
        self.runs = 0

    def run(self, _stop: threading.Event) -> bool:
        self.runs += 1
        return self.runs <= len(self.healthy) and self.healthy[self.runs - 1]

    def hold_s(self) -> float:
        return 0.0


def test_a_healthy_session_starts_the_reconnect_pauses_over() -> None:
    """Five ends used to leave every later reconnect at 30 s; a session that ran healthily makes
    the next pause the first again."""
    scripted = ScriptedSession([False, True, False])
    streams = Streams([cast("PrivateSession", scripted)], pauses_s=(0.0, 30.0))
    streams.start()
    try:
        assert wait_until(lambda: scripted.runs >= 3, timeout_s=5)
        pause(0.3)
        assert scripted.runs == 3  # the third run was not healthy: the second pause (30 s)
    finally:
        streams.stop(join_s=1)


@pytest.mark.parametrize(("lived_s", "healthy"), [(HEALTHY_S, True), (HEALTHY_S - 1, False)])
def test_a_session_ran_healthily_only_when_live_for_healthy_s(
    certs: Certs, relay: Relay, bybit_ws: WsFake, lived_s: float, healthy: bool
) -> None:
    clock = VenueClock(utc_ns=FB_UTC_NS)
    collected = Collected(relay.attach(Venue.BYBIT))
    target = session(certs, SPEC[Venue.BYBIT], bybit_ws, relay, clock=clock)
    results: list[bool] = []
    stop = threading.Event()
    thread = threading.Thread(target=lambda: results.append(target.run(stop)), daemon=True)
    thread.start()
    try:
        assert wait_until(lambda: collected.has(None))  # live
        clock.advance(int(lived_s * S_NS))
    finally:
        stop.set()
        thread.join(10)
    assert results == [healthy]


@pytest.mark.parametrize(
    ("segment", "field"),
    [
        ("BYBIT_LINEAR", "apiKey"),
        ("BYBIT_LINEAR", "sign"),
        (OKX_SWAP, "apiKey"),
        (OKX_SWAP, "passphrase"),
        (OKX_SWAP, "sign"),
        (OKX_BUSINESS, "apiKey"),
        (OKX_BUSINESS, "passphrase"),
        (OKX_BUSINESS, "sign"),
    ],
)
@pytest.mark.parametrize("encoded", [False, True])
def test_actual_sent_authentication_echo_is_withheld_with_gap_before_next_event(
    certs: Certs, relay: Relay, segment: str, field: str, encoded: bool
) -> None:
    """Synthetic TLS venue echoes the actual captured auth, not a regenerated signature."""
    spec = spec_of(segment)
    ws = WsFake(certs, spec.venue)
    collected = Collected(relay.attach(spec.venue))
    stop, thread = running(session(certs, spec, ws, relay))
    try:
        assert ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))
        collected.items.clear()
        auth = json.loads(ws.received[0])
        value = (
            auth["args"][0 if field == "apiKey" else 2]
            if spec.venue is Venue.BYBIT
            else auth["args"][0][field]
        )
        assert type(value) is str
        assert value
        base = {"topic": "order"} if spec.venue is Venue.BYBIT else {"arg": {"channel": "orders"}}
        echo = json.dumps({**base, "data": [{"note": value}]})
        if encoded:
            escaped = "".join("\\u" + format(ord(char), "04x") for char in value)
            echo = echo.replace(json.dumps(value), '"' + escaped + '"')
            assert value not in echo
            assert json.loads(echo)["data"][0]["note"] == value
        ws.push(echo)
        event = json.dumps({**base, "data": []})
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert collected.items == [None, event]
        assert echo not in collected.items
        assert thread.is_alive()
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert not thread.is_alive()


@pytest.mark.parametrize(
    ("segment", "field"),
    [
        ("BYBIT_LINEAR", "apiKey"),
        ("BYBIT_LINEAR", "sign"),
        (OKX_SWAP, "apiKey"),
        (OKX_SWAP, "passphrase"),
        (OKX_SWAP, "sign"),
        (OKX_BUSINESS, "apiKey"),
        (OKX_BUSINESS, "passphrase"),
        (OKX_BUSINESS, "sign"),
    ],
)
@pytest.mark.parametrize("echo_mode", ["duplicate-value", "duplicate-key", "malformed"])
def test_duplicate_or_malformed_encoded_sent_auth_is_withheld_before_normal_event(
    certs: Certs,
    relay: Relay,
    segment: str,
    field: str,
    echo_mode: str,
) -> None:
    """Real synthetic TLS session: every echoed byte comes from its captured sent login."""
    spec = spec_of(segment)
    ws = WsFake(certs, spec.venue)
    collected = Collected(relay.attach(spec.venue))
    stop, thread = running(session(certs, spec, ws, relay))
    try:
        assert ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))
        collected.items.clear()
        auth = json.loads(ws.received[0])
        value = (
            auth["args"][0 if field == "apiKey" else 2]
            if spec.venue is Venue.BYBIT
            else auth["args"][0][field]
        )
        assert type(value) is str
        assert value
        escaped = "".join("\\u" + format(ord(char), "04x") for char in value)
        quoted = '"' + escaped + '"'
        base = {"topic": "order"} if spec.venue is Venue.BYBIT else {"arg": {"channel": "orders"}}
        prefix = json.dumps(base)[:-1] + ',"data":['
        if echo_mode == "duplicate-value":
            echo = prefix + '{"note":' + quoted + ',"note":"public-data"}]}'
            assert json.loads(echo)["data"][0]["note"] == "public-data"
        elif echo_mode == "duplicate-key":
            echo = prefix + "{" + quoted + ':"first",' + quoted + ':"public-data"}]}'
            assert json.loads(echo)["data"][0][value] == "public-data"
        else:
            echo = prefix + '{"note":' + quoted + "}"
            with pytest.raises(ValueError, match="delimiter"):
                json.loads(echo)
        assert value not in echo
        ws.push(echo)
        event = json.dumps({**base, "data": []})
        ws.push(event)
        assert wait_until(lambda: collected.has(event))
        assert collected.items == [None, event]
        assert echo not in collected.items
        assert thread.is_alive()
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert not thread.is_alive()


@pytest.mark.parametrize("segment", ["BYBIT_LINEAR", OKX_SWAP, OKX_BUSINESS])
def test_actual_logon_signs_once_with_same_key_and_retains_exact_sent_values(
    certs: Certs,
    relay: Relay,
    segment: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = spec_of(segment)
    key = bybit_key() if spec.venue is Venue.BYBIT else okx_key()
    calls: list[tuple[bytes, bool]] = []
    original = HmacSigningKey.sign

    def sign(owner: HmacSigningKey, message: bytes, *, sha512: bool = False) -> bytes:
        assert owner is key
        calls.append((message, sha512))
        return original(owner, message, sha512=sha512)

    monkeypatch.setattr(HmacSigningKey, "sign", sign)
    ws = WsFake(certs, spec.venue)
    collected = Collected(relay.attach(spec.venue))
    target = session(certs, spec, ws, relay, source=StaticKeys({spec.venue: key}))
    stop, thread = running(target)
    try:
        assert ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))
        assert len(calls) == 1
        assert calls[0][1] is False
        auth = json.loads(ws.received[0])
        secrets: tuple[str, ...]
        if spec.venue is Venue.BYBIT:
            api_key, expires, signature = auth["args"]
            assert calls[0][0] == ("GET/realtime" + str(expires)).encode("ascii")
            secrets = (api_key, signature)
        else:
            fields = auth["args"][0]
            assert calls[0][0] == (fields["timestamp"] + "GET/users/self/verify").encode("ascii")
            secrets = (fields["apiKey"], fields["passphrase"], fields["sign"])
        assert all(type(value) is str and value for value in secrets)
        assert all(
            PrivateSession._has_secret(json.dumps({"note": value}), None, secrets)
            for value in secrets
        )
        assert [json.loads(frame)["op"] for frame in ws.received[:2]] == [
            "auth" if spec.venue is Venue.BYBIT else "login",
            "subscribe",
        ]
        assert all(outbound_allowed(spec.venue, frame, segment=segment) for frame in ws.received)
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert not thread.is_alive()


@pytest.mark.parametrize("venue", [Venue.BYBIT, Venue.OKX])
def test_public_auth_builder_bytes_match_single_signed_internal_frame(
    venue: Venue,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = bybit_key() if venue is Venue.BYBIT else okx_key()
    calls: list[bytes] = []
    original = HmacSigningKey.sign

    def sign(owner: HmacSigningKey, message: bytes, *, sha512: bool = False) -> bytes:
        assert owner is key
        calls.append(message)
        return original(owner, message, sha512=sha512)

    monkeypatch.setattr(HmacSigningKey, "sign", sign)
    if venue is Venue.BYBIT:
        frame, retained = websock._bybit_auth(key, expires_ms=123)
        assert len(calls) == 1
        api_key, expires, signature = json.loads(frame)["args"]
        assert retained == (api_key, signature)
        assert type(expires) is int
        assert bybit_auth(key, expires_ms=123) == frame
    else:
        frame, retained = websock._okx_login(key, timestamp_s=123)
        assert len(calls) == 1
        fields = json.loads(frame)["args"][0]
        assert retained == (fields["apiKey"], fields["passphrase"], fields["sign"])
        assert type(fields["timestamp"]) is str
        assert okx_login(key, timestamp_s=123) == frame
    assert len(calls) == 2
    assert calls[0] == calls[1]
