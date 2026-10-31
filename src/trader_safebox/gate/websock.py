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

Connections go to the allow-listed stream host on port 443 (or its loopback rehearsal origin,
http.py ``Origins``), with the system trust store, hostname checks and no proxy. A session's TLS
connection is used by one thread at a time (``SerialTls``): websockets' sync client reads it in a
thread of its own while the session writes, and OpenSSL does not allow one SSL object to be used
by two threads at once.
"""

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
from trader_safebox.gate.relay import Relay
from trader_safebox.gate.senders import KeySource, Opener, SenderPool, VenueKey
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
_NS_PER_S: Final = 1_000_000_000
_NS_PER_MS: Final = 1_000_000
_MS_PER_S: Final = 1_000

BYBIT_TOPICS: Final = ("order", "execution", "position", "wallet")
OKX_CHANNELS: Final = (
    (("channel", "orders"), ("instType", "SWAP")),
    (("channel", "positions"), ("instType", "SWAP")),
    (("channel", "account"),),
)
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
    StreamSpec(Venue.OKX, "OKX_SWAP", "ws.okx.com", "/ws/v5/private"),
    StreamSpec(Venue.KRAKEN, "KRAKEN_PF", "futures.kraken.com", "/ws/v1"),
)
"""The private streams of 4.4 (Binance's path is completed by its listenKey). Binance USD-M is
/private/ws/<listenKey> and COIN-M /ws/<listenKey> (p5 PLAN E9, DOC: the USD-M /ws path stopped
after 2026-04-23; no COIN-M /private route is documented)."""


# ---------------------------------------------------------------------------------------------
# The outbound grammar and its builders
# ---------------------------------------------------------------------------------------------


def _dump(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _okx_args() -> list[dict[str, str]]:
    return [dict(channel) for channel in OKX_CHANNELS]


def bybit_auth(key: VenueKey, *, expires_ms: int) -> str:
    api_key, expires, signature = wsauth.bybit(key, expires_ms=expires_ms)
    return _dump({"op": "auth", "args": [api_key, int(expires), signature]})


def okx_login(key: HmacSigningKey, *, timestamp_s: int) -> str:
    api_key, passphrase, stamp, signature = wsauth.okx(key, timestamp_s=timestamp_s)
    fields = {"apiKey": api_key, "passphrase": passphrase, "timestamp": stamp, "sign": signature}
    return _dump({"op": "login", "args": [fields]})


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
    """The fixed topic list of a venue (Kraken's need its challenge: ``kraken_subscribe``)."""
    if venue is Venue.BYBIT:
        return (_dump({"op": "subscribe", "args": list(BYBIT_TOPICS)}),)
    if venue is Venue.OKX:
        return (_dump({"op": "subscribe", "args": _okx_args()}),)
    return ()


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


def _okx_allowed(value: dict[str, object]) -> bool:
    if set(value) != {"op", "args"}:
        return False
    args = value["args"]
    if value["op"] == "subscribe":
        return args == _okx_args()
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


def outbound_allowed(venue: Venue, frame: object) -> bool:
    """True only for a login, a subscribe with the fixed topic list, or a ping of ``venue``.

    Never an order operation, an unsubscribe or any other frame; never any frame on Binance.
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
    check = {Venue.BYBIT: _bybit_allowed, Venue.OKX: _okx_allowed, Venue.KRAKEN: _kraken_allowed}
    return check[venue](cast("dict[str, object]", value))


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
    ) -> None:
        try:
            allowed = egress().allowed(spec.venue, spec.host)
        except EgressError:
            allowed = False
        if not allowed or (spec.venue is Venue.BINANCE and listen_keys is None):
            raise SessionError("stream refused")
        self._spec = spec
        self._keys = keys
        self._relay = relay
        self._context = context
        self._origins = origins
        self._stamp_ms = stamp_ms
        self._clock = clock
        self._listen_keys = listen_keys
        self._ping_ns = int(ping_s * _NS_PER_S)

    @property
    def spec(self) -> StreamSpec:
        return self._spec

    def hold_s(self) -> float:
        """How long the next session must wait: the Binance pool's after-429 hold, else 0."""
        if self._spec.venue is not Venue.BINANCE or self._listen_keys is None:
            return 0.0
        return self._listen_keys.held_ms() / _MS_PER_S

    def run(self, stop: threading.Event) -> None:
        """One session; returns when it ends, fails or ``stop`` is set (the relay gets a gap)."""
        try:
            self._run(stop)
        except (
            OSError,
            WebSocketException,
            SessionError,
            SigningRefusedError,
            VaultError,
            ValueError,
        ):
            return
        finally:
            self._relay.gap(self._spec.venue)

    def _run(self, stop: threading.Event) -> None:
        venue = self._spec.venue
        key = self._keys.key(venue)
        if key is None:
            raise SessionError("no key")
        listen: ListenKey | None = None
        path = self._spec.path
        if self._listen_keys is not None and venue is Venue.BINANCE:
            listen = self._listen_keys.create(self._spec.segment)
            if listen is None:
                raise SessionError("no listenKey")
            path = listen.stream_path(self._spec.path)
        with self._open(path) as session:
            secrets = self._logon(session, key)
            for frame in subscribe_frames(venue):
                self._send(session, frame)
            self._relay_until(session, stop, listen, secrets)

    def _inbound(self, text: str, listen: ListenKey | None, secrets: tuple[str, ...]) -> None:
        venue = self._spec.venue
        if not relayable(venue, text):
            return
        if (listen is not None and listen.found_in(text)) or any(s in text for s in secrets):
            self._relay.gap(venue)  # withheld: a secret of this session never reaches core
            return
        self._relay.publish(venue, text)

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

    def _open(self, path: str) -> ClientConnection:
        host = self._spec.host
        raw = socket.create_connection(self._origins.address(host), timeout=OPEN_TIMEOUT_S)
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
                open_timeout=OPEN_TIMEOUT_S,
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
        if not outbound_allowed(self._spec.venue, frame):
            raise SessionError("outbound frame refused")
        session.send(frame)

    def _await(
        self, session: ClientConnection, accept: Callable[[dict[str, object]], bool]
    ) -> dict[str, object]:
        deadline = self._clock.monotonic_ns() + int(LOGON_TIMEOUT_S * _NS_PER_S)
        while True:
            left = (deadline - self._clock.monotonic_ns()) / _NS_PER_S
            if left <= 0:
                raise SessionError("logon timed out")
            message = session.recv(timeout=left)
            document = _document(message) if isinstance(message, str) else None
            if document is None:
                continue
            if document.get("event") == "error" or document.get("success") is False:
                raise SessionError("logon refused")
            if accept(document):
                return document

    def _logon(self, session: ClientConnection, key: VenueKey) -> tuple[str, ...]:
        """Log on; returns the session's secrets an inbound frame may echo (never relayed)."""
        venue = self._spec.venue
        if venue is Venue.BYBIT:
            self._send(session, bybit_auth(key, expires_ms=self._stamp_ms() + AUTH_EXPIRY_MS))
            self._await(session, lambda doc: doc.get("op") == "auth" and doc.get("success") is True)
            return ()
        if venue is Venue.BINANCE:
            return ()  # the listenKey in the path is the authentication; nothing is sent
        if type(key) is not HmacSigningKey:
            raise SessionError("key refused")
        if venue is Venue.OKX:
            self._send(session, okx_login(key, timestamp_s=self._stamp_ms() // _MS_PER_S))
            self._await(session, lambda doc: doc.get("event") == "login" and doc.get("code") == "0")
            return ()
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
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        for session in self._sessions:
            thread = threading.Thread(
                target=self._keep, args=(session,), name="sbox-stream", daemon=True
            )
            self._threads.append(thread)
            thread.start()

    def _keep(self, session: PrivateSession) -> None:
        attempt = 0
        while not self._stop.is_set():
            session.run(self._stop)
            pause = self._pauses[min(attempt, len(self._pauses) - 1)]
            attempt += 1
            if self._stop.wait(max(pause, session.hold_s())):  # never during a G18 hold
                return

    def stop(self, join_s: float = 5.0) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(join_s)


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
) -> Streams:
    """sbx's composition: sbox's own listenKeys and the private session of every venue whose key
    the vault holds, relayed to stream.attach (4.4)."""
    listen = ListenKeys(
        keys=keys, opener=opener, pool=pool, weights=weights, events=events, clock=clock
    )
    return Streams(
        PrivateSession(
            spec,
            keys=keys,
            relay=relay,
            context=context,
            origins=origins,
            stamp_ms=lambda: clock.now_utc_ns() // _NS_PER_MS,
            clock=clock,
            listen_keys=listen,
        )
        for spec in STREAMS
        if keys.key(spec.venue) is not None
    )
