"""PROTOTYPE of the recommended stream-connection wrapper (scratch; validates the recommendation, not product code).

States: CONNECTING, SUBSCRIBING, LIVE, STALLED, RECONNECTING, CLOSED.
Everything that reads time uses the injected clock; every wait is an asyncio wait on the running loop (virtual in tests).
"""
import asyncio
import collections
import enum
import json
import random
import socket
import ssl
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Protocol

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus, InvalidURI, WebSocketException
from websockets.frames import BINARY, CONT, PING, PONG, TEXT, Frame
from websockets.uri import parse_uri

NS = 1_000_000_000


class Clock(Protocol):
    def monotonic_ns(self) -> int: ...


class LoopClock:
    """A clock that IS the loop clock (virtual in tests, time.monotonic in production via the SystemClock instead)."""

    def __init__(self, loop):
        self._loop = loop

    def monotonic_ns(self) -> int:
        return int(self._loop.time() * NS)


class State(enum.Enum):
    CONNECTING = "CONNECTING"
    SUBSCRIBING = "SUBSCRIBING"
    LIVE = "LIVE"
    STALLED = "STALLED"
    RECONNECTING = "RECONNECTING"
    CLOSED = "CLOSED"


@dataclass
class LinkConfig:
    uri: str
    allowed_hosts: frozenset[str] = frozenset({"fstream.binance.com", "dstream.binance.com"})
    allow_plaintext_loopback: bool = False
    subscribe_frames: tuple[dict, ...] = ()
    ssl_context: ssl.SSLContext | None = None
    open_timeout_s: float = 10.0
    close_timeout_s: float = 2.0
    ack_timeout_s: float = 5.0
    ping_period_s: float = 15.0
    pong_timeout_s: float = 10.0
    soft_stall_s: float = 35.0         # no frame at all (not even a PONG): LIVE -> STALLED
    hard_stall_s: float = 60.0         # no frame at all: STALLED -> RECONNECTING
    tick_s: float = 1.0
    starvation_s: float = 5.0          # watchdog tick this late: the loop (or the PC) was away
    lag_max_messages: int = 2000
    lag_max_age_s: float = 5.0
    backoff_base_s: float = 1.0
    backoff_cap_s: float = 60.0
    stable_after_s: float = 60.0
    refused_backoff_s: float = 300.0
    max_size: int = 4 * 2**20
    max_queue: tuple[int, int] = (64, 16)


@dataclass
class Transition:
    at_s: float
    state: State
    reason: str


class RefusedError(Exception):
    """A local rule refused the connection before any I/O."""


class LinkFault(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def make_connection_class(clock: Clock) -> type[ClientConnection]:
    class StampedConnection(ClientConnection):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.stamps: collections.deque[int] = collections.deque()
            self.last_rx_ns = clock.monotonic_ns()
            self.pongs = 0
            self.server_pings = 0
            self._chunk_ns = self.last_rx_ns

        def data_received(self, data: bytes) -> None:
            self._chunk_ns = clock.monotonic_ns()          # as close to the socket read as the library allows
            super().data_received(data)

        def process_event(self, event) -> None:
            super().process_event(event)
            if isinstance(event, Frame):
                self.last_rx_ns = self._chunk_ns
                if event.opcode in (TEXT, BINARY, CONT):
                    if event.fin:
                        self.stamps.append(self._chunk_ns)
                elif event.opcode is PONG:
                    self.pongs += 1
                elif event.opcode is PING:
                    self.server_pings += 1

    return StampedConnection


def make_connect_class():
    class NoRedirectConnect(connect):
        def process_redirect(self, exc):          # a redirect is a refusal, never followed
            return exc

    return NoRedirectConnect


class Link:
    def __init__(self, config: LinkConfig, clock: Clock, on_message: Callable[[int, bytes], Awaitable[None]], rng: random.Random | None = None):
        self.cfg = config
        self.clock = clock
        self.on_message = on_message
        self.rng = rng or random.Random(1)
        self.state = State.CLOSED
        self.transitions: list[Transition] = []
        self.sessions = 0
        self.messages = 0
        self.max_lag_ns = 0
        self._closing = False
        self._task: asyncio.Task | None = None
        self._ws = None
        self._origin_ns = clock.monotonic_ns()
        self._uri = self._validate(config)
        self._connection_class = make_connection_class(clock)
        self._connect_class = make_connect_class()

    # ----- public ---------------------------------------------------------------------
    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._run(), name="stream-link")

    async def aclose(self) -> None:
        self._closing = True
        if self._ws is not None:
            self._ws.transport.abort()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._set(State.CLOSED, "aclose")

    # ----- policy ---------------------------------------------------------------------
    def _validate(self, cfg: LinkConfig):
        try:
            uri = parse_uri(cfg.uri)
        except InvalidURI as exc:
            raise RefusedError(f"bad uri: {exc}") from None
        loopback = uri.host in ("127.0.0.1", "localhost", "::1")
        if not uri.secure and not (cfg.allow_plaintext_loopback and loopback):
            raise RefusedError("not wss")
        if uri.secure and uri.host not in cfg.allowed_hosts and not (cfg.allow_plaintext_loopback and loopback):
            raise RefusedError(f"host not allowed: {uri.host}")
        if uri.username is not None:
            raise RefusedError("user info in uri")
        if uri.path.startswith("/private"):
            raise RefusedError("private path is not available in this phase")
        return uri

    def _set(self, state: State, reason: str = "") -> None:
        if state is not self.state or reason:
            self.state = state
            self.transitions.append(Transition((self.clock.monotonic_ns() - self._origin_ns) / NS, state, reason))

    # ----- main loop ------------------------------------------------------------------
    async def _run(self) -> None:
        failures = 0
        while not self._closing:
            self._set(State.CONNECTING, "")
            started = self.clock.monotonic_ns()
            delay = None
            try:
                ws = await self._open()
            except (OSError, TimeoutError, WebSocketException) as exc:
                reason, delay = self._classify_connect(exc, failures)
            else:
                self._ws = ws
                self.sessions += 1
                try:
                    await self._session(ws)
                    reason = "returned"
                except LinkFault as fault:
                    reason = fault.reason
                except ConnectionClosed as exc:
                    reason = self._classify_closed(ws, exc)
                finally:
                    ws.transport.abort()                  # idempotent; guarantees no half-open socket survives
                    self._ws = None
                if (self.clock.monotonic_ns() - started) / NS >= self.cfg.stable_after_s:
                    failures = 0
            failures += 1
            if delay is None:
                delay = self._backoff(failures)
            self._set(State.RECONNECTING, f"{reason} (wait {delay:.1f}s)")
            await asyncio.sleep(delay)
        self._set(State.CLOSED, "closing")

    def _backoff(self, failures: int) -> float:
        ceiling = min(self.cfg.backoff_cap_s, self.cfg.backoff_base_s * 2 ** (failures - 1))
        return ceiling * self.rng.uniform(0.5, 1.0)

    async def _open(self):
        cfg = self.cfg
        kwargs: dict = {}
        if self._uri.secure:
            kwargs["ssl"] = cfg.ssl_context
        return await self._connect_class(
            cfg.uri, create_connection=self._connection_class, proxy=None, compression=None, user_agent_header="trader-desktop",
            open_timeout=cfg.open_timeout_s, ping_interval=None, ping_timeout=None, close_timeout=cfg.close_timeout_s,
            max_size=cfg.max_size, max_queue=cfg.max_queue, happy_eyeballs_delay=0.25, proto=socket.IPPROTO_TCP, **kwargs,
        )

    def _classify_connect(self, exc: Exception, failures: int) -> tuple[str, float | None]:
        if isinstance(exc, InvalidStatus):
            status = exc.response.status_code
            retry_after = exc.response.headers.get("Retry-After")
            if status in (418, 429):
                wait = float(retry_after) if retry_after and retry_after.isdigit() else (120.0 if status == 418 else 30.0)
                return f"HTTP {status}", max(wait, self._backoff(failures + 1))
            if 400 <= status < 500 or 300 <= status < 400:
                return f"HTTP {status} (refused)", self.cfg.refused_backoff_s
            return f"HTTP {status}", None
        if isinstance(exc, TimeoutError):
            return "open timeout", None
        if isinstance(exc, ssl.SSLError):
            return f"TLS: {type(exc).__name__}", self.cfg.refused_backoff_s
        if isinstance(exc, OSError):
            return f"connect {type(exc).__name__}", None
        return f"handshake {type(exc).__name__}", None

    def _classify_closed(self, ws, exc: ConnectionClosed) -> str:
        parser_exc = ws.protocol.parser_exc
        if parser_exc is not None and exc.sent is not None and exc.sent.code in (1002, 1007, 1009):
            return f"PROTOCOL {type(parser_exc).__name__}"
        if exc.rcvd is None:
            cause = exc.__cause__
            return "RESET" if isinstance(cause, ConnectionResetError) else "EOF"
        return f"SERVER_CLOSE {exc.rcvd.code}"

    # ----- one connection ---------------------------------------------------------------
    async def _session(self, ws) -> None:
        cfg = self.cfg
        pending_ids = {frame["id"] for frame in cfg.subscribe_frames}
        if pending_ids:
            self._set(State.SUBSCRIBING, "")
            for frame in cfg.subscribe_frames:
                await ws.send(json.dumps(frame))
                await asyncio.sleep(0.25)                  # <= 5 control frames per second
        else:
            self._set(State.LIVE, "")
        opened_ns = self.clock.monotonic_ns()
        failures_box: list[BaseException] = []

        async def reader() -> None:
            while True:
                data = await ws.recv(decode=False)
                stamp = ws.stamps.popleft()
                if data[:10] == b'{"result":' or data[:8] == b'{"code":':
                    reply = json.loads(data)
                    if "code" in reply:
                        raise LinkFault(f"SUBSCRIBE rejected: {reply}")
                    pending_ids.discard(reply.get("id"))
                    if not pending_ids and self.state is State.SUBSCRIBING:
                        self._set(State.LIVE, "")
                    continue
                lag = self.clock.monotonic_ns() - stamp
                self.max_lag_ns = max(self.max_lag_ns, lag)
                self.messages += 1
                await self.on_message(stamp, data)

        async def watchdog() -> None:
            tick = int(cfg.tick_s * NS)
            last_tick = self.clock.monotonic_ns()
            while True:
                await asyncio.sleep(cfg.tick_s)
                now = self.clock.monotonic_ns()
                if (now - last_tick) - tick > cfg.starvation_s * NS:
                    raise LinkFault("LOOP_STARVED_OR_RESUMED")
                last_tick = now
                backlog = len(ws.stamps)
                if backlog > cfg.lag_max_messages or (backlog and now - ws.stamps[0] > cfg.lag_max_age_s * NS):
                    raise LinkFault("CONSUMER_LAG")
                if pending_ids and now - opened_ns > cfg.ack_timeout_s * NS:
                    raise LinkFault("ACK_TIMEOUT")
                if backlog:
                    continue                               # we are behind, not the network: do not blame the link
                silence = (now - ws.last_rx_ns) / NS
                if silence > cfg.hard_stall_s:
                    raise LinkFault(f"SILENT {silence:.0f}s")
                if silence > cfg.soft_stall_s:
                    if self.state is State.LIVE:
                        self._set(State.STALLED, f"silent {silence:.0f}s")
                elif self.state is State.STALLED:
                    self._set(State.LIVE, "frame received")

        async def pinger() -> None:
            while True:
                await asyncio.sleep(cfg.ping_period_s)
                fut = await ws.ping()
                try:
                    async with asyncio.timeout(cfg.pong_timeout_s):
                        await fut
                except TimeoutError:
                    pass                                    # liveness is judged by the watchdog on ANY frame

        tasks = [asyncio.get_running_loop().create_task(coro(), name=name) for name, coro in (("reader", reader), ("watchdog", watchdog), ("pinger", pinger))]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
            for task in done:
                task.result()                               # re-raise the first failure
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
