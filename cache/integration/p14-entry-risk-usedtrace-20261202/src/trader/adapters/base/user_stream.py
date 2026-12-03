"""P5 E9 / MV19: one venue's private user stream, consumed through the SafeBox relay.

Owner documents: .cache/p5-design/PLAN.md E9 (STREAM_DUP/REORDER; the buffer ordering), 7.2 L-F
    (a stream gap: venue STALE, FULL run; the private stream is opened and BUFFERED before the REST
    reads), L-G (expiry: reconnect, FULL), AMENDMENT 5 section 2 ("User streams": sbox opens,
    authenticates and keeps every private stream; core reads its inbound frames through
    stream.attach and holds no key); .cache/mv-design/PLAN.md MV19 ("Both: buffer events, then the
    start-sequence REST reads (the E9 rule); normalise to UserEvent"; "Bybit duplicate Filled
    messages are deduped by execId"; M19-1, M19-2) and its SafeBox amendment ("MV19 private streams
    go through the sbox relay").

This is the venue-neutral half of E9's BinanceUserStream, unchanged in behaviour for Binance: the
venue adapters (binance, bybit, okx ``user_stream``) supply only the pure frame decoder. What core
does here, for every venue:

* connection: core holds ONE stream connection for every venue (``sbox_verbs.StreamHub``,
  PC2-21); a stream is one consumer of its venue's subscription. The hub sends the only frames
  core ever sends on it (``stream.attach {"venue": ...}``) and judges silence;
* gap: a GAP, a lost connection or silence emits ``StreamState(connected=False)``, starts a new
  epoch and BUFFERS every later event until the consumer has run its FULL reconciliation and
  calls ``release(epoch)``; the buffer then drains in arrival order before any later event. A
  frame that cannot be decoded is treated as a gap (fail closed: never guessed);
* dedupe: a frame whose exact text was delivered within the last ``DEDUPE_WINDOW`` frames (the
  overlap of two sessions) is dropped; a venue that names a fill identity (Bybit execId, OKX
  tradeId) also drops a second fill with the same identity, even inside a different frame. A
  fill dropped from the buffer by a gap was never delivered, so its identity is forgotten (a
  replay after the reconnect is delivered). Frames are never reordered or filtered by time.
"""

from collections import deque
from collections.abc import AsyncGenerator, AsyncIterator, Iterable
from contextlib import aclosing
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from types import MappingProxyType
from typing import Final

from trader.adapters.base.sbox_verbs import (
    HubSignal,
    HubSubscription,
    LinkEnd,
    StreamHub,
    StreamItem,
    StreamItemKind,
)
from trader_domain.clock import Clock
from trader_domain.user_events import (
    EventStamp,
    OrderEvent,
    StreamState,
    StreamStateCause,
    UserEvent,
)
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

__all__ = (
    "BUFFER_CAP",
    "DEDUPE_WINDOW",
    "DecodedKind",
    "FrameVerdict",
    "RelayedUserStream",
    "StreamCounters",
    "fill_identity",
)

DEDUPE_WINDOW: Final = 4_096
BUFFER_CAP: Final = 10_000
"""Events held while a FULL run is pending; beyond it the buffer is dropped as a new gap."""


class DecodedKind(StrEnum):
    EVENT = "EVENT"
    OTHER_SEGMENT = "OTHER_SEGMENT"
    IGNORED = "IGNORED"
    UNATTRIBUTED = "UNATTRIBUTED"
    MALFORMED = "MALFORMED"


@dataclass(frozen=True, slots=True)
class FrameVerdict:
    """What one relayed frame is: ``EVENT`` (zero or more events, in the frame's row order, and
    ``skipped`` rows of another segment or outside the listing), ``OTHER_SEGMENT`` or ``IGNORED``
    (usable, nothing to deliver), or ``UNATTRIBUTED``/``MALFORMED`` (a gap)."""

    kind: DecodedKind
    events: tuple[UserEvent, ...] = ()
    reason: str | None = None
    skipped: int = 0

    @property
    def usable(self) -> bool:
        return self.kind in _USABLE


_USABLE: Final = frozenset({DecodedKind.EVENT, DecodedKind.OTHER_SEGMENT, DecodedKind.IGNORED})


def fill_identity(event: UserEvent) -> bytes | None:
    """The identity of a fill (its instrument and the venue's trade id), else None."""
    if not isinstance(event, OrderEvent) or event.trade_id is None:
        return None
    text = f"{event.key.segment.value}\x00{event.key.symbol}\x00{event.trade_id}"
    return sha256(text.encode("utf-8", "surrogatepass")).digest()


@dataclass(frozen=True, slots=True)
class StreamCounters:
    frames: int
    duplicates: int
    other_segment: int
    ignored: int
    refused: int
    gaps: int


_CAUSES: Final = MappingProxyType(
    {LinkEnd.DISCONNECTED: StreamStateCause.DISCONNECTED, LinkEnd.SILENCE: StreamStateCause.SILENCE}
)

type _Lifetime = tuple[object | None, int, int]  # subscription identity, enqueue revision, epoch
type _Delivery = tuple[UserEvent, _Lifetime]
type _Accepted = tuple[UserEvent, bytes | None, _Lifetime]


class RelayedUserStream:
    """VenueEvents of one listing segment, a consumer of the service's one ``StreamHub``
    connection (sbox's stream.attach relay; core holds no key). Subclasses decode frames."""

    dedupe_fills: bool = False
    """True where the venue documents repeated fill messages (Bybit execId, OKX tradeId)."""

    def __init__(self, scope: VenueScope, *, hub: StreamHub, clock: Clock, venue: VenueId) -> None:
        if type(scope) is not VenueScope or scope.venue_id is not venue:
            raise TypeError("a user stream needs a native VenueScope of its own venue")
        if not isinstance(hub, StreamHub):
            raise TypeError("a user stream consumes the service's StreamHub")
        self._scope = scope
        self._venue = venue
        self._hub = hub
        self._clock = clock
        self._epoch = 0
        self._held = True
        self._session_required = False
        self._session_connected = False
        self._buffer: deque[_Accepted] = deque()
        self._seen: deque[bytes] = deque()
        self._seen_set: set[bytes] = set()
        self._fills: dict[bytes, None] = {}
        self._closed = False
        self._subscription: HubSubscription | None = None
        self._delivery: _Lifetime | None = None
        self._counts = dict.fromkeys(
            ("frames", "duplicates", "other_segment", "ignored", "refused", "gaps"), 0
        )

    def decode(self, text: str, *, received_mono_ns: int, received_utc_ns: int) -> FrameVerdict:
        """One relayed frame of this venue; pure. Subclasses implement it."""
        raise NotImplementedError

    def decode_scoped(
        self, text: str, *, received_mono_ns: int, received_utc_ns: int
    ) -> FrameVerdict:
        """Decode an original frame whose session scope was validated by the hub."""
        return self.decode(text, received_mono_ns=received_mono_ns, received_utc_ns=received_utc_ns)

    @property
    def scope(self) -> VenueScope:
        return self._scope

    @property
    def epoch(self) -> int:
        """The current gap epoch; events after its start wait for ``release(epoch)``."""
        return self._epoch

    @property
    def counters(self) -> StreamCounters:
        return StreamCounters(**self._counts)

    def release(self, epoch: int) -> bool:
        """The consumer's FULL run for ``epoch`` completed: buffered events may flow (in order).

        A release of an older epoch does nothing (a newer gap needs its own FULL run)."""
        if type(epoch) is not int or epoch != self._epoch:
            return False
        if self._session_required and (
            not self._session_connected or not self.delivery_current(self._delivery)
        ):
            return False
        self._held = False
        if self._subscription is not None:
            self._subscription.wake()
        return True

    def close(self) -> None:
        self._closed = True
        if self._subscription is not None:
            self._subscription.wake()

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def delivery_token(self) -> object | None:
        """Opaque delivery lifetime metadata, never permission or exchange authority."""
        return self._delivery

    def delivery_current(self, token: object | None) -> bool:
        sub, held = self._subscription, self._delivery
        return (
            token is not None
            and token is held
            and held is not None
            and sub is not None
            and not self._closed
            and not self._hub.closed
            and not sub.closed
            and held == (sub.lifetime, sub.revision, self._epoch)
        )

    def _tag(self, event: UserEvent) -> _Delivery:
        sub = self._subscription
        token = (
            (None, 0, self._epoch)
            if sub is None
            else (sub.lifetime, sub.dequeued_revision, self._epoch)
        )
        return event, token

    def _deliver(self, tagged: _Delivery) -> UserEvent:
        event, self._delivery = tagged
        return event

    def _state(self, *, connected: bool, cause: StreamStateCause) -> StreamState:
        return StreamState(
            kind="STREAM_STATE",
            stamp=EventStamp(
                scope=self._scope,
                received_mono_ns=self._clock.monotonic_ns(),
                received_utc_ns=self._clock.now_utc_ns(),
                event_time_ms=None,
                transaction_time_ms=None,
            ),
            connected=connected,
            cause=cause,
            fault_reason=None,
            close_info=None,
        )

    def _new_epoch(self) -> None:
        """Buffering starts: every later event waits for ``release`` of this new epoch. The
        dropped buffer was never delivered, so its fill identities are forgotten."""
        self._epoch += 1
        self._held = True
        self._forget(identity for _, identity, _ in self._buffer)
        self._buffer.clear()

    def _duplicate(self, text: str) -> bool:
        digest = sha256(text.encode("utf-8", "surrogatepass")).digest()
        if digest in self._seen_set:
            return True
        self._seen.append(digest)
        self._seen_set.add(digest)
        if len(self._seen) > DEDUPE_WINDOW:
            self._seen_set.discard(self._seen.popleft())
        return False

    def _remember(self, accepted: Iterable[_Accepted]) -> None:
        for _, identity, _ in accepted:
            if identity is not None:
                self._fills[identity] = None
        while len(self._fills) > DEDUPE_WINDOW:
            del self._fills[next(iter(self._fills))]

    def _forget(self, identities: Iterable[bytes | None]) -> None:
        for identity in identities:
            if identity is not None:
                self._fills.pop(identity, None)

    def _drain(self) -> list[_Delivery]:
        """The released buffer, in arrival order (nothing while held)."""
        if self._held or not self._buffer:
            return []
        items = [(event, token) for event, _, token in self._buffer]
        self._buffer.clear()
        return items

    async def events(self) -> AsyncIterator[UserEvent]:
        """Every event of this segment, and a StreamState at each open and each break.

        Protocol for the consumer (L-F, L-G): ``connected=False`` makes the venue STALE;
        ``connected=True`` (OPENED) means buffering has started, so the FULL run may begin; after
        it completes, ``release(stream.epoch)`` read at that OPENED lets the buffered events flow,
        in arrival order, before any later one. The hub receives, pings and judges silence in its
        own tasks, so they continue while the consumer is busy with its FULL run. Never ends until
        ``close``; a lost connection is reopened by the hub after its next reconnect pause."""
        async with aclosing(self._events(session=False)) as events:
            async for event in events:
                yield event

    async def session_events(self) -> AsyncIterator[UserEvent]:
        """Events gated by this scope's actual private-session liveness."""
        async with aclosing(self._events(session=True)) as events:
            async for event in events:
                yield event

    async def _events(self, *, session: bool) -> AsyncGenerator[UserEvent]:
        self._session_required = session
        subscription = (
            self._hub.subscribe_session(self._venue, self._scope.segment)
            if session
            else self._hub.subscribe(self._venue)
        )
        self._subscription = subscription
        self._hub.start()
        try:
            while not self._closed:
                for tagged in self._drain():
                    yield self._deliver(tagged)
                got = await subscription.get()
                if got is None:
                    continue  # a release or a close: drain at the top, or end
                for tagged in self._on_item(got):
                    yield self._deliver(tagged)
        finally:
            self._subscription = None
            subscription.close()

    def _on_signal(self, signal: HubSignal) -> tuple[_Delivery, ...]:
        """The connection opened (a new epoch buffers) or was lost (the venue goes STALE)."""
        released = self._drain()
        if self._session_required:
            self._session_connected = signal.opened
        if signal.opened:
            self._new_epoch()
            return (
                *released,
                self._tag(self._state(connected=True, cause=StreamStateCause.OPENED)),
            )
        self._counts["gaps"] += 1
        self._held = True
        cause = _CAUSES.get(signal.end or LinkEnd.DISCONNECTED, StreamStateCause.DISCONNECTED)
        return (*released, self._tag(self._state(connected=False, cause=cause)))

    def _on_item(self, item: StreamItem | HubSignal) -> tuple[_Delivery, ...]:  # noqa: PLR0911 -- Each stream state has a distinct outcome.
        """What one hub item delivers now. A released buffer always goes first: an item taken
        from the queue before the wake that ``release`` queued must not overtake it."""
        if isinstance(item, HubSignal):
            return self._on_signal(item)
        if item.kind is StreamItemKind.GAP:
            return self._inline_gap()
        if item.kind is not StreamItemKind.FRAME or item.text is None:
            return ()  # the hub keeps PING, PONG and ATTACHED for itself
        if self._session_required and item.segment is not self._scope.segment:
            return self._inline_gap(request_snapshot=True)
        usable, accepted = self._frame(item.text, scoped=self._session_required)
        if not usable or (
            accepted and self._held and len(self._buffer) + len(accepted) > BUFFER_CAP
        ):
            return self._inline_gap(request_snapshot=True)
        self._remember(accepted)
        if self._held or not accepted:
            self._buffer.extend(accepted if self._held else ())
            return ()
        return (*self._drain(), *((event, token) for event, _, token in accepted))

    def _inline_gap(self, *, request_snapshot: bool = False) -> tuple[_Delivery, ...]:
        """A relay GAP (sbox's session ended, the key expired or rotated, or the stream is live
        again: sbox gaps once more after the venue acknowledged every resubscribe, so the last
        FULL run starts with the stream buffering) or a frame that cannot be used: the
        subscription stays, the venue goes STALE and a new epoch buffers. Events released
        before the gap are delivered first."""
        released = self._drain()
        self._counts["gaps"] += 1
        lost = self._state(connected=False, cause=StreamStateCause.DISCONNECTED)
        self._new_epoch()
        if self._subscription is not None and self._subscription.segment is not None:
            # A GAP is not proof that the original private session has reopened.
            self._session_connected = False
            if request_snapshot:
                self._subscription.request_session()
            return (*released, self._tag(lost))
        return (
            *released,
            self._tag(lost),
            self._tag(self._state(connected=True, cause=StreamStateCause.OPENED)),
        )

    def _fresh(self, events: tuple[UserEvent, ...]) -> list[_Accepted]:
        """The events of one frame without a fill already accepted (STREAM_DUP)."""
        fresh: list[_Accepted] = []
        taken: set[bytes] = set()
        for event in events:
            identity = fill_identity(event) if self.dedupe_fills else None
            if identity is not None and (identity in self._fills or identity in taken):
                self._counts["duplicates"] += 1
                continue
            if identity is not None:
                taken.add(identity)
            _, token = self._tag(event)
            fresh.append((event, identity, token))
        return fresh

    def _frame(self, text: str, *, scoped: bool = False) -> tuple[bool, list[_Accepted]]:
        """(usable, accepted events): an unusable frame is a gap, never a guess."""
        self._counts["frames"] += 1
        if self._duplicate(text):
            self._counts["duplicates"] += 1
            return True, []
        decoder = self.decode_scoped if scoped else self.decode
        verdict = decoder(
            text,
            received_mono_ns=self._clock.monotonic_ns(),
            received_utc_ns=self._clock.now_utc_ns(),
        )
        self._counts["other_segment"] += verdict.skipped
        if verdict.kind is DecodedKind.EVENT:
            return True, self._fresh(verdict.events)
        if verdict.kind is DecodedKind.OTHER_SEGMENT:
            self._counts["other_segment"] += 1
            return True, []
        if verdict.kind is DecodedKind.IGNORED:
            self._counts["ignored"] += 1
            return True, []
        self._counts["refused"] += 1
        return False, []
