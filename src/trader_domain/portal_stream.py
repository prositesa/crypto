"""The portal's multiplexed stream envelope (P17 PLAN FN2 SSE, FN0 typed SSE adapter); pure L0.

Owner document: .cache/p17-design/PLAN.md FN2 "SSE" and the keys runtime.dash.sse.*, with
AMENDMENT PORTAL-REACT-TS-20261108 (P17/FN0 typed API/SSE adapters with runtime validation; P19
stream ordering and epoch mismatch). The React stream adapter and the later trader_dash stream
endpoint share this contract; this module has no I/O, no host-clock read, no configuration read
and no authority. Every time is an integer millisecond INPUT.

ONE stream per tab carries every subscribed topic. Each frame is strict canonical JSON (the
``data`` of one server-sent event) bounded by ``MAX_FRAME_BYTES``; the event id is
``<epoch>.<seq>`` (``event_id``). ``seq`` rises by exactly one per frame within a connection,
starting at the ``hello`` frame. Kinds:

* ``hello``: the first frame of a connection, on the control topic ``stream``; names the server
  epoch and the subscribed data topics;
* ``snapshot``: the whole current state of one data topic (it replaces what the client holds);
* ``delta``: changed rows of one data topic since the previous frame of that topic;
* ``heartbeat``: liveness on the control topic, no rows;
* ``resync``: the server cannot continue a data topic; the client drops it and waits for its
  ``snapshot``.

Rows reuse ``trader_domain.admin_wire.Row`` (closed scalars; decimals travel as text).

A resume NEVER replays deltas: ``resume_plan`` answers ``SNAPSHOT_THEN_DELTAS`` for a fresh
connection, a resume, an epoch mismatch or a malformed id alike; only its reason differs.
``accept_next`` accepts exactly the next ``seq`` and refuses a duplicate, a regression, a gap and
a second ``hello``. ``coalesce_due``, ``heartbeat_due`` and ``client_dead`` decide at supplied
instants with the rates of a validated ``StreamPolicy``; ``DEFAULT_POLICY`` holds the plan's
values (lists 1 Hz, marks 1 Hz, the book 5 Hz desktop and 2 Hz phone, a heartbeat after 5 s, the
client's "no connection" state after 15 s) because the runtime.dash.sse.* keys are not
registered yet. Boundaries are inclusive: a decision becomes true exactly at its interval.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.admin_wire import MAX_ROWS, Row
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import MAX_FRAME_BYTES, WireError
from trader_domain.portal_view import AgeState, AgeStatus

STREAM_VERSION: Final = 1
MAX_SEQ: Final = 2**63 - 1
MAX_MS: Final = 2**63 - 1
MAX_HZ: Final = 1000
"""A rate above 1000 Hz has no whole-millisecond interval."""
EPOCH_PATTERN: Final = r"^[A-Za-z0-9]{1,32}$"
MAX_EVENT_ID_CHARS: Final = 64
_EPOCH: Final = re.compile(EPOCH_PATTERN)
_EVENT_ID: Final = re.compile(r"^(?P<epoch>[A-Za-z0-9]{1,32})\.(?P<seq>0|[1-9][0-9]{0,18})$")


class StreamTopic(StrEnum):
    """The closed topic set; ``stream`` is the control topic of hello and heartbeat."""

    STREAM = "stream"
    ACCOUNT = "account"
    ORDERS = "orders"
    FILLS = "fills"
    POSITIONS = "positions"
    RISK = "risk"
    NOTIFY = "notify"
    MARKS = "marks"
    BOOK = "book"


DATA_TOPICS: Final = frozenset(StreamTopic) - {StreamTopic.STREAM}


class RateClass(StrEnum):
    """Coalescing class of a data topic (FN2: lists 1 Hz, marks 1 Hz, the book per client)."""

    LIST = "LIST"
    MARK = "MARK"
    BOOK = "BOOK"


TOPIC_RATE_CLASS: Final = MappingProxyType(
    {
        StreamTopic.ACCOUNT: RateClass.LIST,
        StreamTopic.ORDERS: RateClass.LIST,
        StreamTopic.FILLS: RateClass.LIST,
        StreamTopic.POSITIONS: RateClass.LIST,
        StreamTopic.RISK: RateClass.LIST,
        StreamTopic.NOTIFY: RateClass.LIST,
        StreamTopic.MARKS: RateClass.MARK,
        StreamTopic.BOOK: RateClass.BOOK,
    }
)


class ClientKind(StrEnum):
    DESKTOP = "DESKTOP"
    PHONE = "PHONE"


class ResyncReason(StrEnum):
    """Why the server dropped a data topic; the client waits for its snapshot."""

    OVERFLOW = "OVERFLOW"
    SOURCE_RESTARTED = "SOURCE_RESTARTED"
    UNAVAILABLE = "UNAVAILABLE"


_Nat = Annotated[int, Field(strict=True, ge=0, le=MAX_SEQ)]
_Epoch = Annotated[str, StringConstraints(strict=True, pattern=EPOCH_PATTERN)]
_Rows = Annotated[tuple[Row, ...], Field(max_length=MAX_ROWS)]
_ChangedRows = Annotated[tuple[Row, ...], Field(min_length=1, max_length=MAX_ROWS)]


class _StreamWire(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
    )

    @field_validator("v", mode="before", check_fields=False)
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != STREAM_VERSION:
            raise ValueError("version must be native integer one")
        return value


class _Frame(_StreamWire):
    v: Literal[1]
    topic: StreamTopic
    seq: _Nat
    as_of_ms: _Nat


class _ControlFrame(_Frame):
    @model_validator(mode="after")
    def on_the_control_topic(self) -> Self:
        if self.topic is not StreamTopic.STREAM:
            raise ValueError("a control frame travels on the stream topic")
        return self


class _DataFrame(_Frame):
    @model_validator(mode="after")
    def on_a_data_topic(self) -> Self:
        if self.topic not in DATA_TOPICS:
            raise ValueError("a data frame names a data topic")
        return self


def _unique_fields(rows: tuple[Row, ...]) -> None:
    for row in rows:
        names = [name for name, _ in row]
        if len(set(names)) != len(names):
            raise ValueError("duplicate field in a row")


class HelloFrame(_ControlFrame):
    kind: Literal["hello"]
    epoch: _Epoch
    topics: Annotated[tuple[StreamTopic, ...], Field(min_length=1, max_length=len(DATA_TOPICS))]

    @model_validator(mode="after")
    def data_topics_once(self) -> Self:
        if len(set(self.topics)) != len(self.topics) or not set(self.topics) <= DATA_TOPICS:
            raise ValueError("hello names distinct data topics")
        return self


class SnapshotFrame(_DataFrame):
    kind: Literal["snapshot"]
    rows: _Rows

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        _unique_fields(self.rows)
        return self


class DeltaFrame(_DataFrame):
    kind: Literal["delta"]
    rows: _ChangedRows

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        _unique_fields(self.rows)
        return self


class HeartbeatFrame(_ControlFrame):
    kind: Literal["heartbeat"]


class ResyncFrame(_DataFrame):
    kind: Literal["resync"]
    reason: ResyncReason


StreamFrame = HelloFrame | SnapshotFrame | DeltaFrame | HeartbeatFrame | ResyncFrame
_FRAME: Final[TypeAdapter[StreamFrame]] = TypeAdapter(
    Annotated[StreamFrame, Field(discriminator="kind")]
)


def _pack(value: _StreamWire) -> bytes:
    try:
        payload = canonical_bytes(value.model_dump(mode="python"))
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("message cannot be encoded") from None
    if not 0 < len(payload) <= MAX_FRAME_BYTES:
        raise WireError("frame size refused")
    return payload


def encode_frame(value: StreamFrame) -> bytes:
    """The canonical JSON of one frame: the ``data`` of one server-sent event."""
    try:
        return _pack(_FRAME.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid frame") from None


def decode_frame(data: bytes) -> StreamFrame:
    """Refuse oversize, non-canonical, unknown or out-of-contract data; never repair it."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_FRAME_BYTES:
        raise WireError("frame size refused")
    try:
        if canonical_bytes(loads_strict(data)) != data:
            raise WireError("noncanonical frame")
        value = _FRAME.validate_json(data, strict=True)
        if _pack(value) != data:
            raise WireError("noncanonical model fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid frame") from None
    return value


def _natural(value: object, what: str, *, minimum: int = 0, maximum: int = MAX_MS) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{what} must be a native integer in [{minimum}, {maximum}]")
    return value


def _epoch(value: object) -> str:
    if type(value) is not str or _EPOCH.fullmatch(value) is None:
        raise ValueError("server epoch outside its grammar")
    return value


def event_id(epoch: str, seq: int) -> str:
    """The server-sent event id of the frame ``seq`` of server epoch ``epoch``."""
    return f"{_epoch(epoch)}.{_natural(seq, 'seq', maximum=MAX_SEQ)}"


class StreamStart(StrEnum):
    """How a connection starts. One member on purpose: deltas are never replayed."""

    SNAPSHOT_THEN_DELTAS = "SNAPSHOT_THEN_DELTAS"


class ResumeReason(StrEnum):
    FRESH = "FRESH"
    RESUMED = "RESUMED"
    EPOCH_MISMATCH = "EPOCH_MISMATCH"
    AHEAD_OF_SERVER = "AHEAD_OF_SERVER"
    MALFORMED = "MALFORMED"


@dataclass(frozen=True, slots=True)
class ResumePlan:
    start: StreamStart
    reason: ResumeReason
    hello_seq: int
    """The ``seq`` of the new connection's hello: the server's next frame number."""


def resume_plan(last_event_id: str | None, server_epoch: str, current_seq: int) -> ResumePlan:
    """The start of a (re)connection; ``current_seq`` is the last seq the server has sent."""
    epoch = _epoch(server_epoch)
    current = _natural(current_seq, "current_seq", maximum=MAX_SEQ - 1)
    reason = ResumeReason.FRESH
    if last_event_id is not None:
        match = None
        if type(last_event_id) is str and len(last_event_id) <= MAX_EVENT_ID_CHARS:
            match = _EVENT_ID.fullmatch(last_event_id)
        if match is None:
            reason = ResumeReason.MALFORMED
        elif match["epoch"] != epoch:
            reason = ResumeReason.EPOCH_MISMATCH
        elif int(match["seq"]) > current:
            reason = ResumeReason.AHEAD_OF_SERVER
        else:
            reason = ResumeReason.RESUMED
    return ResumePlan(StreamStart.SNAPSHOT_THEN_DELTAS, reason, current + 1)


class SeqDecision(StrEnum):
    ACCEPT = "ACCEPT"
    DUPLICATE = "DUPLICATE"
    OUT_OF_ORDER = "OUT_OF_ORDER"
    GAP = "GAP"
    HELLO_EXPECTED = "HELLO_EXPECTED"
    SECOND_HELLO = "SECOND_HELLO"


def accept_next(prev_seq: int | None, frame: StreamFrame) -> SeqDecision:
    """Order one received frame; ``prev_seq`` is None before the connection's hello.

    Only ACCEPT advances the client; every other answer means reconnect (and so a snapshot)."""
    checked = _FRAME.validate_python(frame, strict=True)
    if prev_seq is None:
        return SeqDecision.ACCEPT if checked.kind == "hello" else SeqDecision.HELLO_EXPECTED
    prev = _natural(prev_seq, "prev_seq", maximum=MAX_SEQ)
    if checked.kind == "hello":
        return SeqDecision.SECOND_HELLO
    if checked.seq == prev:
        return SeqDecision.DUPLICATE
    if checked.seq < prev:
        return SeqDecision.OUT_OF_ORDER
    if checked.seq != prev + 1:
        return SeqDecision.GAP
    return SeqDecision.ACCEPT


@dataclass(frozen=True, slots=True)
class StreamPolicy:
    """Coalescing rates (Hz) and liveness intervals (ms) of the stream, validated."""

    list_hz: int = 1
    mark_hz: int = 1
    book_hz_desktop: int = 5
    book_hz_phone: int = 2
    heartbeat_ms: int = 5_000
    client_dead_ms: int = 15_000

    def __post_init__(self) -> None:
        for what in ("list_hz", "mark_hz", "book_hz_desktop", "book_hz_phone"):
            _natural(getattr(self, what), what, minimum=1, maximum=MAX_HZ)
        _natural(self.heartbeat_ms, "heartbeat_ms", minimum=1)
        _natural(self.client_dead_ms, "client_dead_ms", minimum=1)
        if self.client_dead_ms <= self.heartbeat_ms:
            raise ValueError("client_dead_ms must exceed heartbeat_ms")

    def interval_ms(self, topic: StreamTopic, client_kind: ClientKind) -> int:
        """The minimum spacing of two frames of ``topic``: ceil(1000 / Hz), never faster."""
        if type(topic) is not StreamTopic or topic not in DATA_TOPICS:
            raise ValueError("coalescing applies to a data topic")
        if type(client_kind) is not ClientKind:
            raise ValueError("unknown client kind")
        rate_class = TOPIC_RATE_CLASS[topic]
        if rate_class is RateClass.LIST:
            hz = self.list_hz
        elif rate_class is RateClass.MARK:
            hz = self.mark_hz
        elif client_kind is ClientKind.DESKTOP:
            hz = self.book_hz_desktop
        else:
            hz = self.book_hz_phone
        return -(-1000 // hz)


DEFAULT_POLICY: Final = StreamPolicy()
"""The plan values of FN2 and of the keys runtime.dash.sse.max_hz_desktop (5), max_hz_phone (2),
heartbeat_s (5) and client_dead_s (15); a registered key replaces its default here."""


def _elapsed(since_ms: object, now_ms: object, what: str) -> int:
    since = _natural(since_ms, what)
    now = _natural(now_ms, "now_ms")
    if now < since:
        raise ValueError(f"now_ms precedes {what}")
    return now - since


def coalesce_due(
    topic: StreamTopic,
    client_kind: ClientKind,
    last_sent_ms: int | None,
    now_ms: int,
    policy: StreamPolicy = DEFAULT_POLICY,
) -> bool:
    """True when a pending change of ``topic`` may be sent now (the first one always may)."""
    if type(policy) is not StreamPolicy:
        raise ValueError("policy must be a StreamPolicy")
    interval = policy.interval_ms(topic, client_kind)
    if last_sent_ms is None:
        _natural(now_ms, "now_ms")
        return True
    return _elapsed(last_sent_ms, now_ms, "last_sent_ms") >= interval


def heartbeat_due(last_sent_ms: int, now_ms: int, policy: StreamPolicy = DEFAULT_POLICY) -> bool:
    """True when the server owes a heartbeat: no frame of any kind for ``heartbeat_ms``."""
    if type(policy) is not StreamPolicy:
        raise ValueError("policy must be a StreamPolicy")
    return _elapsed(last_sent_ms, now_ms, "last_sent_ms") >= policy.heartbeat_ms


def client_dead(last_received_ms: int, now_ms: int, policy: StreamPolicy = DEFAULT_POLICY) -> bool:
    """True when the client shows "no connection" and greys every figure: no frame received for
    ``client_dead_ms`` (the freshness contract of ``portal_view.AgeState``)."""
    if type(policy) is not StreamPolicy:
        raise ValueError("policy must be a StreamPolicy")
    _elapsed(last_received_ms, now_ms, "last_received_ms")
    age = AgeState.of(last_received_ms, now_ms, policy.client_dead_ms)
    return age.status is AgeStatus.STALE
