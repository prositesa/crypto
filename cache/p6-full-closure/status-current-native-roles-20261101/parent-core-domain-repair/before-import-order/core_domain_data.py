"""Closed fixture DATA only. Validation never proves native provenance or approval."""

from __future__ import annotations

import json
import os
import re
import select
import time
from typing import cast

CAP = 4096
SECONDS = 15
FORMAT = "brain.fixture-core-domain.v1"
_FIELDS = {
    "format",
    "purpose",
    "boot_id",
    "time_namespace",
    "namespaces",
    "identity",
    "reader_sha256",
    "role_closed_identity",
    "raw_wait_status",
    "fd_inventory_held",
    "pidfd_closed",
    "channel_closed",
}
_ID = {"pid", "start_ticks", "uids", "gids", "groups", "caps", "nnp"}
_CAPS = {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"}
_SHA = re.compile(r"[0-9a-f]{64}")
_BOOT = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")


class DomainDataError(ValueError):
    """Constant fixture refusal, never arbitrary input or an approval receipt."""


def need(value: object) -> None:
    if not value:
        raise DomainDataError("CORE_DOMAIN_DATA_REFUSED")


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def identity(value: object) -> dict[str, object]:
    need(type(value) is dict)
    row = cast("dict[str, object]", value)
    need(set(row) == _ID)
    for name in ("pid", "start_ticks"):
        need(type(row[name]) is int and 0 < cast("int", row[name]) <= 2**63 - 1)
    need(cast("int", row["pid"]) <= 2**31 - 1)
    for name in ("uids", "gids"):
        need(type(row[name]) is list and row[name] == [1001] * 4)
        need(all(type(item) is int for item in cast("list[object]", row[name])))
    need(row["groups"] == [1004, 1110] and type(row["groups"]) is list)
    need(all(type(item) is int for item in cast("list[object]", row["groups"])))
    need(type(row["nnp"]) is int and row["nnp"] == 1)
    caps = row["caps"]
    need(type(caps) is dict and set(cast("dict[str, object]", caps)) == _CAPS)
    need(all(type(item) is int and item == 0 for item in cast("dict[str, object]", caps).values()))
    return row


def validate(value: object, expected_reader_sha256: str) -> dict[str, object]:
    need(type(value) is dict and _SHA.fullmatch(expected_reader_sha256) is not None)
    row = cast("dict[str, object]", value)
    need(set(row) == _FIELDS and row["format"] == FORMAT and row["purpose"] == "FIXTURE_DATA_ONLY")
    need(type(row["boot_id"]) is str and _BOOT.fullmatch(cast("str", row["boot_id"])) is not None)
    need(
        type(row["time_namespace"]) is str
        and _DOMAIN.fullmatch(cast("str", row["time_namespace"])) is not None
    )
    need(row["reader_sha256"] == expected_reader_sha256)
    measured = identity(row["identity"])
    need(identity(row["role_closed_identity"]) == measured)
    namespaces = row["namespaces"]
    need(
        type(namespaces) is dict
        and set(cast("dict[str, object]", namespaces)) == {"pid", "mnt", "user"}
    )
    for name, text in cast("dict[str, object]", namespaces).items():
        need(
            type(text) is str
            and re.fullmatch(name + r":\[[1-9][0-9]{0,19}\]", cast("str", text)) is not None
        )
    need(type(row["raw_wait_status"]) is int and row["raw_wait_status"] == 0)
    need(all(row[name] is True for name in ("fd_inventory_held", "pidfd_closed", "channel_closed")))
    need(0 < len(canonical(row)) <= CAP)
    return row


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    row = dict(pairs)
    need(len(row) == len(pairs))
    return row


def _number(_text: str) -> object:
    raise DomainDataError("CORE_DOMAIN_DATA_REFUSED")


def encode(value: object, expected_reader_sha256: str) -> bytes:
    raw = canonical(validate(value, expected_reader_sha256))
    return len(raw).to_bytes(4, "big") + raw


def decode(frame: bytes, expected_reader_sha256: str) -> dict[str, object]:
    need(type(frame) is bytes and 4 < len(frame) <= CAP + 4)
    size = int.from_bytes(frame[:4], "big")
    need(0 < size <= CAP and len(frame) == size + 4)
    raw = frame[4:]
    need(raw.isascii())
    try:
        value: object = json.loads(
            raw, object_pairs_hook=_pairs, parse_float=_number, parse_constant=_number
        )
    except (ValueError, UnicodeError, RecursionError):
        raise DomainDataError("CORE_DOMAIN_DATA_REFUSED") from None
    row = validate(value, expected_reader_sha256)
    need(canonical(row) == raw)
    return row


def read_frame(fd: int, expected_reader_sha256: str, *, eof: bool) -> dict[str, object]:
    deadline = time.monotonic() + SECONDS  # noqa: TID251 -- Fixed standalone fixture transport bound.

    def exact(size: int) -> bytes:
        result = bytearray()
        while len(result) < size:
            remaining = deadline - time.monotonic()  # noqa: TID251 -- Same deadline, no grace.
            need(remaining > 0 and select.select([fd], [], [], remaining)[0])
            part = os.read(fd, size - len(result))
            need(part)
            result.extend(part)
        return bytes(result)

    head = exact(4)
    size = int.from_bytes(head, "big")
    need(0 < size <= CAP)
    row = decode(head + exact(size), expected_reader_sha256)
    if eof:
        remaining = deadline - time.monotonic()  # noqa: TID251 -- Closed preparer stdin only.
        need(remaining > 0 and select.select([fd], [], [], remaining)[0])
        need(os.read(fd, 1) == b"")
    else:
        # Parent must wait for the next phase/event before sending R/F; no extra DATA.
        need(not select.select([fd], [], [], 0)[0])
    return row
