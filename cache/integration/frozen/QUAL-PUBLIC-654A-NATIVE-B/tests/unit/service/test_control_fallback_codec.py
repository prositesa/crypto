"""Closed note/chain DATA controls; no filesystem, UID, approval or native claim.

Each damaged-chain case below breaks ONE stored fact. The head and padding cases trip exactly one
check of decode, so deleting that check makes its case decode and fail here. Since the
decode-once change (TRAIN7C) a row's previous, seq and hash are also re-checked by the canonical
tail and hash body rebuilt from the expected values, so the row cases (previous, row-bool-seq,
row-noncanonical) can trip more than one check; each row check alone is pinned by the direct
_stored_note cases in test_control_fallback_decode_once.py.
"""

from __future__ import annotations

from typing import cast

import pytest

from trader.sys.service.control_fallback_codec import decode, encode_note, initial
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.exec_journal import SinkFailureError

CAPACITY = 4096
CHAIN = r"^CONTROL_FALLBACK_CHAIN$"


def encoded() -> tuple[bytes, bytes]:
    head = initial(5, 6, CAPACITY)  # Explicit codec DATA, never observed native identity.
    row, raw = encode_note(head, "control.stop_live", {"at_utc_ns": 7}, "HUMAN", 8)
    head = {**head, "seq": 1, "head": row["hash"], "end": len(raw)}
    return canonical_bytes(head) + b"\n", raw + bytes(CAPACITY - len(raw))


def test_exact_closed_chain_roundtrip_and_detached_payload() -> None:
    head, data = encoded()
    value, rows = decode(head, data, device=5, inode=6, capacity=CAPACITY, now=8)
    assert rows == (("control.stop_live", {"at_utc_ns": 7}),)
    assert value["seq"] == 1
    assert cast("int", value["end"]) > 0
    cast("dict[str, object]", rows[0][1])["at_utc_ns"] = 0
    assert (
        decode(head, data, device=5, inode=6, capacity=CAPACITY, now=8)[1][0][1]["at_utc_ns"] == 7
    )


@pytest.mark.parametrize(
    "damage",
    [
        "duplicate",
        "noncanonical",
        "unknown",
        "bool-seq",
        "pending",
        "identity",
        "hash",
        "prefix",
        "tail",
        "stale",
    ],
)
def test_closed_canonical_native_fields_chain_and_previous_state_refusal(damage: str) -> None:
    raw, data = encoded()
    head = cast("dict[str, object]", loads_strict(raw))
    previous = None
    if damage == "duplicate":
        raw = raw.replace(b"{", b'{"seq":1,', 1)
    elif damage == "noncanonical":
        raw = raw.replace(b":", b": ", 1)
    elif damage == "unknown":
        head["unexpected"] = 1
    elif damage == "bool-seq":
        head["seq"] = True
    elif damage == "pending":
        head["pending"] = True
    elif damage == "identity":
        head["inode"] = 7
    elif damage == "hash":
        head["head"] = "f" * 64
    elif damage == "prefix":
        data = bytes(CAPACITY)
    elif damage == "tail":
        data = data[:-1] + b"!"
    elif damage == "stale":
        previous = initial(5, 6, CAPACITY)
    if damage not in {"duplicate", "noncanonical"}:
        raw = canonical_bytes(head) + b"\n"
    # Stored damage is one fixed journal fault, never the caller-input ValueError family.
    with pytest.raises(SinkFailureError, match=CHAIN):
        decode(
            raw,
            data,
            device=5,
            inode=6,
            capacity=CAPACITY,
            now=8,
            previous_head=previous,
        )


def test_canonical_row_payload_damage_is_refused_under_unchanged_native_head() -> None:
    head, data = encoded()
    assert decode(head, data, device=5, inode=6, capacity=CAPACITY, now=8)[1] == (
        ("control.stop_live", {"at_utc_ns": 7}),
    )
    anchor = cast("dict[str, object]", loads_strict(head))
    end = cast("int", anchor["end"])
    row = cast("dict[str, object]", loads_strict(data[:end]))
    assert row["hash"] == anchor["head"]
    row["payload"] = {"at_utc_ns": 6}  # Still valid DATA, but its stored hash is unchanged.
    changed = canonical_bytes(row) + b"\n"
    assert len(changed) == end  # Keep the original anchor, row boundary and zero padding.
    damaged = changed + data[end:]
    assert damaged != data
    with pytest.raises(SinkFailureError, match=CHAIN):
        decode(head, damaged, device=5, inode=6, capacity=CAPACITY, now=8)


# ----- two-row chains: every row-level check is the single reason of one case ------------------

SECOND_AT = 1_700_000_000_000_000_010
NOTES: tuple[tuple[str, dict[str, object]], ...] = (
    ("control.stop_live", {"at_utc_ns": 1_700_000_000_000_000_009}),
    ("control.lva_void", {"at_utc_ns": SECOND_AT, "reason": "STOP_LIVE"}),
)
NOW = 1_700_000_000_000_000_020


def _row(
    seq: int, previous: object, action: object, payload: object, actor: object, **extra: object
) -> dict[str, object]:
    body: dict[str, object] = {
        "seq": seq,
        "previous": previous,
        "action": action,
        "payload": payload,
        "actor": actor,
        **extra,
    }
    return {**body, "hash": canonical_sha256(body)}


def _chain(
    rows: list[dict[str, object]], *, capacity: int = CAPACITY, **head_changes: object
) -> tuple[bytes, bytes]:
    lines = b"".join(canonical_bytes(row) + b"\n" for row in rows)
    head = {
        **initial(5, 6, capacity),
        "seq": len(rows),
        "head": rows[-1]["hash"],
        "end": len(lines),
        **head_changes,
    }
    return canonical_bytes(head) + b"\n", lines + bytes(capacity - len(lines))


def _valid_rows() -> list[dict[str, object]]:
    first = _row(1, "0" * 64, NOTES[0][0], dict(NOTES[0][1]), "HUMAN")
    second = _row(2, cast("str", first["hash"]), NOTES[1][0], dict(NOTES[1][1]), "uid-1002")
    return [first, second]


def _decode(raw: bytes, data: bytes, *, now: int = NOW, capacity: int = CAPACITY) -> object:
    return decode(raw, data, device=5, inode=6, capacity=capacity, now=now)


def test_two_row_chain_written_by_encode_note_decodes_in_order() -> None:
    head = initial(5, 6, CAPACITY)
    data = b""
    for action, payload in NOTES:
        row, line = encode_note(head, action, payload, "HUMAN", NOW)
        data += line
        head = {**head, "seq": row["seq"], "head": row["hash"], "end": len(data)}
    raw = canonical_bytes(head) + b"\n"
    value, rows = decode(
        raw, data + bytes(CAPACITY - len(data)), device=5, inode=6, capacity=CAPACITY, now=NOW
    )
    assert value == head
    assert rows == NOTES
    assert _decode(*_chain(_valid_rows())) == (loads_strict(_chain(_valid_rows())[0]), NOTES)


def _replace_line(data: bytes, index: int, line: bytes) -> bytes:
    lines = data.rstrip(b"\0").splitlines(keepends=True)
    assert len(line) == len(lines[index])  # Same boundary: only the targeted check can fail.
    lines[index] = line
    joined = b"".join(lines)
    return joined + bytes(CAPACITY - len(joined))


def _damaged(case: str) -> tuple[bytes, bytes, int]:  # noqa: C901, PLR0911, PLR0912 - one fixed table
    rows = _valid_rows()
    first, second = rows
    if case == "row-hash":
        # The stored at_utc_ns of row 1 flips; its stored hash (and every link) is unchanged.
        raw, data = _chain(rows)
        changed = {**first, "payload": {"at_utc_ns": 1_600_000_000_000_000_009}}
        return raw, _replace_line(data, 0, canonical_bytes(changed) + b"\n"), CAPACITY
    if case == "previous":
        relinked = _row(2, "e" * 64, second["action"], second["payload"], second["actor"])
        return *_chain([first, relinked]), CAPACITY
    if case == "row-seq":
        renumbered = _row(3, first["hash"], second["action"], second["payload"], second["actor"])
        return *_chain([first, renumbered]), CAPACITY
    if case == "row-bool-seq":
        # true == 1: the native int type check (and the rebuilt canonical tail) refuse row 1's
        # stored seq.
        true_seq: int = True
        flagged = _row(true_seq, "0" * 64, first["action"], first["payload"], first["actor"])
        relinked = _row(2, flagged["hash"], second["action"], second["payload"], second["actor"])
        return *_chain([flagged, relinked]), CAPACITY
    if case == "head-count":
        return *_chain(rows, seq=1), CAPACITY
    if case == "head-link":
        return *_chain(rows, head=first["hash"]), CAPACITY
    if case == "row-noncanonical":
        raw, data = _chain(rows)
        line = canonical_bytes(second).replace(b'"seq":', b'"seq": ', 1) + b"\n"
        lines = data.rstrip(b"\0").splitlines(keepends=True)
        joined = lines[0] + line
        head = {**cast("dict[str, object]", loads_strict(raw)), "end": len(joined)}
        return canonical_bytes(head) + b"\n", joined + bytes(CAPACITY - len(joined)), CAPACITY
    if case == "row-torn":
        raw, data = _chain(rows)
        end = cast("int", cast("dict[str, object]", loads_strict(raw))["end"])
        return raw, data[: end - 6] + bytes(6) + data[end:], CAPACITY
    if case == "row-keys":
        # The extra key is inside its own valid hash: only the closed key set refuses it.
        extra = _row(2, first["hash"], second["action"], second["payload"], second["actor"], note=1)
        return *_chain([first, extra]), CAPACITY
    if case == "format":
        return *_chain(rows, format="control-notes.v2"), CAPACITY
    if case == "capacity":
        raw, data = _chain(rows)
        return raw, data + bytes(1), CAPACITY
    if case == "refused-action":
        go = _row(2, first["hash"], "control.go_live", second["payload"], second["actor"])
        return *_chain([first, go]), CAPACITY
    if case == "authorized-key":
        payload = {**cast("dict[str, object]", second["payload"]), "live_authorized": False}
        leaked = _row(2, first["hash"], second["action"], payload, second["actor"])
        return *_chain([first, leaked]), CAPACITY
    if case == "negative-time":
        before = _row(2, first["hash"], second["action"], {"at_utc_ns": -1}, second["actor"])
        return *_chain([first, before]), CAPACITY
    if case == "bool-time":
        flag = _row(2, first["hash"], second["action"], {"at_utc_ns": True}, second["actor"])
        return *_chain([first, flag]), CAPACITY
    if case == "actor":
        spoken = _row(2, first["hash"], second["action"], second["payload"], "two words")
        return *_chain([first, spoken]), CAPACITY
    raise AssertionError(case)


@pytest.mark.parametrize(
    "case",
    [
        "row-hash",
        "previous",
        "row-seq",
        "row-bool-seq",
        "head-count",
        "head-link",
        "row-noncanonical",
        "row-torn",
        "row-keys",
        "format",
        "capacity",
        "refused-action",
        "authorized-key",
        "negative-time",
        "bool-time",
        "actor",
    ],
)
def test_each_damaged_two_row_chain_is_one_fixed_journal_fault(case: str) -> None:
    assert _decode(*_chain(_valid_rows()))  # The undamaged chain is readable.
    raw, data, capacity = _damaged(case)
    with pytest.raises(SinkFailureError, match=CHAIN):
        _decode(raw, data, capacity=capacity)


def test_stored_note_stays_readable_after_backward_wall_clock_step_but_new_note_refuses() -> None:
    raw, data = _chain(_valid_rows())
    stepped_back = SECOND_AT - 1  # an NTP step behind the newest stored note
    head, rows = decode(raw, data, device=5, inode=6, capacity=CAPACITY, now=stepped_back)
    assert rows == NOTES
    with pytest.raises(ValueError, match=r"^CONTROL_NOTE_REFUSED$"):
        encode_note(head, "control.stop_live", {"at_utc_ns": NOW}, "HUMAN", stepped_back)


@pytest.mark.parametrize(
    ("action", "payload", "actor"),
    [
        ("control.go_live", {"at_utc_ns": 1}, "HUMAN"),
        ("control.stop_live", {"at_utc_ns": 1, "live_authorized": True}, "HUMAN"),
        ("control.stop_live", {"at_utc_ns": -1}, "HUMAN"),
        ("control.stop_live", {"at_utc_ns": 1}, "two words"),
        ("control.stop_live", ["at_utc_ns"], "HUMAN"),
    ],
)
def test_caller_note_refusal_keeps_its_own_value_error_family(
    action: str, payload: object, actor: str
) -> None:
    with pytest.raises(ValueError, match=r"^CONTROL_NOTE_REFUSED$") as refused:
        encode_note(
            initial(5, 6, CAPACITY),
            action,
            cast("dict[str, object]", payload),
            actor,
            NOW,
        )
    assert not isinstance(refused.value, SinkFailureError)


def _sized_payload(size: int) -> dict[str, object]:
    """A closed note payload whose canonical bytes are exactly ``size`` long."""
    base = len(canonical_bytes({"at_utc_ns": 1, "reason": ""}))
    payload: dict[str, object] = {"at_utc_ns": 1, "reason": "x" * (size - base)}
    assert len(canonical_bytes(payload)) == size
    return payload


def test_note_payload_bound_is_4096_canonical_bytes_for_new_and_stored_notes() -> None:
    largest, oversized = _sized_payload(4096), _sized_payload(4097)
    head = initial(5, 6, CAPACITY)
    row, _ = encode_note(head, "control.stop_live", largest, "HUMAN", NOW)
    assert row["payload"] == largest  # At the bound a new note is recorded.
    with pytest.raises(ValueError, match=r"^CONTROL_NOTE_REFUSED$") as refused:
        encode_note(head, "control.stop_live", oversized, "HUMAN", NOW)
    assert not isinstance(refused.value, SinkFailureError)
    capacity = 3 * CAPACITY  # Room for one bounded row; the journal size is not the subject.
    kept = _row(1, "0" * 64, "control.stop_live", largest, "HUMAN")
    assert _decode(*_chain([kept], capacity=capacity), capacity=capacity)
    stored = _row(1, "0" * 64, "control.stop_live", oversized, "HUMAN")
    with pytest.raises(SinkFailureError, match=CHAIN):
        _decode(*_chain([stored], capacity=capacity), capacity=capacity)


@pytest.mark.parametrize("now", [True, -1, 1.0])
def test_decode_requires_a_native_clock_reading(now: object) -> None:
    with pytest.raises(SinkFailureError, match=CHAIN):
        _decode(*_chain(_valid_rows()), now=cast("int", now))


@pytest.mark.parametrize("position", ["first", "middle", "last"])
@pytest.mark.parametrize("nonzero", [1, 128, 255])
def test_every_byte_of_default_capacity_padding_is_checked(position: str, nonzero: int) -> None:
    """One changed padding byte is the only refusal; the original chain stays intact."""
    capacity = 16 * 1024 * 1024
    raw, data = _chain(_valid_rows(), capacity=capacity)
    head, rows = decode(raw, data, device=5, inode=6, capacity=capacity, now=NOW)
    assert rows == NOTES
    end = cast("int", head["end"])
    offsets = {"first": end, "middle": end + (capacity - end) // 2, "last": capacity - 1}
    changed = bytearray(data)
    changed[offsets[position]] = nonzero
    damaged = bytes(changed)
    assert len(damaged) == capacity
    assert damaged[:end] == data[:end]
    with pytest.raises(SinkFailureError, match=CHAIN):
        decode(raw, damaged, device=5, inode=6, capacity=capacity, now=NOW)


def test_an_exactly_full_chain_needs_no_padding_bytes() -> None:
    rows = _valid_rows()
    capacity = sum(len(canonical_bytes(row)) + 1 for row in rows)
    raw, data = _chain(rows, capacity=capacity)
    head, decoded = decode(raw, data, device=5, inode=6, capacity=capacity, now=NOW)
    assert head["end"] == capacity == len(data)
    assert decoded == NOTES
