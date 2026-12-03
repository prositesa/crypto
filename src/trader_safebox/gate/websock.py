"""The private WebSocket sessions sbox owns on all four venues, relayed to core (SI5, ATK-21).

Owner document: .cache/si-design/PLAN.md 4.4 (stream.attach), "User streams" (the private
    streams of all four venues are opened, authenticated and subscribed by sbox, which sends no
    frame other than its own login, subscribe, ping and listenKey keepalive), "Why sessions stay
    in sbox" (a logged-on session is a bearer trading capability), 6.D (Kraken: the challenge,
    the feeds; a feed is dropped by closing the session, never by unsubscribe) and task SI5
    (outbound frames limited to login, subscribe with a fixed topic list and ping; inbound frames
    relayed to stream.attach; property: no outbound order-operation frame is ever sent).

``outbound_allowed`` is the closed grammar of every frame a session may send, checked before each
send; ``bybit_auth``, ``okx_login``, ``kraken_challenge``, ``kraken_subscribe``,
``subscribe_frames`` and ``ping_frame`` are its only builders. Binance sends no data frame at all:
its user stream is authenticated by sbox's own listenKey in the URL path (listenkey.py), which is
renewed by its keepalive and never leaves sbox; the WebSocket layer answers the venue's pings.
Inbound text frames go to ``Relay.publish`` (relay.py), except the venues' own control answers
(pongs, the auth answers, Kraken's challenge and its subscribe answers, which echo the API key,
the challenge and the signed challenge) and Binance's listenKeyExpired, which carries the key and
ends the session. No frame that holds one of the session's secrets (the listenKey, the Kraken API
key, challenge or signed challenge) is ever relayed: such a frame is withheld and the relay gets a
gap instead (PLAN.md SG1, law 4, ATK-21). When a session ends the relay gets a gap; while the
Binance pool is in its after-429 hold the user stream waits for its end (no listenKey request
leaves during a hold, listenkey.py).

Subscribing (MV19 review): every subscribe answer is awaited as the logon answer is (Bybit one
``success`` answer per subscribe frame, OKX one ``subscribe`` event per channel, Kraken one
``subscribed`` event per feed). A refusal (OKX ``error`` or ``channel-conn-count-error``, which OKX
sends after the acknowledgement when its 30-connections-per-channel limit is reached, Bybit
``success`` false, Kraken ``subscribed_failed``), during the subscribe or at any later time, ends
the session: the relay gets its gap and the next session subscribes again, never a session that
runs on with a channel the venue refused. Frames that arrive while the answers are awaited are
relayed as usual.

Live again (p5 PLAN 7.2 L-F, the stream is BUFFERING before the REST reads): the gap at a
session's end makes core start a FULL run while the next session may still be in its reconnect
pause, so sbox publishes a second gap once the stream is live again, after the venue acknowledged
every subscribe (Binance: once the stream is open; its path is its subscription). A stream that
core consumes as one (the OKX swap account: the private AND the business session) is live only
when every one of its sessions is (``Liveness``), so the last FULL run always starts after the
whole stream is buffering again. A session that stayed live for ``HEALTHY_S`` starts the
reconnect pauses over.

Connections go to the allow-listed stream host on port 443 (or its loopback rehearsal origin,
http.py ``Origins``), with the system trust store, hostname checks and no proxy. A session's TLS
connection is used by one thread at a time (``SerialTls``): websockets' sync client reads it in a
thread of its own while the session writes, and OpenSSL does not allow one SSL object to be used
by two threads at once.
"""

import contextlib
import json
import logging
import select
import socket
import ssl
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final, cast

from websockets.exceptions import WebSocketException
from websockets.sync.client import ClientConnection, connect

from trader_safebox.gate.http import EgressError, Origins, egress
from trader_safebox.gate.listenkey import KEEPALIVE_S, ListenKey, ListenKeys
from trader_safebox.gate.relay import Relay, SessionStatus, Subscription
from trader_safebox.gate.senders import KeySource, Opener, PoolStoppedError, SenderPool, VenueKey
from trader_safebox.gate.server import Events
from trader_safebox.gate.weight import WeightBook
from trader_safebox.sign import SigningRefusedError, wsauth
from trader_safebox.vault.clock import Clock
from trader_safebox.vault.errors import VaultError
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.wire import Venue

FRAME_CAP_BYTES: Final = 1_048_576
"""The largest inbound message a session accepts (the WebSocket layer refuses a larger one)."""
OPEN_TIMEOUT_S: Final = 10.0
LOGON_TIMEOUT_S: Final = 10.0
PING_S: Final = 20
"""The venue keepalive: a protocol ping every 20 s, and Bybit's and OKX's own ping frames."""
RECV_POLL_S: Final = 0.5
TLS_RETRY_S: Final = 0.05
"""How long a write the TLS layer told to read waits before it tries again (the reading thread
may have taken what it waited for)."""
AUTH_EXPIRY_MS: Final = 10_000
"""Bybit's auth expires 10 s after it is made."""
RECONNECT_S: Final = (1.0, 2.0, 5.0, 10.0, 30.0)
HEALTHY_S: Final = 60.0
"""A session live (subscribed) for this long ran healthily: the next pause is the first again."""
_NS_PER_S: Final = 1_000_000_000
_NS_PER_MS: Final = 1_000_000
_MS_PER_S: Final = 1_000

BYBIT_TOPICS: Final = ("order", "execution", "position", "wallet")
OKX_CHANNELS: Final = (
    (("channel", "orders"), ("instType", "SWAP")),
    (("channel", "positions"), ("instType", "SWAP")),
    (("channel", "balance_and_position"),),
    (("channel", "account"),),
)
"""The OKX private session's channels (mv-design MV19: orders, positions, balance_and_position,
account; core's trader.adapters.okx.user_stream.PRIVATE_CHANNELS names the same, a test pins it)."""
OKX_BUSINESS_CHANNELS: Final = ((("channel", "orders-algo"), ("instType", "SWAP")),)
"""The OKX business session's channel (MV19 "orders-algo on business"; it needs its own login,
M19-3: without it no algo update arrives)."""
OKX_BUSINESS: Final = "OKX_BUSINESS"
OKX_SWAP: Final = "OKX_SWAP"
"""The OKX swap account's private session; the business session feeds the same core stream."""
KRAKEN_FEEDS: Final = (
    "open_orders",
    "open_orders_verbose",
    "fills",
    "open_positions",
    "balances",
    "account_log",
    "notifications_auth",
)
_OKX_LOGIN_FIELDS: Final = frozenset({"apiKey", "passphrase", "timestamp", "sign"})
_KRAKEN_SUBSCRIBE_FIELDS: Final = frozenset(
    {"event", "feed", "api_key", "original_challenge", "signed_challenge"}
)
_CONTROL_OPS: Final = frozenset({"auth", "ping", "pong"})
_REFUSAL_EVENTS: Final = frozenset({"error", "channel-conn-count-error", "subscribed_failed"})
"""Events that refuse a logon or a subscription (OKX, Kraken); Bybit says ``success`` false."""
_KRAKEN_CONTROL_EVENTS: Final = frozenset(
    {"challenge", "pong", "subscribed", "unsubscribed", "subscribed_failed", "unsubscribed_failed"}
)
_KRAKEN_SECRET_FIELDS: Final = _KRAKEN_SUBSCRIBE_FIELDS - {"event", "feed"}
"""The API key, the challenge and the signed challenge: never relayed in any frame."""
_BINANCE_KEY_EXPIRED: Final = "listenKeyExpired"
_BINANCE_KEY_FIELD: Final = "listenKey"

_SILENT: Final = logging.getLogger("trader_safebox.gate.websock.silent")
_SILENT.disabled = True
_SILENT.propagate = False


class SessionError(RuntimeError):
    """A session could not be opened, logged on or kept (a fixed text)."""


@dataclass(frozen=True, slots=True)
class StreamSpec:
    """One private stream: its venue, segment, allow-listed host and path."""

    venue: Venue
    segment: str
    host: str
    path: str


STREAMS: Final = (
    StreamSpec(Venue.BINANCE, "USD_M", "fstream.binance.com", "/private/ws/"),
    StreamSpec(Venue.BINANCE, "COIN_M", "dstream.binance.com", "/ws/"),
    StreamSpec(Venue.BYBIT, "BYBIT_LINEAR", "stream.bybit.com", "/v5/private"),
    StreamSpec(Venue.OKX, OKX_SWAP, "ws.okx.com", "/ws/v5/private"),
    StreamSpec(Venue.OKX, OKX_BUSINESS, "ws.okx.com", "/ws/v5/business"),
    StreamSpec(Venue.KRAKEN, "KRAKEN_PF", "futures.kraken.com", "/ws/v1"),
)
"""The private streams of 4.4 (Binance's path is completed by its listenKey). Binance USD-M is
/private/ws/<listenKey> and COIN-M /ws/<listenKey> (p5 PLAN E9, DOC: the USD-M /ws path stopped
after 2026-04-23; no COIN-M /private route is documented). OKX has two sessions, each with its own
login: /ws/v5/private and /ws/v5/business (the algo orders; si 4.4 "WebSockets private and
business: relay only", egress.toml); both relay on the one OKX subscription."""


# ---------------------------------------------------------------------------------------------
# The outbound grammar and its builders
# ---------------------------------------------------------------------------------------------


def _dump(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _okx_args(segment: str | None = None) -> list[dict[str, str]]:
    channels = OKX_BUSINESS_CHANNELS if segment == OKX_BUSINESS else OKX_CHANNELS
    return [dict(channel) for channel in channels]


def _bybit_auth(key: VenueKey, *, expires_ms: int) -> tuple[str, tuple[str, ...]]:
    api_key, expires, signature = wsauth.bybit(key, expires_ms=expires_ms)
    frame = _dump({"op": "auth", "args": [api_key, int(expires), signature]})
    return frame, tuple(value for value in (api_key, signature) if value)


def bybit_auth(key: VenueKey, *, expires_ms: int) -> str:
    return _bybit_auth(key, expires_ms=expires_ms)[0]


def _okx_login(key: HmacSigningKey, *, timestamp_s: int) -> tuple[str, tuple[str, ...]]:
    api_key, passphrase, stamp, signature = wsauth.okx(key, timestamp_s=timestamp_s)
    fields = {"apiKey": api_key, "passphrase": passphrase, "timestamp": stamp, "sign": signature}
    return _dump({"op": "login", "args": [fields]}), tuple(
        value for value in (api_key, passphrase, signature) if value
    )


def okx_login(key: HmacSigningKey, *, timestamp_s: int) -> str:
    return _okx_login(key, timestamp_s=timestamp_s)[0]


def kraken_challenge(key: HmacSigningKey) -> str:
    return _dump({"event": "challenge", "api_key": key.api_key_id})


def kraken_subscribe(key: HmacSigningKey, *, challenge: str) -> tuple[str, ...]:
    api_key, signed = wsauth.kraken(key, challenge=challenge)
    return _kraken_frames(api_key, challenge, signed)


def _kraken_frames(api_key: str, challenge: str, signed: str) -> tuple[str, ...]:
    return tuple(
        _dump(
            {
                "event": "subscribe",
                "feed": feed,
                "api_key": api_key,
                "original_challenge": challenge,
                "signed_challenge": signed,
            }
        )
        for feed in KRAKEN_FEEDS
    )


def subscribe_frames(venue: Venue) -> tuple[str, ...]:
    """The fixed topic list of a venue (Kraken's need its challenge: ``kraken_subscribe``; the
    OKX business session's: ``business_subscribe_frames``)."""
    if venue is Venue.BYBIT:
        return (_dump({"op": "subscribe", "args": list(BYBIT_TOPICS)}),)
    if venue is Venue.OKX:
        return (_dump({"op": "subscribe", "args": _okx_args()}),)
    return ()


def business_subscribe_frames() -> tuple[str, ...]:
    """The fixed channel list of the OKX business session (orders-algo)."""
    return (_dump({"op": "subscribe", "args": _okx_args(OKX_BUSINESS)}),)


def _session_subscribe_frames(spec: StreamSpec) -> tuple[str, ...]:
    if spec.venue is Venue.OKX and spec.segment == OKX_BUSINESS:
        return business_subscribe_frames()
    return subscribe_frames(spec.venue)


def ping_frame(venue: Venue) -> str | None:
    """A venue's own ping frame; None where the protocol ping is the keepalive."""
    if venue is Venue.BYBIT:
        return _dump({"op": "ping"})
    if venue is Venue.OKX:
        return "ping"
    return None


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def _refuse(_text: str) -> object:
    raise ValueError("number refused")


def _texts(values: Iterable[object]) -> bool:
    return all(type(value) is str for value in values)


def _bybit_allowed(value: dict[str, object]) -> bool:
    if value == {"op": "ping"}:
        return True
    if set(value) != {"op", "args"}:
        return False
    args = value["args"]
    if value["op"] == "subscribe":
        return args == list(BYBIT_TOPICS)
    if value["op"] == "auth" and isinstance(args, list) and len(args) == len(("k", "e", "s")):
        api_key, expires, signature = cast("list[object]", args)
        return type(api_key) is str and type(expires) is int and type(signature) is str
    return False


def _okx_allowed(value: dict[str, object], segment: str | None) -> bool:
    if set(value) != {"op", "args"}:
        return False
    args = value["args"]
    if value["op"] == "subscribe":
        return args == _okx_args(segment)
    if value["op"] == "login" and isinstance(args, list) and len(args) == 1:
        (fields,) = cast("list[object]", args)
        return (
            isinstance(fields, dict)
            and set(fields) == _OKX_LOGIN_FIELDS
            and _texts(cast("dict[str, object]", fields).values())
        )
    return False


def _kraken_allowed(value: dict[str, object]) -> bool:
    if set(value) == {"event", "api_key"}:
        return value["event"] == "challenge" and type(value["api_key"]) is str
    return (
        set(value) == _KRAKEN_SUBSCRIBE_FIELDS
        and value["event"] == "subscribe"
        and value["feed"] in KRAKEN_FEEDS
        and _texts(value.values())
    )


def outbound_allowed(venue: Venue, frame: object, *, segment: str | None = None) -> bool:
    """True only for a login, a subscribe with the fixed topic list, or a ping of ``venue``.

    Never an order operation, an unsubscribe or any other frame; never any frame on Binance.
    ``segment`` names the session (``OKX_BUSINESS``: its own fixed list, and only that one).
    """
    if type(frame) is not str or venue is Venue.BINANCE:
        return False
    if venue is Venue.OKX and frame == "ping":
        return True
    try:
        value: object = json.loads(frame, object_pairs_hook=_unique, parse_constant=_refuse)
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict):
        return False
    document = cast("dict[str, object]", value)
    if venue is Venue.OKX:
        return _okx_allowed(document, segment)
    check = {Venue.BYBIT: _bybit_allowed, Venue.KRAKEN: _kraken_allowed}
    return check[venue](document)


def _document(text: str) -> dict[str, object] | None:
    try:
        value: object = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def relayable(venue: Venue, text: str) -> bool:
    """Every inbound text frame is relayed except the venue's own control answers.

    Kraken's subscribe answers echo the API key, the challenge and the signed challenge, and
    Binance's listenKeyExpired carries the listenKey: none of them is ever relayed.
    """
    if venue is Venue.OKX:
        return text != "pong"
    document = _document(text)
    if document is None:
        return True
    if venue is Venue.BYBIT:
        return document.get("op") not in _CONTROL_OPS
    if venue is Venue.KRAKEN:
        return document.get("event") not in _KRAKEN_CONTROL_EVENTS and not (
            _KRAKEN_SECRET_FIELDS & document.keys()
        )
    return document.get("e") != _BINANCE_KEY_EXPIRED and _BINANCE_KEY_FIELD not in document


def _key_expired(text: str) -> bool:
    document = _document(text)
    return document is not None and document.get("e") == _BINANCE_KEY_EXPIRED


def _refused(document: dict[str, object]) -> bool:
    """A venue's refusal of a logon or a subscription (never on Binance, which sends no frame)."""
    return document.get("event") in _REFUSAL_EVENTS or document.get("success") is False


def _subset(wanted: dict[str, str], answered: object) -> bool:
    if not isinstance(answered, dict):
        return False
    fields = cast("dict[str, object]", answered)
    return all(fields.get(name) == value for name, value in wanted.items())


class _Acks:
    """The subscribe answers a session still waits for (one per frame, channel or feed)."""

    def __init__(self, spec: StreamSpec, frames: tuple[str, ...]) -> None:
        self._venue = spec.venue
        self._bybit = len(frames) if spec.venue is Venue.BYBIT else 0
        self._okx = list(_okx_args(spec.segment)) if spec.venue is Venue.OKX else []
        self._kraken = set(KRAKEN_FEEDS) if spec.venue is Venue.KRAKEN else set()

    @property
    def done(self) -> bool:
        return not (self._bybit or self._okx or self._kraken)

    def take(self, document: dict[str, object]) -> bool:
        """True when ``document`` acknowledges one awaited part (it is then not relayed)."""
        if self._venue is Venue.BYBIT:
            return self._take_bybit(document)
        if self._venue is Venue.OKX:
            return self._take_okx(document)
        feed = document.get("feed")
        if document.get("event") != "subscribed" or feed not in self._kraken:
            return False
        self._kraken.discard(feed)
        return True

    def _take_bybit(self, document: dict[str, object]) -> bool:
        if document.get("op") != "subscribe" or document.get("success") is not True:
            return False
        self._bybit = max(self._bybit - 1, 0)
        return True

    def _take_okx(self, document: dict[str, object]) -> bool:
        if document.get("event") != "subscribe":
            return False
        for wanted in self._okx:
            if _subset(wanted, document.get("arg")):
                self._okx.remove(wanted)
                return True
        return False


def _consumer(spec: StreamSpec) -> tuple[Venue, str]:
    """The core stream a session feeds: the OKX business session feeds the swap account's."""
    return spec.venue, OKX_SWAP if spec.segment == OKX_BUSINESS else spec.segment


class Liveness:
    """Which sessions are live (every subscribe acknowledged). A core stream is live again only
    when EVERY session that feeds it is (the OKX swap account: private and business)."""

    def __init__(self, specs: Iterable[StreamSpec], *, quarantined: bool = False) -> None:
        self._lock = threading.Lock()
        self._condition = threading.Condition(self._lock)
        self._quarantined = quarantined
        self._failure: BaseException | None = None
        self._feeds: dict[tuple[Venue, str], set[tuple[Venue, str]]] = {}
        for spec in specs:
            self._feeds.setdefault(_consumer(spec), set()).add((spec.venue, spec.segment))
        self._live: set[tuple[Venue, str]] = set()
        self._generation: dict[tuple[Venue, str], int] = {}
        self._relay: Relay | None = None

    def bind_relay(self, relay: Relay) -> None:
        """Attach the one existing Relay before any private session starts."""
        with self._lock:
            if self._relay is relay:
                return
            if type(relay) is not Relay or self._relay is not None or self._live:
                raise ValueError("private session liveness relay changed")
            self._relay = relay

    def _changed(self, spec: StreamSpec) -> tuple[Relay | None, SessionStatus, bool]:
        scope = _consumer(spec)
        live = bool(self._feeds.get(scope)) and self._feeds[scope] <= self._live
        generation = self._generation.get(scope, 0) + 1
        self._generation[scope] = generation
        relay = None if self._quarantined else self._relay
        return relay, SessionStatus(scope[1], "LIVE" if live else "DOWN", generation), live

    def up(self, spec: StreamSpec) -> bool:
        """``spec``'s session is live; True when every session of its core stream now is."""
        with self._lock:
            self._live.add((spec.venue, spec.segment))
            relay, status, live = self._changed(spec)
            self._condition.notify_all()
            notifications = (
                () if relay is None else relay._stage_session_transition(spec.venue, status)  # noqa: SLF001 -- One atomic session/relay state change; no I/O.
            )
        if relay is not None:
            relay._notify_subscriptions(notifications)  # noqa: SLF001 -- Ring only after both locks are released.
        return live

    def down(self, spec: StreamSpec) -> None:
        with self._lock:
            self._live.discard((spec.venue, spec.segment))
            relay, status, _ = self._changed(spec)
            self._condition.notify_all()
            notifications = (
                () if relay is None else relay._stage_session_transition(spec.venue, status)  # noqa: SLF001 -- One atomic session/relay state change; no I/O.
            )
        if relay is not None:
            relay._notify_subscriptions(notifications)  # noqa: SLF001 -- Ring only after both locks are released.

    def publish(self, spec: StreamSpec, frame: str) -> None:
        """Publish a frame with this actual session's lifecycle and consumer scope."""
        with self._lock:
            if self._quarantined:
                return
            relay = self._relay
            if relay is None:
                raise ValueError("private session relay unavailable")
            venue, segment = _consumer(spec)
            notifications = relay._stage_session_frame(  # noqa: SLF001 -- Same ordered session/relay transaction.
                venue, segment, frame, live=(spec.venue, spec.segment) in self._live
            )
        relay._notify_subscriptions(notifications)  # noqa: SLF001 -- No I/O under either lock.

    def gap(self, venue: Venue) -> None:
        with self._lock:
            relay = None if self._quarantined else self._relay
        if relay is not None:
            relay.gap(venue)

    def wait_authenticated(self, *, clock: Clock, deadline_ns: int) -> None:
        """Wait for ALL original session ACK sets, observing current state under its lock."""
        with self._condition:
            required = {pair for feed in self._feeds.values() for pair in feed}
            while not required or not required <= self._live:
                if self._failure is not None:
                    raise SessionError("candidate session worker failed")
                left = (deadline_ns - clock.monotonic_ns()) / _NS_PER_S
                if left <= 0:
                    raise SessionError("candidate authentication incomplete")
                self._condition.wait(left)
            if self._failure is not None:
                raise SessionError("candidate session worker failed")
            if clock.monotonic_ns() >= deadline_ns:
                raise SessionError("candidate authentication timed out")

    def require_authenticated(self) -> None:
        with self._lock:
            required = {pair for feed in self._feeds.values() for pair in feed}
            if self._failure is not None or not required or not required <= self._live:
                raise SessionError("candidate authentication unavailable at handoff")

    @property
    def failure(self) -> BaseException | None:
        with self._lock:
            return self._failure

    def failed(self, error: BaseException) -> None:
        with self._condition:
            if self._failure is None:
                self._failure = error
            self._condition.notify_all()

    def generations(self) -> dict[tuple[Venue, str], int]:
        with self._lock:
            return dict(self._generation)

    def promote(self, previous: Iterable["Liveness"]) -> None:
        """Transfer the current authenticated sessions after old owners have joined."""
        generations: dict[tuple[Venue, str], int] = {}
        for prior in previous:
            for scope, generation in prior.generations().items():
                generations[scope] = max(generations.get(scope, 0), generation)
        notifications: list[Subscription] = []
        with self._condition:
            required = {pair for feed in self._feeds.values() for pair in feed}
            if (
                not self._quarantined
                or self._failure is not None
                or not required
                or not required <= self._live
            ):
                raise SessionError("candidate authentication unavailable at handoff")
            relay = self._relay
            if relay is None:
                raise SessionError("candidate relay unavailable")
            self._quarantined = False
            for scope in self._feeds:
                generation = max(self._generation.get(scope, 0), generations.get(scope, 0)) + 1
                self._generation[scope] = generation
                notifications.extend(
                    relay._stage_session_transition(  # noqa: SLF001 -- Original ordered relay transaction.
                        scope[0], SessionStatus(scope[1], "LIVE", generation)
                    )
                )
        relay._notify_subscriptions(tuple(notifications))  # noqa: SLF001 -- No I/O under locks.
        for venue, _segment in self._feeds:
            relay.gap(venue)


# ---------------------------------------------------------------------------------------------
# The TLS connection of a session
# ---------------------------------------------------------------------------------------------


class SerialTls:
    """A session's TLS connection, used by one thread at a time.

    websockets' sync client reads its socket in a thread of its own while the session's thread
    and the WebSocket keepalive write to it. On a plain ``ssl.SSLSocket`` both run OpenSSL on the
    same SSL object at once, which OpenSSL does not allow: a TLS 1.3 NewSessionTicket, which a
    venue sends right after the handshake, read while the opening request was being written lost
    that request (the opening handshake waited out OPEN_TIMEOUT_S: 57 of 3,000 loopback
    handshakes) or crashed the process (SIGSEGV). Here the socket is non-blocking, every call on
    the SSL object runs under one lock, and a thread waits for the socket with the lock released.
    Only what websockets' sync connection calls is offered; ``settimeout`` bounds each wait as a
    socket timeout bounds each blocking call."""

    def __init__(self, tls: ssl.SSLSocket) -> None:
        tls.settimeout(0.0)  # non-blocking
        self._tls = tls
        self._lock = threading.Lock()
        self._timeout: float | None = None

    def settimeout(self, timeout: float | None) -> None:
        self._timeout = timeout

    def getsockname(self) -> object:
        return self._tls.getsockname()

    def getpeername(self) -> object:
        return self._tls.getpeername()

    def recv(self, size: int) -> bytes:
        while True:
            with self._lock:
                try:
                    return self._tls.recv(size)
                except ssl.SSLWantWriteError:
                    writable = True
                except (ssl.SSLWantReadError, BlockingIOError):
                    writable = False
            if not self._wait(writable=writable, timeout=self._timeout):
                raise TimeoutError("timed out")

    def sendall(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            with self._lock:
                try:
                    view = view[self._tls.send(view) :]
                    continue
                except (ssl.SSLWantWriteError, BlockingIOError):
                    writable = True
                except ssl.SSLWantReadError:
                    writable = False
            if writable and not self._wait(writable=True, timeout=self._timeout):
                raise TimeoutError("timed out")
            if not writable:
                self._wait(writable=False, timeout=TLS_RETRY_S)

    def shutdown(self, how: int) -> None:
        with self._lock:
            self._tls.shutdown(how)

    def close(self) -> None:
        with self._lock:
            self._tls.close()

    def _wait(self, *, writable: bool, timeout: float | None) -> bool:
        """Wait, with the lock released, until the socket can be written (or read) or
        ``timeout`` (None: no limit) has passed; True when it can."""
        poller = select.poll()
        poller.register(self._tls, select.POLLOUT if writable else select.POLLIN)
        return bool(poller.poll(None if timeout is None else timeout * _MS_PER_S))


class _SerialTlsContext:
    """What websockets' sync client calls its ``ssl`` argument with, ``wrap_socket`` only: the
    TLS handshake with the session's own context (its trust store and hostname check), within the
    opening deadline websockets set on the socket, and the connection as ``SerialTls``."""

    def __init__(self, context: ssl.SSLContext) -> None:
        self._context = context

    def wrap_socket(self, sock: socket.socket, server_hostname: str) -> SerialTls:
        return SerialTls(self._context.wrap_socket(sock, server_hostname=server_hostname))


# ---------------------------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------------------------


class PrivateSession:
    """One private stream: open, log on, subscribe with the fixed list, relay until it ends."""

    def __init__(  # noqa: PLR0913 - every seam explicit
        self,
        spec: StreamSpec,
        *,
        keys: KeySource,
        relay: Relay,
        context: ssl.SSLContext,
        origins: Origins,
        stamp_ms: Callable[[], int],
        clock: Clock,
        listen_keys: ListenKeys | None = None,
        ping_s: float = PING_S,
        liveness: Liveness | None = None,
        auth_pool: SenderPool | None = None,
        operation_deadline_ns: int | None = None,
    ) -> None:
        try:
            allowed = egress().allowed(spec.venue, spec.host)
        except EgressError:
            allowed = False
        if not allowed or (spec.venue is Venue.BINANCE and listen_keys is None):
            raise SessionError("stream refused")
        self._spec = spec
        self._keys = keys
        self._auth_pool = auth_pool
        self._operation_deadline_ns = operation_deadline_ns
        self._stop: threading.Event | None = None
        self._relay = relay
        self._context = context
        self._origins = origins
        self._stamp_ms = stamp_ms
        self._clock = clock
        self._listen_keys = listen_keys
        self._ping_ns = int(ping_s * _NS_PER_S)
        self._liveness = liveness or Liveness((spec,))
        self._liveness.bind_relay(relay)
        self._live_ns: int | None = None

    @property
    def spec(self) -> StreamSpec:
        return self._spec

    def hold_s(self) -> float:
        """How long the next session must wait: the Binance pool's after-429 hold, else 0."""
        if self._spec.venue is not Venue.BINANCE or self._listen_keys is None:
            return 0.0
        return self._listen_keys.held_ms() / _MS_PER_S

    def run(self, stop: threading.Event) -> bool:
        """One session; returns when it ends, fails or ``stop`` is set (the relay gets a gap).

        True when it ran healthily: live (every subscribe acknowledged) for ``HEALTHY_S``."""
        self._stop = stop
        try:
            with contextlib.suppress(
                OSError,
                WebSocketException,
                SessionError,
                SigningRefusedError,
                VaultError,
                ValueError,
            ):
                self._run(stop)
        finally:
            self._liveness.down(self._spec)
            self._liveness.gap(self._spec.venue)
        return self._healthy()

    def _healthy(self) -> bool:
        live, self._live_ns = self._live_ns, None
        return live is not None and self._clock.monotonic_ns() - live >= HEALTHY_S * _NS_PER_S

    def _live(self) -> None:
        """Every subscribe is acknowledged: when the whole core stream is live again, its gap
        (core's FULL run starts only now, with the stream buffering, L-F)."""
        self._live_ns = self._clock.monotonic_ns()
        if self._liveness.up(self._spec):
            self._liveness.gap(self._spec.venue)

    def _run(self, stop: threading.Event) -> None:
        venue = self._spec.venue
        listen: ListenKey | None = None
        path = self._spec.path
        if self._listen_keys is not None and venue is Venue.BINANCE:
            listen = self._listen_keys.create(self._spec.segment)
            if listen is None:
                raise SessionError("no listenKey")
            path = listen.stream_path(self._spec.path)
        with self._open(path) as session:
            try:
                secrets = (
                    self._authenticate(session)
                    if self._auth_pool is None
                    else self._auth_pool.run(
                        self._spec.host,
                        protect=False,
                        work=lambda: self._authenticate(session),
                        venue=venue,
                    )
                )
            except PoolStoppedError:
                raise SessionError("private authentication admission held") from None
            frames = _session_subscribe_frames(self._spec)  # Kraken: sent with its challenge
            for frame in frames:
                self._send(session, frame)
            acks = _Acks(self._spec, frames)
            while not acks.done:
                self._await(session, acks.take, lambda text: self._inbound(text, listen, secrets))
            self._live()
            self._relay_until(session, stop, listen, secrets)

    @staticmethod
    def _has_secret(text: str, listen: ListenKey | None, secrets: tuple[str, ...]) -> bool:
        """Check original bytes and decoded strings, including duplicate JSON fields.

        Only session authentication values are held here, never signing keys. Keeping
        object pairs preserves even an overwritten value that a downstream parser may
        interpret differently. Malformed private data cannot prove it is secret-free.
        """

        def found(value: str) -> bool:
            return (listen is not None and listen.found_in(value)) or any(
                secret in value for secret in secrets
            )

        if found(text):
            return True
        if listen is None and not secrets:
            return False
        try:
            value: object = json.loads(text, object_pairs_hook=list, parse_constant=_refuse)
        except (ValueError, RecursionError):
            return True
        pending = [value]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                if found(item):
                    return True
            elif isinstance(item, (list, tuple)):
                pending.extend(item)
        return False

    def _inbound(self, text: str, listen: ListenKey | None, secrets: tuple[str, ...]) -> None:
        venue = self._spec.venue
        if not relayable(venue, text):
            return
        if self._has_secret(text, listen, secrets):
            self._liveness.gap(venue)  # withheld: a secret never reaches core
            return
        self._liveness.publish(self._spec, text)

    def _relay_until(
        self,
        session: ClientConnection,
        stop: threading.Event,
        listen: ListenKey | None,
        secrets: tuple[str, ...],
    ) -> None:
        venue = self._spec.venue
        ping = ping_frame(venue)
        now = self._clock.monotonic_ns()
        next_ping = now + self._ping_ns
        next_keep = now + KEEPALIVE_S * _NS_PER_S
        while not stop.is_set():
            try:
                message = session.recv(timeout=RECV_POLL_S)
            except TimeoutError:
                message = None
            if isinstance(message, str):
                if listen is not None and _key_expired(message):
                    return  # the venue ended the key: the next session creates a new one
                if self._refusal(message):
                    return  # a channel refused after its subscribe: end, gap, subscribe again
                self._inbound(message, listen, secrets)
            now = self._clock.monotonic_ns()
            if ping is not None and now >= next_ping:
                self._send(session, ping)
                next_ping = now + self._ping_ns
            if listen is not None and self._listen_keys is not None and now >= next_keep:
                if self._listen_keys.keepalive(listen):
                    next_keep = now + KEEPALIVE_S * _NS_PER_S
                    continue
                held_ms = self._listen_keys.held_ms()
                if held_ms <= 0:
                    return  # the key is gone: the next session creates a new one
                next_keep = now + held_ms * _NS_PER_MS  # a G18 hold: keep it alive after its end

    def bind_keys(self, keys: KeySource) -> None:
        """After counted authentication drains, future logons use the published cache."""
        self._keys = keys
        self._operation_deadline_ns = None
        if self._listen_keys is not None:
            self._listen_keys.bind_keys(keys)

    def _authenticate(self, session: ClientConnection) -> tuple[str, ...]:
        key = self._keys.key(self._spec.venue)
        if key is None:
            raise SessionError("no key")
        return self._logon(session, key)

    def _remaining(self, bound_s: float) -> float:
        if self._stop is not None and self._stop.is_set():
            raise SessionError("private session stopped")
        if self._operation_deadline_ns is None:
            return bound_s
        left = (self._operation_deadline_ns - self._clock.monotonic_ns()) / _NS_PER_S
        if left <= 0:
            raise SessionError("candidate operation timed out")
        return min(bound_s, left)

    def _open(self, path: str) -> ClientConnection:
        host = self._spec.host
        raw = socket.create_connection(
            self._origins.address(host), timeout=self._remaining(OPEN_TIMEOUT_S)
        )
        try:
            return connect(
                f"wss://{host}{path}",
                sock=raw,
                ssl=cast("ssl.SSLContext", _SerialTlsContext(self._context)),
                server_hostname=host,
                proxy=None,
                compression=None,
                origin=None,
                user_agent_header=None,
                open_timeout=self._remaining(OPEN_TIMEOUT_S),
                ping_interval=PING_S,
                ping_timeout=PING_S,
                close_timeout=2.0,
                max_size=FRAME_CAP_BYTES,
                logger=_SILENT,
            )
        except BaseException:
            raw.close()
            raise

    def _send(self, session: ClientConnection, frame: str) -> None:
        if not outbound_allowed(self._spec.venue, frame, segment=self._spec.segment):
            raise SessionError("outbound frame refused")
        session.send(frame)

    def _refusal(self, text: str) -> bool:
        if self._spec.venue is Venue.BINANCE:
            return False
        document = _document(text)
        return document is not None and _refused(document)

    def _await(
        self,
        session: ClientConnection,
        accept: Callable[[dict[str, object]], bool],
        other: Callable[[str], None] | None = None,
    ) -> dict[str, object]:
        """The answer ``accept`` takes; a refusal or the timeout ends the session. Any other
        frame goes to ``other`` (relayed while subscribe answers are awaited), else is dropped."""
        deadline = self._clock.monotonic_ns() + int(LOGON_TIMEOUT_S * _NS_PER_S)
        while True:
            left = self._remaining((deadline - self._clock.monotonic_ns()) / _NS_PER_S)
            if left <= 0:
                raise SessionError("answer timed out")
            message = session.recv(timeout=left)
            if not isinstance(message, str):
                continue
            document = _document(message)
            if document is not None and _refused(document):
                raise SessionError("refused")
            if document is not None and accept(document):
                return document
            if other is not None:
                other(message)

    def _logon(self, session: ClientConnection, key: VenueKey) -> tuple[str, ...]:
        """Log on; returns the session's secrets an inbound frame may echo (never relayed)."""
        venue = self._spec.venue
        if venue is Venue.BYBIT:
            frame, secrets = _bybit_auth(key, expires_ms=self._stamp_ms() + AUTH_EXPIRY_MS)
            self._send(session, frame)
            self._await(session, lambda doc: doc.get("op") == "auth" and doc.get("success") is True)
            return secrets
        if venue is Venue.BINANCE:
            return ()  # the listenKey in the path is the authentication; nothing is sent
        if type(key) is not HmacSigningKey:
            raise SessionError("key refused")
        if venue is Venue.OKX:
            frame, secrets = _okx_login(key, timestamp_s=self._stamp_ms() // _MS_PER_S)
            self._send(session, frame)
            self._await(session, lambda doc: doc.get("event") == "login" and doc.get("code") == "0")
            return secrets
        self._send(session, kraken_challenge(key))
        answer = self._await(
            session,
            lambda doc: doc.get("event") == "challenge" and type(doc.get("message")) is str,
        )
        challenge = cast("str", answer["message"])
        api_key, signed = wsauth.kraken(key, challenge=challenge)
        for frame in _kraken_frames(api_key, challenge, signed):
            self._send(session, frame)
        return tuple(secret for secret in (api_key, challenge, signed) if secret)


class Streams:
    """Keeps each private session running: a new session after a pause when one ends."""

    def __init__(
        self, sessions: Iterable[PrivateSession], *, pauses_s: tuple[float, ...] = RECONNECT_S
    ) -> None:
        self._sessions = tuple(sessions)
        self._pauses = pauses_s
        self._stop = threading.Event()
        self._threads: list[tuple[PrivateSession, threading.Event, threading.Thread]] = []
        self.liveness: Liveness | None = None

    def start(self) -> None:
        if self._threads:
            raise SessionError("private streams already started")
        for session in self._sessions:
            stop = threading.Event()
            thread = threading.Thread(
                target=self._keep, args=(session, stop), name="sbox-stream", daemon=True
            )
            self._threads.append((session, stop, thread))
            thread.start()

    def _keep(self, session: PrivateSession, stop: threading.Event) -> None:
        try:
            attempt = 0
            while not stop.is_set():
                if session.run(stop):
                    attempt = 0
                pause = self._pauses[min(attempt, len(self._pauses) - 1)]
                attempt += 1
                if stop.wait(max(pause, session.hold_s())):
                    return
        except BaseException as error:  # noqa: BLE001 -- Retain the actual terminated worker failure.
            if self.liveness is not None:
                self.liveness.failed(error)

    def stop(self, join_s: float = 5.0) -> None:
        self._stop.set()
        for _session, stop, _thread in self._threads:
            stop.set()
        for _session, _stop, thread in self._threads:
            thread.join(join_s)
        if any(thread.is_alive() for _session, _stop, thread in self._threads):
            raise SessionError("private stream retirement incomplete")
        if self.liveness is not None and self.liveness.failure is not None:
            raise SessionError("private stream worker failed")

    def retire(self, venue: Venue, *, clock: Clock, deadline_ns: int) -> None:
        selected = [row for row in self._threads if row[0].spec.venue is venue]
        for _session, stop, _thread in selected:
            stop.set()
        for _session, _stop, thread in selected:
            left = max(0.0, (deadline_ns - clock.monotonic_ns()) / _NS_PER_S)
            thread.join(left)
        if any(thread.is_alive() for _session, _stop, thread in selected):
            raise SessionError("private stream retirement incomplete")

    def bind_keys(self, keys: KeySource) -> None:
        for session in self._sessions:
            session.bind_keys(keys)


def private_streams(  # noqa: PLR0913 - every seam explicit
    *,
    keys: KeySource,
    relay: Relay,
    context: ssl.SSLContext,
    origins: Origins,
    clock: Clock,
    opener: Opener,
    pool: SenderPool,
    weights: WeightBook,
    events: Events,
    venue: Venue | None = None,
    quarantined: bool = False,
    operation_deadline_ns: int | None = None,
) -> Streams:
    """sbx's composition: sbox's own listenKeys and the private session of every venue whose key
    the vault holds, relayed to stream.attach (4.4)."""
    listen = ListenKeys(
        keys=keys, opener=opener, pool=pool, weights=weights, events=events, clock=clock
    )
    specs = tuple(
        spec
        for spec in STREAMS
        if (venue is None or spec.venue is venue) and keys.key(spec.venue) is not None
    )
    liveness = Liveness(specs, quarantined=quarantined)
    streams = Streams(
        PrivateSession(
            spec,
            keys=keys,
            relay=relay,
            context=context,
            origins=origins,
            stamp_ms=lambda: clock.now_utc_ns() // _NS_PER_MS,
            clock=clock,
            listen_keys=listen,
            liveness=liveness,
            auth_pool=pool,
            operation_deadline_ns=operation_deadline_ns,
        )
        for spec in specs
    )
    streams.liveness = liveness
    return streams
