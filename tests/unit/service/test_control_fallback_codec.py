"""Closed note/chain DATA controls; no filesystem, UID, approval or native claim."""

from __future__ import annotations

from typing import cast

import pytest

from trader.sys.service.control_fallback_codec import decode, encode_note, initial
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_journal import SinkFailureError


def encoded() -> tuple[bytes, bytes]:
    head = initial(5, 6, 4096)  # Explicit codec DATA, never observed native identity.
    row, raw = encode_note(head, "control.stop_live", {"at_utc_ns": 7}, "HUMAN", 8)
    head = {**head, "seq": 1, "head": row["hash"], "end": len(raw)}
    return canonical_bytes(head) + b"\n", raw + bytes(4096 - len(raw))


def test_exact_closed_chain_roundtrip_and_detached_payload() -> None:
    head, data = encoded()
    value, rows = decode(head, data, device=5, inode=6, capacity=4096, now=8)
    assert rows == (("control.stop_live", {"at_utc_ns": 7}),)
    assert value["seq"] == 1
    assert cast("int", value["end"]) > 0
    cast("dict[str, object]", rows[0][1])["at_utc_ns"] = 0
    assert decode(head, data, device=5, inode=6, capacity=4096, now=8)[1][0][1]["at_utc_ns"] == 7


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
        "future",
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
        data = bytes(4096)
    elif damage == "tail":
        data = data[:-1] + b"!"
    elif damage == "stale":
        previous = initial(5, 6, 4096)
    if damage not in {"duplicate", "noncanonical"}:
        raw = canonical_bytes(head) + b"\n"
    with pytest.raises((ValueError, SinkFailureError)):
        decode(
            raw,
            data,
            device=5,
            inode=6,
            capacity=4096,
            now=6 if damage == "future" else 8,
            previous_head=previous,
        )


def test_canonical_row_payload_damage_is_refused_under_unchanged_native_head() -> None:
    head, data = encoded()
    assert decode(head, data, device=5, inode=6, capacity=4096, now=8)[1] == (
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
    with pytest.raises(SinkFailureError, match=r"^CONTROL_FALLBACK_CHAIN$"):
        decode(head, damaged, device=5, inode=6, capacity=4096, now=8)
