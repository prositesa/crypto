"""Closed E16 note/anchor DATA and chain checks; no I/O or grant authority.

Refusal families stay apart: a caller's note that cannot be recorded raises
ValueError("CONTROL_NOTE_REFUSED") from encode_note/check_payload, while ANY fault of the
stored head or rows (torn or non-JSON bytes, a broken link, a stored note that is not a
closed note) raises SinkFailureError("CONTROL_FALLBACK_CHAIN") from decode. A stored note
is not bounded by the current wall clock: it was bounded when it was written, and a
backward UTC step must not make an intact journal unreadable.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, cast

from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from trader.sys.control.authority import ControlRow

_FORMAT, _ZERO = "control-notes.v1", "0" * 64
_MAX_PAYLOAD_BYTES = 4096
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
_HEAD_KEYS = frozenset({"format", "seq", "head", "end", "device", "inode", "capacity", "pending"})
_ROW_KEYS = frozenset({"seq", "previous", "action", "payload", "actor", "hash"})
_ACTIONS = frozenset(
    {
        "control.lva_void",
        "control.vau_void",
        "control.stop_live",
        "control.user_stop_trip",
        "control.emergency_stop",
        "control.emergency_close_all",
        "control.emergency_cancel_entries",
        "control.emergency_mode",
    }
)


def initial(device: int, inode: int, capacity: int) -> dict[str, object]:
    return {
        "format": _FORMAT,
        "seq": 0,
        "head": _ZERO,
        "end": 0,
        "device": device,
        "inode": inode,
        "capacity": capacity,
        "pending": False,
    }


def _closed_note(action: object, payload: object, actor: object) -> int | None:
    """The note's at_utc_ns when it is a closed note, else None."""
    if (
        type(action) is not str
        or action not in _ACTIONS
        or type(actor) is not str
        or _TOKEN.fullmatch(actor) is None
        or not isinstance(payload, Mapping)
    ):
        return None
    raw = canonical_bytes(dict(payload))
    at = payload.get("at_utc_ns")
    if len(raw) > _MAX_PAYLOAD_BYTES or b'"live_authorized"' in raw or type(at) is not int:
        return None
    return at if at >= 0 else None


def check_payload(action: object, payload: object, actor: object, now: int) -> None:
    at = _closed_note(action, payload, actor)
    if at is None or type(now) is not int or not at <= now:
        # The note caller fences malformed DATA through this fixed ValueError contract.
        raise ValueError("CONTROL_NOTE_REFUSED")


def _stored(data: bytes) -> dict[str, object]:
    try:
        value = loads_strict(data)
    except ValueError:  # CanonicalJsonError: torn, zeroed or non-JSON durable bytes.
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN") from None
    if type(value) is not dict or canonical_bytes(value) + b"\n" != data:
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    return cast("dict[str, object]", value)


def decode(
    raw: bytes,
    data: bytes,
    *,
    device: int,
    inode: int,
    capacity: int,
    now: int,
    previous_head: dict[str, object] | None = None,
) -> tuple[dict[str, object], tuple[ControlRow, ...]]:
    if type(now) is not int or now < 0:
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    head = _stored(raw)
    if (
        set(head) != _HEAD_KEYS
        or any(type(head[key]) is not int for key in ("seq", "end", "device", "inode", "capacity"))
        or head["format"] != _FORMAT
        or head["pending"] is not False
        or (head["device"], head["inode"], head["capacity"]) != (device, inode, capacity)
    ):
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    end = cast("int", head["end"])
    # Count every padding byte in C without allocating a Python-iterated tail.
    if not 0 <= end <= len(data) == capacity or data.count(0, end) != len(data) - end:
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    rows: list[ControlRow] = []
    previous = _ZERO
    for index, line in enumerate(data[:end].splitlines(keepends=True), 1):
        row = _stored(line)
        if set(row) != _ROW_KEYS:
            raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
        body = {key: value for key, value in row.items() if key != "hash"}
        if (
            type(row["seq"]) is not int
            or row["seq"] != index
            or row["previous"] != previous
            or canonical_sha256(body) != row["hash"]
            or _closed_note(row["action"], row["payload"], row["actor"]) is None
        ):
            raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
        rows.append((cast("str", row["action"]), cast("dict[str, object]", row["payload"])))
        previous = row["hash"]
    if (
        head["seq"] != len(rows)
        or head["head"] != previous
        or (previous_head is not None and previous_head != head)
    ):
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    return head, tuple(rows)


def encode_note(
    head: dict[str, object], action: str, payload: Mapping[str, object], actor: str, now: int
) -> tuple[dict[str, object], bytes]:
    check_payload(action, payload, actor, now)
    body = {
        "seq": cast("int", head["seq"]) + 1,
        "previous": head["head"],
        "action": action,
        "payload": dict(payload),
        "actor": actor,
    }
    row = {**body, "hash": canonical_sha256(body)}
    return row, canonical_bytes(row) + b"\n"
