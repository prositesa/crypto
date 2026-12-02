"""stream.attach: the one-way relay of sbox's private streams to core (SI5, ATK-21, PC2-21).

Owner document: .cache/si-design/PLAN.md 4.4 (stream.attach {venue}: the inbound frames of the
    private streams sbox owns on all four venues, the Binance user stream included; core never
    receives a listenKey; PC2-21 "a ping for every subscription; multiplexed connections; core's
    one subscription connection plus 5 request connections"), peers.toml (sbox.sock idle_close_s
    and subscription_ping_s) and task SI5 (inbound frames relayed to stream.attach; mutation "the
    relay forwarding a frame from core").

The relay is one way. ``Relay.publish`` takes the inbound text frames of a venue session
(websock.py) and queues them, in order, on every subscription of that venue. Nothing core sends
ever reaches a venue session: the relay holds no reference to one, and the only frame core may
send on a stream connection is stream.attach {venue}, which adds a subscription or pings an
existing one; any other frame closes the connection.

What sbox sends on a stream connection (verb stream.attach, closed payloads, at most the cap):
* {"attached": venue} once per subscription, {"pong": venue} for core's ping of one;
* {"frame": text, "seq": n, "venue": venue}: one inbound frame, its text unchanged;
* {"gap": venue, "seq": n}: frames were lost (the session ended or reconnected, the queue
  overflowed, or a frame was over the reply cap); core reconciles from signed reads;
* {"ping": n} after ``SUBSCRIPTION_PING_S`` with nothing sent to core.
Core sends at least one frame per idle_close_s (300 s); a connection that carries only pings
stays open. ``serve_sbox`` serves sbox.sock: a connection's first frame makes it a gate.write
connection or a stream connection.
"""

import json
import socket
import threading
from collections import deque
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from trader_safebox import wire
from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.gate.conn import (
    FrameError,
    Request,
    encode_answer,
    read_any,
    read_request,
    send_answer,
    send_reply,
)
from trader_safebox.gate.server import ConnectionHandler, GateWrite
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from trader_safebox.guard.facts import Published

STREAM_VERB: Final = "stream.attach"
GUARD_VERB: Final = "guard.facts"
SUBSCRIPTION_PING_S: Final = 30
"""Equal to sbox.sock's subscription_ping_s in peers.toml (tested)."""
SUBSCRIPTION_QUEUE: Final = 1_024
"""Frames held per subscription; beyond it the queue is replaced by one gap."""
WAKE_POLL_S: Final = 0.25
"""The longest a stream connection waits before it checks its idle and ping clocks."""
_NS_PER_S: Final = 1_000_000_000
_DOORBELL: Final = b"\x00"
_DRAIN_BYTES: Final = 4_096


@dataclass(frozen=True, slots=True)
class SessionStatus:
    """A private session's original, sequenced lifecycle observation."""

    segment: str
    state: str
    generation: int

    def __post_init__(self) -> None:
        if (
            type(self.segment) is not str
            or not self.segment
            or type(self.state) is not str
            or self.state not in {"UNKNOWN", "LIVE", "DOWN"}
            or type(self.generation) is not int
            or (self.state == "UNKNOWN" and self.generation != 0)
            or (self.state != "UNKNOWN" and self.generation <= 0)
        ):
            raise ValueError("private session status refused")


@dataclass(frozen=True, slots=True)
class ScopedFrame:
    """Frame tagged by the private session which actually received it."""

    segment: str
    generation: int
    text: str


class Subscription:
    """One venue's frames for one stream connection; ``None`` in the queue is a gap."""

    __slots__ = ("_bell", "_lock", "_pending", "_scoped_frames", "_scopes", "venue")

    def __init__(self, venue: Venue | None, bell: socket.socket | None) -> None:
        self.venue = venue
        self._bell = bell
        self._lock = threading.Lock()
        self._pending: deque[str | SessionStatus | ScopedFrame | None] = deque()
        self._scoped_frames = False
        self._scopes: set[str] = set()

    def _enqueue(self, frame: str | SessionStatus | ScopedFrame | None) -> None:
        with self._lock:
            if frame is not None and len(self._pending) >= SUBSCRIPTION_QUEUE:
                self._pending.clear()  # overflow: what was held becomes one gap
                self._pending.append(None)
            if frame is not None:
                self._pending.append(frame)
            elif not self._pending or self._pending[-1] is not None:
                self._pending.append(None)

    def _notify(self) -> None:
        if self._bell is not None:
            try:
                self._bell.send(_DOORBELL)
            except OSError:
                return

    def _enable_scoped_frames(self) -> None:
        with self._lock:
            if not self._scoped_frames:
                self._scoped_frames = True
                if self._pending:
                    self._pending.clear()
                    self._pending.append(None)

    def offer(self, frame: str | SessionStatus | None) -> None:
        self._enqueue(frame)
        self._notify()

    def drain(self) -> list[str | SessionStatus | ScopedFrame | None]:
        with self._lock:
            items = list(self._pending)
            self._pending.clear()
        return items


class Relay:
    """The subscriptions of every venue; sessions publish, stream connections drain."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscriptions: dict[Venue | None, set[Subscription]] = {
            **{venue: set() for venue in Venue},
            None: set(),
        }
        self._session_states: dict[tuple[Venue, str], SessionStatus] = {}

    def attach(self, venue: Venue, bell: socket.socket | None = None) -> Subscription:
        subscription = Subscription(venue, bell)
        with self._lock:
            self._subscriptions[venue].add(subscription)
        return subscription

    def attach_guard(self, bell: socket.socket | None = None) -> Subscription:
        subscription = Subscription(None, bell)
        with self._lock:
            self._subscriptions[None].add(subscription)
        return subscription

    def detach(self, subscription: Subscription) -> None:
        with self._lock:
            self._subscriptions[subscription.venue].discard(subscription)

    def subscribers(self, venue: Venue) -> int:
        with self._lock:
            return len(self._subscriptions[venue])

    def _offer(self, venue: Venue | None, frame: str | None) -> None:
        with self._lock:
            subscriptions = tuple(self._subscriptions[venue])
            for subscription in subscriptions:
                item = None if venue is not None and subscription._scoped_frames else frame  # noqa: SLF001 -- Untagged frames cannot establish a scoped source.
                subscription._enqueue(item)  # noqa: SLF001 -- Same relay-owned bounded queue.
        for subscription in subscriptions:
            subscription._notify()  # noqa: SLF001 -- Doorbell follows the relay lock.

    def observe_session(self, subscription: Subscription, segment: str) -> None:
        """Enqueue a current scoped snapshot before any later transition."""
        venue = subscription.venue
        if venue is None:
            raise ValueError("session scope requires a venue")
        with self._lock:
            if subscription not in self._subscriptions[venue]:
                raise ValueError("session subscription is detached")
            subscription._scopes.add(segment)  # noqa: SLF001 -- Scope is registered under this relay lock.
            status = self._session_states.get(
                (venue, segment), SessionStatus(segment, "UNKNOWN", 0)
            )
            subscription._enqueue(status)  # noqa: SLF001 -- Same relay-owned bounded queue.
        subscription._notify()  # noqa: SLF001 -- Doorbell follows the relay lock.

    def scoped_frames(self, subscription: Subscription) -> None:
        """Opt an existing connection into producer-scoped frames in relay order."""
        venue = subscription.venue
        with self._lock:
            if venue is None or subscription not in self._subscriptions[venue]:
                raise ValueError("scoped subscription is detached")
            subscription._enable_scoped_frames()  # noqa: SLF001 -- Relay owns this subscription mode.

    def _stage_session_transition(
        self, venue: Venue, status: SessionStatus
    ) -> tuple[Subscription, ...]:
        """Queue a generation atomically; caller rings doorbells after its own lock."""
        key = venue, status.segment
        with self._lock:
            prior = self._session_states.get(key)
            if prior is not None and prior.generation >= status.generation:
                return ()
            self._session_states[key] = status
            subscriptions = tuple(
                item
                for item in self._subscriptions[venue]
                if status.segment in item._scopes  # noqa: SLF001 -- Scope is owned by this relay.
            )
            for subscription in subscriptions:
                subscription._enqueue(status)  # noqa: SLF001 -- Same relay-owned bounded queue.
        return subscriptions

    @staticmethod
    def _notify_subscriptions(subscriptions: tuple[Subscription, ...]) -> None:
        for subscription in subscriptions:
            subscription._notify()  # noqa: SLF001 -- Doorbell follows the relay lock.

    def session_transition(self, venue: Venue, status: SessionStatus) -> None:
        """Publish a session generation without holding a lock across I/O."""
        self._notify_subscriptions(self._stage_session_transition(venue, status))

    def publish(self, venue: Venue, frame: str) -> None:
        """One inbound text frame of ``venue``'s private session (websock.py only)."""
        if type(frame) is str:
            self._offer(venue, frame)

    def _stage_session_frame(
        self, venue: Venue, segment: str, frame: str, *, live: bool
    ) -> tuple[Subscription, ...]:
        """Queue a frame under the original liveness and relay locks, with no I/O."""
        with self._lock:
            status = self._session_states.get((venue, segment))
            subscriptions = tuple(self._subscriptions[venue])
            for subscription in subscriptions:
                item: str | ScopedFrame | None = frame
                if subscription._scoped_frames:  # noqa: SLF001 -- Relay owns this subscription mode.
                    item = (
                        ScopedFrame(segment, status.generation, frame)
                        if live and status is not None and status.state == "LIVE"
                        else None
                    )
                subscription._enqueue(item)  # noqa: SLF001 -- Same relay-owned bounded queue.
        return subscriptions

    def publish_guard(self, publication: "Published") -> None:
        """Fan out the exact publication on the existing bounded relay subscriptions."""
        body = json.dumps(
            {"facts": json.loads(publication.raw), "sha256": publication.sha256},
            sort_keys=True,
            separators=(",", ":"),
        )
        self._offer(None, body)

    def gap(self, venue: Venue) -> None:
        """Frames of ``venue`` may have been lost (a session ended)."""
        self._offer(venue, None)


def _guard_subscribe(payload: Mapping[str, object]) -> bool:
    return set(payload) == {"subscribe"} and payload["subscribe"] is True


def _venue_of(payload: Mapping[str, object]) -> Venue | None:
    value = payload.get("venue")
    if set(payload) != {"venue"} or type(value) is not str:
        return None
    try:
        return Venue(value)
    except ValueError:
        return None


def _session_scope(payload: Mapping[str, object]) -> tuple[Venue, str] | None:
    """Only an existing private-session consumer can be observed."""
    if set(payload) != {"venue", "segment"}:
        return None
    venue, segment = _venue_of({"venue": payload["venue"]}), payload["segment"]
    if venue is None or type(segment) is not str:
        return None
    from trader_safebox.gate.websock import STREAMS, _consumer  # noqa: PLC0415 -- Existing session catalogue; imported after relay construction.

    return (
        (venue, segment) if any(_consumer(spec) == (venue, segment) for spec in STREAMS) else None
    )


class _StreamConnection:
    """One core stream connection: one thread waits on core and on the relay doorbell."""

    def __init__(
        self, lease: AcceptedConnection, relay: Relay, clock: Clock, *, guard_enabled: bool
    ) -> None:
        self._guard_enabled = guard_enabled
        self._guard: Subscription | None = None
        self._lease = lease
        self._relay = relay
        self._clock = clock
        self._subscriptions: dict[Venue, Subscription] = {}
        self._seq: dict[Venue, int] = {}
        self._pings = 0
        now = clock.monotonic_ns()
        self._last_in = now
        self._last_out = now
        self._idle_ns = lease.idle_close_s * _NS_PER_S
        self._ping_ns = SUBSCRIPTION_PING_S * _NS_PER_S

    def run(self, first: Request) -> None:
        bell_in, bell_out = socket.socketpair()
        bell_in.settimeout(0.0)
        bell_out.settimeout(0.0)
        try:
            if not self._attach(first, bell_out):
                return
            while True:
                self._flush()
                now = self._clock.monotonic_ns()
                if now - self._last_in >= self._idle_ns:
                    return
                if now - self._last_out >= self._ping_ns:
                    self._pings += 1
                    self._send({"ping": self._pings})
                if self._lease.wait(WAKE_POLL_S, bell_in):
                    request = read_request(self._lease, clock=self._clock)
                    if not self._attach(request, bell_out):
                        return
                _drain(bell_in)
        except (FrameError, AdmissionError, OSError):
            return
        finally:
            for subscription in self._subscriptions.values():
                self._relay.detach(subscription)
            if self._guard is not None:
                self._relay.detach(self._guard)
            bell_in.close()
            bell_out.close()

    def _attach(self, request: Request, bell: socket.socket) -> bool:  # noqa: PLR0911 -- Closed verbs retain separate refusals.
        if request.verb == GUARD_VERB:
            if not self._guard_enabled or not _guard_subscribe(request.payload):
                return False
            self._last_in = self._clock.monotonic_ns()
            if self._guard is None:
                self._guard = self._relay.attach_guard(bell)
                self._write(encode_answer(GUARD_VERB, {"subscribed": True}))
            else:
                self._write(encode_answer(GUARD_VERB, {"pong": True}))
            return True
        if request.verb != STREAM_VERB:
            return False
        if (
            set(request.payload) == {"venue", "scoped_frames"}
            and request.payload["scoped_frames"] is True
        ):
            venue = _venue_of({"venue": request.payload["venue"]})
            if venue is None:
                return False
            subscription = self._subscriptions.get(venue)
            if subscription is None:
                return False
            self._last_in = self._clock.monotonic_ns()
            self._relay.scoped_frames(subscription)
            self._send({"scoped": venue.value})
            return True
        scope = _session_scope(request.payload)
        if scope is not None:
            venue, segment = scope
            subscription = self._subscriptions.get(venue)
            if subscription is None:
                return False
            self._last_in = self._clock.monotonic_ns()
            self._relay.observe_session(subscription, segment)
            return True
        legacy_venue = _venue_of(request.payload)
        if legacy_venue is None:
            return False
        self._last_in = self._clock.monotonic_ns()
        if legacy_venue in self._subscriptions:
            self._send({"pong": legacy_venue.value})
            return True
        self._subscriptions[legacy_venue] = self._relay.attach(legacy_venue, bell)
        self._seq[legacy_venue] = 0
        self._send({"attached": legacy_venue.value})
        return True

    def _next(self, venue: Venue) -> int:
        self._seq[venue] += 1
        return self._seq[venue]

    def _flush(self) -> None:  # noqa: C901 -- One ordered relay with closed payload variants.
        if self._guard is not None:
            for item in self._guard.drain():
                data = None
                if isinstance(item, str):
                    with suppress(FrameError, ValueError):
                        data = encode_answer(GUARD_VERB, json.loads(item))
                if data is None:
                    data = encode_answer(GUARD_VERB, {"gap": True})
                self._write(data)
        for venue, subscription in self._subscriptions.items():
            for item in subscription.drain():
                seq = self._next(venue)
                data = None
                if isinstance(item, SessionStatus):
                    data = encode_answer(
                        STREAM_VERB,
                        {
                            "venue": venue.value,
                            "segment": item.segment,
                            "state": item.state,
                            "generation": item.generation,
                            "seq": seq,
                        },
                    )
                elif isinstance(item, ScopedFrame):
                    try:
                        data = encode_answer(
                            STREAM_VERB,
                            {
                                "frame": item.text,
                                "seq": seq,
                                "venue": venue.value,
                                "segment": item.segment,
                                "generation": item.generation,
                            },
                        )
                    except FrameError:
                        data = None
                elif item is not None:
                    try:
                        data = encode_answer(
                            STREAM_VERB, {"frame": item, "seq": seq, "venue": venue.value}
                        )
                    except FrameError:
                        data = None  # over the reply cap: core learns of it as a gap
                if data is None:
                    data = encode_answer(STREAM_VERB, {"gap": venue.value, "seq": seq})
                self._write(data)

    def _send(self, payload: Mapping[str, object]) -> None:
        self._write(encode_answer(STREAM_VERB, payload))

    def _write(self, data: bytes) -> None:
        self._lease.send(data, self._lease.frame_deadline_ms / 1000)
        self._last_out = self._clock.monotonic_ns()


def _drain(bell: socket.socket) -> None:
    try:
        while bell.recv(_DRAIN_BYTES):
            pass
    except OSError:
        return


VerbHandler = Callable[[AcceptedConnection, Mapping[str, object]], Mapping[str, object] | None]


def _serve_requests(
    lease: AcceptedConnection,
    pipeline: GateWrite,
    verbs: Mapping[str, VerbHandler],
    clock: Clock,
    first: wire.WriteRequest | Request,
) -> None:
    """A request connection: gate.write frames and the generic verbs, one after another.

    A verb with no handler, a stream.attach frame or a payload its handler refuses (None)
    closes the connection with no answer."""
    request = first
    while True:
        if isinstance(request, wire.WriteRequest):
            send_reply(lease, pipeline.handle(request, role=lease.role))
        else:
            handler = verbs.get(request.verb)
            answer = None if handler is None else handler(lease, request.payload)
            if answer is None:
                lease.close()
                return
            send_answer(lease, request.verb, answer)
        request = read_any(lease, clock=clock)


def serve_sbox(
    pipeline: GateWrite,
    relay: Relay,
    clock: Clock,
    verbs: Mapping[str, VerbHandler] | None = None,
) -> ConnectionHandler:
    """sbox.sock: by its first frame a connection is a request connection or a stream."""
    table = MappingProxyType(dict(verbs or {}))
    if STREAM_VERB in table:
        raise ValueError("stream.attach is the relay's")

    def handle(lease: AcceptedConnection) -> None:
        try:
            first = read_any(lease, clock=clock)
            if isinstance(first, Request) and (
                first.verb == STREAM_VERB
                or (first.verb == GUARD_VERB and _guard_subscribe(first.payload))
            ):
                _StreamConnection(lease, relay, clock, guard_enabled=GUARD_VERB in table).run(first)
            else:
                _serve_requests(lease, pipeline, table, clock, first)
        except (FrameError, AdmissionError):
            return
        finally:
            if not lease.closed:
                lease.close()

    return handle
