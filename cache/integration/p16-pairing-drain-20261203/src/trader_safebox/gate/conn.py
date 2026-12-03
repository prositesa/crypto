"""Bounded raw framing of the gate.write v1 ABI and its replies; decoded values are DATA.

SI5 adds the reply frame (a 4-byte big-endian length and the canonical outer object
{"payload":<GateOutcome>,"v":1,"verb":"gate.write"}, at most ``REPLY_CAP_BYTES``) and the
generic v1 request frame of the private root.sock (si-design 4.4). Neither grants authority:
the peer is the kernel's, checked at accept (admission.py), and every verb is checked against
that peer's matrix row before any handler runs.
"""

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, cast

from trader_safebox import wire
from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.vault.clock import Clock

_MAX_FRAME_BYTES = 65_536
REPLY_CAP_BYTES: Final = 65_536
"""The reply frame cap of this producer (E7/SI5 ABI v1: the cap comes from the trusted producer
profile; equal to the Core client's allocation guard, so no reply it would refuse is ever sent)."""
SPARES_PER_WRITE_HOST: Final = 2
"""The frozen spare count per write host (4.4 "The sender", PLAT-12): one GENERAL and one
PROTECT pre-opened connection that never carried a request (gate/senders.py)."""
_PREFIX_BYTES: Final = 4
_ROOT_IMPORT_DESCRIPTORS: Final = 3
_ROOT_IMPORT_VERB: Final = "vault.import_legacy"
_ROOT_INIT_VERB: Final = "init"
_ROOT_DESCRIPTOR_VERBS: Final = frozenset(
    {_ROOT_IMPORT_VERB, _ROOT_INIT_VERB, "release.export", "charter.confirm"}
)
_ROOT_DESCRIPTOR_OPERATIONS: Final = frozenset({("vault", "tls.initialize")})
"""The only root.sock verbs whose first frame may carry exactly three read-only metadata FDs
(the ciphertext import and the SI9 explicit init, supplement 1c5aa56b C2/C5)."""
_WRITE_PREFIX: Final = b'{"payload":'
_WRITE_SUFFIX: Final = b',"v":1,"verb":"gate.write"}'
_VERB_TEXT: Final = re.compile(r"[a-z][a-z0-9_]{0,31}(?:\.[a-z][a-z0-9_]{0,31}){0,3}", re.ASCII)


class FrameError(ValueError):
    """A constant framing refusal, never a remote GateOutcome or delivery claim."""


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise FrameError("invalid gate.write frame")
        result[name] = value
    return result


def _non_integer(_text: str) -> object:
    raise FrameError("invalid gate.write frame")


def decode_write(data: bytes) -> wire.WriteRequest:
    """Decode DATA only; this function grants no peer, Guard or signing authority."""
    if type(data) is not bytes or not 0 < len(data) <= _MAX_FRAME_BYTES:
        raise FrameError("invalid gate.write frame")
    try:
        value = _decode(data)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise FrameError("invalid gate.write frame") from None
    else:
        return value


def _decode(data: bytes) -> wire.WriteRequest:
    """The canonical frame is exactly ``_WRITE_PREFIX`` + the canonical WriteRequest +
    ``_WRITE_SUFFIX`` (sorted keys, v 1, verb gate.write). ``wire.decode`` refuses any middle
    that is not the canonical bytes of one WriteRequest, so the frame is checked whole with one
    strict parse and one encode (SI5 on the router: a second parse of the outer object and a
    second encode of the payload cost about 0.3 ms of a 2.2 ms write)."""
    if (
        len(data) <= len(_WRITE_PREFIX) + len(_WRITE_SUFFIX)
        or not data.startswith(_WRITE_PREFIX)
        or not data.endswith(_WRITE_SUFFIX)
    ):
        raise FrameError("invalid gate.write frame")
    return wire.decode(wire.WriteRequest, data[len(_WRITE_PREFIX) : -len(_WRITE_SUFFIX)])


def _now(clock: Clock) -> int:
    value = clock.monotonic_ns()
    if type(value) is not int or value < 0:
        raise FrameError("invalid frame clock")
    return value


def read_write(connection: AcceptedConnection, *, clock: Clock) -> wire.WriteRequest:
    """Receive one frame without prefetch; any failure closes/releases its lease.

    The first byte may wait only for the matrix's idle limit. Its receipt starts
    one absolute deadline shared by the remaining prefix and the complete body.
    Exact recv lengths preserve the next frame in the kernel receive queue.
    """
    if type(connection) is not AcceptedConnection:
        raise AdmissionError("native admitted connection required")
    try:
        value = _read_frame(connection, clock)
    except OSError:
        connection.close()
        raise FrameError("frame read failed") from None
    except BaseException:
        connection.close()
        raise
    else:
        return value


def _read_frame(connection: AcceptedConnection, clock: Clock) -> wire.WriteRequest:
    connection.require_verb("gate.write")
    return decode_write(_read_body(connection, clock))


def _read_body(connection: AcceptedConnection, clock: Clock) -> bytes:
    first = connection.receive(1, connection.idle_close_s)
    if not first:
        raise FrameError("incomplete frame")
    started = previous = _now(clock)
    deadline = started + connection.frame_deadline_ms * 1_000_000
    if connection._tracks_frame:  # noqa: SLF001 -- Only the existing attest owner consumes frame metadata.
        connection._begin_frame(clock, started, deadline)  # noqa: SLF001 -- The actual received frame owns this deadline.

    def exact(count: int) -> bytes:
        nonlocal previous
        result = bytearray()
        while len(result) < count:
            now = _now(clock)
            if now < previous or now >= deadline:
                raise FrameError("frame deadline exceeded")
            previous = now
            chunk = connection.receive(count - len(result), (deadline - now) / 1_000_000_000)
            finished = _now(clock)
            if finished < previous or finished >= deadline:
                raise FrameError("frame deadline exceeded")
            previous = finished
            if connection._tracks_frame:  # noqa: SLF001 -- Only the existing attest owner consumes frame metadata.
                connection._frame_progress(finished)  # noqa: SLF001 -- Preserve the actual frame's latest observed clock.
            if not chunk:
                raise FrameError("incomplete frame")
            result.extend(chunk)
        return bytes(result)

    length = int.from_bytes(first + exact(_PREFIX_BYTES - 1), "big")
    if not 0 < length <= connection.max_frame_bytes == _MAX_FRAME_BYTES:
        raise FrameError("frame length refused")
    return exact(length)


# ---------------------------------------------------------------------------------------------
# Replies
# ---------------------------------------------------------------------------------------------


def _framed(body: bytes) -> bytes:
    if not 0 < len(body) <= REPLY_CAP_BYTES:
        raise FrameError("reply over the cap")
    return len(body).to_bytes(_PREFIX_BYTES, "big") + body


def encode_reply(outcome: wire.GateOutcome) -> bytes:
    """The framed canonical gate.write v1 reply; over the cap it is never sent (FrameError).

    A reply that is not sent leaves Core's delivery UNKNOWN (ABI v1), which it reconciles by
    write.status from the journal; no smaller or different outcome is ever invented here.
    """
    if type(outcome) is not wire.GateOutcome:
        raise FrameError("invalid gate.write reply")
    return _framed(b'{"payload":' + wire.encode(outcome) + b',"v":1,"verb":"gate.write"}')


def send_reply(connection: AcceptedConnection, outcome: wire.GateOutcome) -> None:
    """Send one reply within the frame deadline; any failure closes the lease."""
    try:
        data = encode_reply(outcome)
        connection.send(data, connection.frame_deadline_ms / 1000)
    except OSError:
        connection.close()
        raise FrameError("reply send failed") from None
    except BaseException:
        connection.close()
        raise


# ---------------------------------------------------------------------------------------------
# The generic v1 request of the private sockets (root.sock)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Request:
    """One decoded request: its verb and its payload object, both DATA."""

    verb: str
    payload: Mapping[str, object]


def _canonical(value: object) -> bytes:
    text = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )
    return text.encode("ascii")


def decode_request(data: bytes) -> Request:
    """Decode the canonical outer {"payload":{...},"v":1,"verb":<verb>}; DATA only."""
    if type(data) is not bytes or not 0 < len(data) <= _MAX_FRAME_BYTES:
        raise FrameError("invalid request frame")
    try:
        outer: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_non_integer,
            parse_constant=_non_integer,
        )
        canonical = _canonical(outer)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise FrameError("invalid request frame") from None
    if (
        canonical != data
        or not isinstance(outer, dict)
        or set(outer) != {"v", "verb", "payload"}
        or type(outer["v"]) is not int
        or outer["v"] != 1
        or type(outer["verb"]) is not str
        or _VERB_TEXT.fullmatch(outer["verb"]) is None
        or not isinstance(outer["payload"], dict)
    ):
        raise FrameError("invalid request frame")
    return Request(outer["verb"], cast("dict[str, object]", outer["payload"]))


def read_request(connection: AcceptedConnection, *, clock: Clock) -> Request:
    """Receive one generic frame; the verb must be in the kernel peer's matrix row."""
    if type(connection) is not AcceptedConnection:
        raise AdmissionError("native admitted connection required")
    try:
        request = decode_request(_read_body(connection, clock))
        connection.require_verb(request.verb)
    except OSError:
        connection.close()
        raise FrameError("frame read failed") from None
    except BaseException:
        connection.close()
        raise
    else:
        return request


def read_any(connection: AcceptedConnection, *, clock: Clock) -> wire.WriteRequest | Request:
    """One frame of sbox.sock: a gate.write (the strict ABI v1 decode) or a generic v1 request.

    The verb must be in the kernel peer's matrix row either way. A canonical gate.write frame
    always ends with ``_WRITE_SUFFIX`` (sorted keys); a generic frame naming gate.write in any
    other form is refused.
    """
    if type(connection) is not AcceptedConnection:
        raise AdmissionError("native admitted connection required")
    try:
        value = _decode_any(connection, _read_body(connection, clock))
    except OSError:
        connection.close()
        raise FrameError("frame read failed") from None
    except BaseException:
        connection.close()
        raise
    else:
        return value


def _decode_any(connection: AcceptedConnection, body: bytes) -> wire.WriteRequest | Request:
    if body.endswith(_WRITE_SUFFIX):
        connection.require_verb("gate.write")
        return decode_write(body)
    request = decode_request(body)
    if request.verb == "gate.write":
        raise FrameError("invalid gate.write frame")
    connection.require_verb(request.verb)
    return request


def encode_answer(verb: str, payload: Mapping[str, object]) -> bytes:
    """The framed canonical answer of a generic request (same outer shape, at most the cap)."""
    try:
        body = _canonical({"payload": dict(payload), "v": 1, "verb": verb})
    except (ValueError, TypeError, RecursionError):
        raise FrameError("invalid answer") from None
    return _framed(body)


def send_answer(connection: AcceptedConnection, verb: str, payload: Mapping[str, object]) -> None:
    """Send one generic answer within the frame deadline; any failure closes the lease."""
    try:
        connection.send(encode_answer(verb, payload), connection.frame_deadline_ms / 1000)
    except OSError:
        connection.close()
        raise FrameError("answer send failed") from None
    except BaseException:
        connection.close()
        raise


def close_import_descriptors(descriptors: tuple[int, ...]) -> None:
    """Close only descriptors received and owned by this one native frame."""
    first: OSError | None = None
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except OSError as error:
            if first is None:
                first = error
    if first is not None:
        raise FrameError("root import descriptor cleanup failed") from None


class _ImportFrameReader:
    """First-frame descriptor custody and the existing single frame deadline."""

    def __init__(
        self,
        connection: AcceptedConnection,
        clock: Clock,
        descriptor_verbs: frozenset[str] = frozenset({_ROOT_IMPORT_VERB}),
        *,
        descriptor_operations: frozenset[tuple[str, str]] = frozenset(),
    ) -> None:
        if (
            type(descriptor_verbs) is not frozenset
            or not descriptor_verbs <= _ROOT_DESCRIPTOR_VERBS
            or type(descriptor_operations) is not frozenset
            or not descriptor_operations <= _ROOT_DESCRIPTOR_OPERATIONS
        ):
            raise FrameError("root descriptor verbs refused")
        self.connection = connection
        self.clock = clock
        self.descriptor_verbs = descriptor_verbs
        self.descriptor_operations = descriptor_operations
        self.descriptors: tuple[int, ...] = ()
        self.previous = self.deadline = 0

    def exact(self, count: int) -> bytes:
        result = bytearray()
        while len(result) < count:
            now = _now(self.clock)
            if now < self.previous or now >= self.deadline:
                raise FrameError("frame deadline exceeded")
            self.previous = now
            chunk, late = self.connection.receive_import_piece(
                count - len(result), (self.deadline - now) / 1_000_000_000
            )
            if late:
                close_import_descriptors(late)
                raise FrameError("late root import control")
            finished = _now(self.clock)
            if finished < self.previous or finished >= self.deadline:
                raise FrameError("frame deadline exceeded")
            self.previous = finished
            if not chunk:
                raise FrameError("incomplete frame")
            result.extend(chunk)
        return bytes(result)

    def request(self) -> Request:
        first, self.descriptors = self.connection.receive_import_piece(
            1, self.connection.idle_close_s
        )
        if not first:
            raise FrameError("incomplete frame")
        self.previous = _now(self.clock)
        self.deadline = self.previous + self.connection.frame_deadline_ms * 1_000_000
        size = int.from_bytes(first + self.exact(_PREFIX_BYTES - 1), "big")
        if not 0 < size <= self.connection.max_frame_bytes == _MAX_FRAME_BYTES:
            raise FrameError("frame length refused")
        request = decode_request(self.exact(size))
        self.connection.require_verb(request.verb)
        if request.verb == _ROOT_IMPORT_VERB and request.verb in self.descriptor_verbs:
            if len(self.descriptors) != _ROOT_IMPORT_DESCRIPTORS:
                raise FrameError("root import needs three descriptors")
        elif request.verb == _ROOT_INIT_VERB and request.verb in self.descriptor_verbs:
            if len(self.descriptors) != _ROOT_IMPORT_DESCRIPTORS:
                raise FrameError("root init needs three descriptors")
        elif (
            request.verb in {"release.export", "charter.confirm"}
            and request.verb in self.descriptor_verbs
        ):
            if len(self.descriptors) != _ROOT_IMPORT_DESCRIPTORS:
                raise FrameError("root export needs three descriptors")
        elif (
            request.verb == "vault"
            and request.payload.get("operation") == "tls.initialize"
            and ("vault", "tls.initialize") in self.descriptor_operations
        ):
            if len(self.descriptors) != _ROOT_IMPORT_DESCRIPTORS:
                raise FrameError("root TLS needs three descriptors")
        elif self.descriptors:
            raise FrameError("root import control verb refused")
        return request


def read_import_request(
    connection: AcceptedConnection,
    *,
    clock: Clock,
    descriptor_verbs: frozenset[str] = frozenset({_ROOT_IMPORT_VERB}),
    descriptor_operations: frozenset[tuple[str, str]] = frozenset(),
) -> tuple[Request, tuple[int, ...]]:
    """Native root maintenance frame; rights only on its first byte, before effects.

    ``descriptor_verbs`` names the composed owners' verbs (import, init) whose first frame must
    carry exactly three descriptors; any other verb carrying one is refused, as before.
    """
    if type(connection) is not AcceptedConnection:
        raise AdmissionError("native admitted connection required")
    reader = _ImportFrameReader(
        connection, clock, descriptor_verbs, descriptor_operations=descriptor_operations
    )
    try:
        request = reader.request()
    except BaseException:
        try:
            close_import_descriptors(reader.descriptors)
        finally:
            connection.close()
        raise
    return request, reader.descriptors
