"""Bounded raw framing of the existing gate.write v1 ABI; decoded values are DATA."""

import json

from trader_safebox import wire
from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.vault.clock import Clock

_MAX_FRAME_BYTES = 65_536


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
    outer: object = json.loads(
        data.decode("utf-8"),
        object_pairs_hook=_pairs,
        parse_float=_non_integer,
        parse_constant=_non_integer,
    )
    if (
        not isinstance(outer, dict)
        or set(outer) != {"v", "verb", "payload"}
        or type(outer["v"]) is not int
        or outer["v"] != 1
        or outer["verb"] != "gate.write"
    ):
        raise FrameError("invalid gate.write frame")
    payload = json.dumps(outer["payload"], sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    value = wire.decode(wire.WriteRequest, payload)
    canonical = b'{"payload":' + wire.encode(value) + b',"v":1,"verb":"gate.write"}'
    if canonical != data:
        raise FrameError("invalid gate.write frame")
    return value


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
    first = connection.receive(1, connection.idle_close_s)
    if not first:
        raise FrameError("incomplete frame")
    started = previous = _now(clock)
    deadline = started + connection.frame_deadline_ms * 1_000_000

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
            if not chunk:
                raise FrameError("incomplete frame")
            result.extend(chunk)
        return bytes(result)

    length = int.from_bytes(first + exact(3), "big")
    if not 0 < length <= connection.max_frame_bytes == _MAX_FRAME_BYTES:
        raise FrameError("frame length refused")
    return decode_write(exact(length))
