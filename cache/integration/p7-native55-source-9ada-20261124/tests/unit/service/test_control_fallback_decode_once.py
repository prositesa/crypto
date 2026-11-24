"""The control-note decode serialises each stored row once and judges exactly as before.

TRAIN7C's real-clock STOP observation measured, on the router (aarch64), the full re-read and
re-decode of the 16 MiB note log taking 440-451 ms of the note's 500 ms deadline; three
canonical serialisations per row (stored row, hash body, closed-note payload) were 61% of the
decode. ``_original_decode`` below is a frozen copy of the decode that was measured; every case
here must give the same result or the same refusal from both.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, cast

import pytest

import trader.sys.service.control_fallback_codec as codec
from trader.sys.service.control_fallback_codec import decode, encode_note, initial
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Callable

_ZERO = "0" * 64
_DEVICE, _INODE, _CAPACITY, _NOW = 7, 9, 16384, 1_800_000_000_000_000_000
_AT = 1_794_145_490_986_423_328

# --- the decode as measured (frozen reference; do not edit) -------------------------------------

_O_FORMAT = "control-notes.v1"
_O_MAX_PAYLOAD_BYTES = 4096
_O_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
_O_HEAD_KEYS = frozenset({"format", "seq", "head", "end", "device", "inode", "capacity", "pending"})
_O_ROW_KEYS = frozenset({"seq", "previous", "action", "payload", "actor", "hash"})
_O_ACTIONS = frozenset(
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


def _o_closed_note(action: object, payload: object, actor: object) -> int | None:
    if (
        type(action) is not str
        or action not in _O_ACTIONS
        or type(actor) is not str
        or _O_TOKEN.fullmatch(actor) is None
        or not isinstance(payload, Mapping)
    ):
        return None
    raw = canonical_bytes(dict(payload))
    at = payload.get("at_utc_ns")
    if len(raw) > _O_MAX_PAYLOAD_BYTES or b'"live_authorized"' in raw or type(at) is not int:
        return None
    return at if at >= 0 else None


def _o_stored(data: bytes) -> dict[str, object]:
    try:
        value = loads_strict(data)
    except ValueError:
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN") from None
    if type(value) is not dict or canonical_bytes(value) + b"\n" != data:
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    return cast("dict[str, object]", value)


def _original_decode(
    raw: bytes,
    data: bytes,
    *,
    device: int,
    inode: int,
    capacity: int,
    now: int,
    previous_head: dict[str, object] | None = None,
) -> tuple[dict[str, object], tuple[tuple[str, dict[str, object]], ...]]:
    if type(now) is not int or now < 0:
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    head = _o_stored(raw)
    if (
        set(head) != _O_HEAD_KEYS
        or any(type(head[key]) is not int for key in ("seq", "end", "device", "inode", "capacity"))
        or head["format"] != _O_FORMAT
        or head["pending"] is not False
        or (head["device"], head["inode"], head["capacity"]) != (device, inode, capacity)
    ):
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    end = cast("int", head["end"])
    if not 0 <= end <= len(data) == capacity or data.count(0, end) != len(data) - end:
        raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
    rows: list[tuple[str, dict[str, object]]] = []
    previous = _ZERO
    for index, line in enumerate(data[:end].splitlines(keepends=True), 1):
        row = _o_stored(line)
        if set(row) != _O_ROW_KEYS:
            raise SinkFailureError("CONTROL_FALLBACK_CHAIN")
        body = {key: value for key, value in row.items() if key != "hash"}
        if (
            type(row["seq"]) is not int
            or row["seq"] != index
            or row["previous"] != previous
            or canonical_sha256(body) != row["hash"]
            or _o_closed_note(row["action"], row["payload"], row["actor"]) is None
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


# --- builders ------------------------------------------------------------------------------------


def _payload(index: int = 0, **extra: object) -> dict[str, object]:
    return {"index": index, "at_utc_ns": _AT, **extra}


def _journal(specs: list[dict[str, object]], *, capacity: int = _CAPACITY) -> tuple[bytes, bytes]:
    """Rows written canonically with the exact original hash rule unless a spec overrides a
    field before hashing (``body``), after hashing (``row``) or the hash itself (``hash``)."""
    previous, chunks, end = _ZERO, [], 0
    for index, spec in enumerate(specs, 1):
        body: dict[str, object] = {
            "seq": index,
            "previous": previous,
            "action": "control.user_stop_trip",
            "payload": _payload(index),
            "actor": "TEST.DATA",
        }
        body.update(cast("dict[str, object]", spec.get("body", {})))
        for key in cast("tuple[str, ...]", spec.get("drop", ())):
            body.pop(key, None)
        row = {**body, "hash": spec.get("hash", canonical_sha256(body))}
        row.update(cast("dict[str, object]", spec.get("row", {})))
        raw = cast("bytes", spec.get("raw", canonical_bytes(row) + b"\n"))
        chunks.append(raw)
        end += len(raw)
        if isinstance(row.get("hash"), str):
            previous = cast("str", row["hash"])
    data = b"".join(chunks)
    assert len(data) <= capacity
    head = initial(_DEVICE, _INODE, capacity)
    head.update({"seq": len(specs), "head": previous, "end": end})
    return canonical_bytes(head) + b"\n", data + b"\0" * (capacity - len(data))


def _outcome(function: Callable[..., object], anchor: bytes, data: bytes) -> tuple[object, ...]:
    try:
        return (
            "ok",
            function(anchor, data, device=_DEVICE, inode=_INODE, capacity=len(data), now=_NOW),
        )
    except Exception as error:  # noqa: BLE001 -- the refusal itself is compared.
        return ("refused", type(error).__name__, str(error))


def _same(anchor: bytes, data: bytes) -> tuple[object, ...]:
    expected = _outcome(_original_decode, anchor, data)
    assert _outcome(decode, anchor, data) == expected
    return expected


# --- the witness of the change: one canonical serialisation per stored row -----------------------


def test_decode_serialises_each_stored_row_once(monkeypatch: pytest.MonkeyPatch) -> None:
    anchor, data = _journal([{} for _ in range(64)], capacity=65536)
    counts = {"bytes": 0, "sha": 0}

    def counted_bytes(value: object) -> bytes:
        counts["bytes"] += 1
        return canonical_bytes(value)

    def counted_sha(value: object) -> str:
        counts["sha"] += 1
        return canonical_sha256(value)

    # The codec's own module names: the decode resolves them at call time.
    monkeypatch.setattr(codec, "canonical_bytes", counted_bytes)
    monkeypatch.setattr(codec, "canonical_sha256", counted_sha)
    head, rows = decode(anchor, data, device=_DEVICE, inode=_INODE, capacity=len(data), now=_NOW)
    assert len(rows) == 64
    assert head["seq"] == 64
    # The head once and each stored row once; no second or third serialisation per row.
    assert counts == {"bytes": 65, "sha": 0}


# --- equal judgement: accepted journals ----------------------------------------------------------

_ACCEPTED_PAYLOADS: list[dict[str, object]] = [
    _payload(),
    _payload(0, at_utc_ns=0),
    _payload(-5, note='Ünïcødé ✓ \u2028 "quoted" \\ back'),
    _payload(
        1, nested={"previous": _ZERO, "seq": 3, "hash": "x", "payload": {"a": [1, None, True]}}
    ),
    _payload(2, text='","previous":"' + _ZERO + '","seq":1}'),
    _payload(3, big=2**200, small=-(2**70), flags=[False, None, "", {}], empty={}),
    _payload(4, **{"key with space": 1, "ключ": "значение", "a\u0000b": "nul"}),
    {"at_utc_ns": _AT},
    {"at_utc_ns": _AT, "pad": "x" * (4096 - len(canonical_bytes({"at_utc_ns": _AT, "pad": ""})))},
]


@pytest.mark.parametrize("payload", _ACCEPTED_PAYLOADS, ids=range(len(_ACCEPTED_PAYLOADS)))
def test_accepted_rows_decode_identically(payload: dict[str, object]) -> None:
    anchor, data = _journal([{}, {"body": {"payload": payload}}, {}])
    assert _same(anchor, data)[0] == "ok"


@pytest.mark.parametrize("action", sorted(_O_ACTIONS))
def test_every_closed_action_decodes_identically(action: str) -> None:
    anchor, data = _journal([{"body": {"action": action}}])
    assert _same(anchor, data)[0] == "ok"


@pytest.mark.parametrize("actor", ["A", "HUMAN", "TEST.DATA", "a_b-c.d9", "x" + "y" * 95])
def test_every_token_actor_decodes_identically(actor: str) -> None:
    anchor, data = _journal([{"body": {"actor": actor}}])
    assert _same(anchor, data)[0] == "ok"


def test_empty_and_long_journals_decode_identically() -> None:
    assert _same(*_journal([]))[0] == "ok"
    assert _same(*_journal([{} for _ in range(120)], capacity=65536))[0] == "ok"


# --- equal judgement: refused journals -----------------------------------------------------------

_REFUSED_SPECS: list[dict[str, object]] = [
    {"body": {"action": "control.go_live"}},
    {"body": {"action": 7}},
    {"body": {"actor": "bad actor"}},
    {"body": {"actor": 'a"b'}},
    {"body": {"actor": ""}},
    {"body": {"actor": "x" * 97}},
    {"body": {"actor": "-lead"}},
    {"body": {"actor": None}},
    {"body": {"payload": [1, 2]}},
    {"body": {"payload": "text"}},
    {"body": {"payload": None}},
    {"body": {"payload": {"index": 1}}},
    {"body": {"payload": _payload(1, at_utc_ns=-1)}},
    {"body": {"payload": _payload(1, at_utc_ns=True)}},
    {"body": {"payload": _payload(1, at_utc_ns="1")}},
    {"body": {"payload": _payload(1, live_authorized=False)}},
    {"body": {"payload": _payload(1, nested={"live_authorized": 1})}},
    {"body": {"payload": {"at_utc_ns": _AT, "pad": "x" * 4096}}},
    {"body": {"seq": True}},
    {"body": {"seq": 3}},
    {"body": {"seq": 1}},
    {"body": {"previous": "f" * 64}},
    {"body": {"previous": None}},
    {"hash": "F" * 64},
    {"hash": "0" * 63},
    {"hash": 12},
    {"hash": None},
    {"hash": "\u00e9" * 64},
    {"row": {"hash": "e" * 64}},
    {"row": {"extra": 1}},
    {"drop": ("actor",)},
    {"raw": b'{"action":"control.user_stop_trip", "actor":"TEST.DATA"}\n'},
    {"raw": b"not json\n"},
    {"raw": b"\n"},
]


@pytest.mark.parametrize("spec", _REFUSED_SPECS, ids=range(len(_REFUSED_SPECS)))
def test_refused_rows_refuse_identically(spec: dict[str, object]) -> None:
    anchor, data = _journal([{}, spec, {}])
    outcome = _same(anchor, data)
    assert outcome[0] == "refused"


def test_a_forged_hash_over_a_shifted_body_refuses_identically() -> None:
    # The stored hash is the sha256 of a DIFFERENT canonical body text (payload moved into a
    # sibling key); a slice that misplaced the payload would accept it, the original refuses.
    body = {
        "seq": 1,
        "previous": _ZERO,
        "action": "control.user_stop_trip",
        "payload": _payload(1),
        "actor": "TEST.DATA",
    }
    for forged in (
        hashlib.sha256(canonical_bytes({**body, "payload": {}})).hexdigest(),
        hashlib.sha256(canonical_bytes(body) + b" ").hexdigest(),
        hashlib.sha256(canonical_bytes(body)[1:]).hexdigest(),
    ):
        outcome = _same(*_journal([{"hash": forged}]))
        assert outcome[0] == "refused"


def test_every_single_bit_flip_is_judged_identically() -> None:
    anchor, data = _journal(
        [{}, {"body": {"payload": _payload(2, nested={"seq": 1, "previous": "p"})}}, {}],
        capacity=2048,
    )
    end = len(data.rstrip(b"\0"))
    positions = [*range(end), *range(end, min(len(data), end + 48))]
    refused = 0
    for position in positions:
        for bit in range(8):
            mutated = bytearray(data)
            mutated[position] ^= 1 << bit
            refused += _same(anchor, bytes(mutated))[0] == "refused"
    assert refused >= len(positions) * 8 * 9 // 10
    for position in range(len(anchor) - 1):
        for bit in range(8):
            mutated = bytearray(anchor)
            mutated[position] ^= 1 << bit
            _same(bytes(mutated), data)


def test_the_head_and_padding_checks_are_unchanged() -> None:
    anchor, data = _journal([{}, {}])
    head = loads_strict(anchor)
    assert type(head) is dict
    for change in (
        {"seq": 3},
        {"head": _ZERO},
        {"end": head["end"] + 1},
        {"pending": True},
        {"device": _DEVICE + 1},
        {"format": "control-notes.v0"},
    ):
        _same(canonical_bytes({**head, **change}) + b"\n", data)
    _same(anchor, data[:-1] + b"\1")
    _same(anchor, data + b"\0")


def test_encoded_notes_still_decode_through_the_writer_path() -> None:
    head = initial(_DEVICE, _INODE, _CAPACITY)
    chunks: list[bytes] = []
    end = 0
    for index in range(5):
        row, raw = encode_note(head, "control.emergency_mode", _payload(index), "HUMAN", _NOW)
        chunks.append(raw)
        end += len(raw)
        head = {**head, "seq": row["seq"], "head": row["hash"], "end": end}
    data = b"".join(chunks)
    data += b"\0" * (_CAPACITY - len(data))
    anchor = canonical_bytes(head) + b"\n"
    assert _same(anchor, data)[0] == "ok"


def test_a_bool_seq_on_the_first_row_refuses_identically() -> None:
    # true == 1 on row 1, so the seq value matches and only its native int type is wrong.
    outcome = _same(*_journal([{"body": {"seq": True}}]))
    assert outcome[0] == "refused"


def _self_hashed(raw_payload: bytes) -> tuple[bytes, bytes]:
    """One NON-canonical stored row whose digest is the sha256 of its own body bytes."""
    lead = b'{"action":"control.stop_live","actor":"HUMAN",'
    tail = b',"previous":"%s","seq":1}' % _ZERO.encode("ascii")
    digest = hashlib.sha256(lead + b'"payload":' + raw_payload + tail).hexdigest()
    line = lead + b'"hash":"%s","payload":' % digest.encode("ascii") + raw_payload + tail + b"\n"
    head = initial(_DEVICE, _INODE, _CAPACITY)
    head.update({"seq": 1, "head": digest, "end": len(line)})
    return canonical_bytes(head) + b"\n", line + b"\0" * (_CAPACITY - len(line))


@pytest.mark.parametrize(
    "raw_payload",
    [
        b'{"at_utc_ns":1,"live\\u005fauthorized":true}',
        b'{"at_utc_ns":1, "index":2}',
        b'{"index":2,"at_utc_ns":1}',
        b'{"\\u0061t_utc_ns":1}',
        b'{"at_utc_ns":1,"note":"\\u0041"}',
    ],
    ids=["escaped-live-key", "space", "unsorted", "escaped-at-key", "escaped-letter"],
)
def test_noncanonical_rows_hashed_over_their_own_bytes_refuse_identically(
    raw_payload: bytes,
) -> None:
    # The payload slice is sound only because _stored proves the row canonical first.
    outcome = _same(*_self_hashed(raw_payload))
    assert outcome == ("refused", "SinkFailureError", "CONTROL_FALLBACK_CHAIN")


def _pair() -> tuple[bytes, dict[str, object]]:
    body: dict[str, object] = {
        "seq": 1,
        "previous": _ZERO,
        "action": "control.stop_live",
        "payload": _payload(1),
        "actor": "HUMAN",
    }
    row = {**body, "hash": canonical_sha256(body)}
    return canonical_bytes(row) + b"\n", row


def test_stored_note_accepts_its_consistent_pair() -> None:
    line, row = _pair()
    assert codec._stored_note(line, row, 1, _ZERO) == row["payload"]


@pytest.mark.parametrize(
    "change",
    [{"previous": "f" * 64}, {"seq": True}, {"seq": 2}, {"hash": "\u00e9" * 64}, {"payload": [1]}],
    ids=["previous", "bool-seq", "seq", "non-ascii-hash", "list-payload"],
)
def test_each_stored_note_guard_refuses_alone(change: dict[str, object]) -> None:
    # The parsed row disagrees with its own canonical line in ONE field, a state _stored never
    # lets through; each guard must refuse it by itself (the tail would otherwise match).
    line, row = _pair()
    with pytest.raises(SinkFailureError, match=r"^CONTROL_FALLBACK_CHAIN$"):
        codec._stored_note(line, {**row, **change}, 1, _ZERO)


def test_the_tail_guard_refuses_a_line_whose_tail_is_not_the_expected_one() -> None:
    # Same-length foreign tail; the digest covers the EXPECTED body, so only the tail comparison
    # can tell that the stored line does not end with the expected previous and seq.
    line, row = _pair()
    tail = b',"previous":"%s","seq":1}' % _ZERO.encode("ascii")
    foreign = b',"previous":"%s","seq":1}' % (b"f" * 64)
    lead = line[: line.index(b'"hash":')]
    payload = line[line.index(b'"payload":') + len(b'"payload":') : len(line) - len(tail) - 1]
    digest = hashlib.sha256(lead + b'"payload":' + payload + tail).hexdigest()
    forged = lead + b'"hash":"%s","payload":' % digest.encode("ascii") + payload + foreign + b"\n"
    with pytest.raises(SinkFailureError, match=r"^CONTROL_FALLBACK_CHAIN$"):
        codec._stored_note(forged, {**row, "hash": digest}, 1, _ZERO)
