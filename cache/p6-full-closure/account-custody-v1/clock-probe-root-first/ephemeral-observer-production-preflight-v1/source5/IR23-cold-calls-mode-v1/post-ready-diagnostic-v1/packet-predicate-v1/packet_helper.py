"""Narrow private-fixture postmortem metadata; no payload or generic locals export."""

from __future__ import annotations

import hashlib
import socket
from pathlib import Path
from types import FunctionType, TracebackType
from typing import cast

_PACKET_SOURCE = "/work/tests/unit/deploy/test_brain_clock_daemon_relay.py"
_PACKET_SOURCE_SHA = "e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e"
_PACKET_CAP = 8192
_PACKET_FIELDS = {
    "ancillary_empty",
    "payload_empty",
    "payload_within_cap",
    "flags_zero",
    "flags_only_cmsg_cloexec",
    "msg_trunc",
    "msg_ctrunc",
    "unknown_flag_bits",
}


def packet_predicates(error: BaseException, namespace: dict[str, object]) -> dict[str, object]:
    """Read only raw/rights/flags from one source-pinned failing receive frame."""
    unavailable: dict[str, object] = {"state": "UNAVAILABLE", "predicates": None}
    try:
        target = namespace.get("_receive")
        if type(error) is not AssertionError or type(target) is not FunctionType:
            return unavailable
        receive = target
        code = receive.__code__
        if (
            code.co_filename != _PACKET_SOURCE
            or code.co_firstlineno != 356
            or type(namespace.get("_CAP")) is not int
            or namespace["_CAP"] != _PACKET_CAP
            or hashlib.sha256(Path(_PACKET_SOURCE).read_bytes()).hexdigest() != _PACKET_SOURCE_SHA
        ):
            return unavailable
        matching: TracebackType | None = None
        matches = 0
        scanned = 0
        traceback = error.__traceback__
        while traceback is not None and scanned < 64:
            if traceback.tb_frame.f_code is code:
                matches += 1
                if traceback.tb_lineno != 362:
                    return unavailable
                matching = traceback
            traceback = traceback.tb_next
            scanned += 1
        if traceback is not None or matches != 1 or matching is None:
            return unavailable
        # No iteration, copy, formatting or serialization of this mapping or its values.
        local = matching.tb_frame.f_locals
        raw = local.get("raw")
        rights = local.get("rights")
        flags = local.get("flags")
        if type(raw) is not bytes or type(rights) is not list or type(flags) is not int:
            return unavailable
        raw_value = raw
        rights_value = cast("list[object]", rights)
        flags_value = flags
        if not 0 <= flags_value <= 0xFFFFFFFF:
            return unavailable
        cmsg = int(socket.MSG_CMSG_CLOEXEC)
        trunc = int(socket.MSG_TRUNC)
        ctrunc = int(socket.MSG_CTRUNC)
        return {
            "state": "OBSERVED",
            "predicates": {
                "ancillary_empty": not rights_value,
                "payload_empty": not raw_value,
                "payload_within_cap": len(raw_value) <= _PACKET_CAP,
                "flags_zero": flags_value == 0,
                "flags_only_cmsg_cloexec": flags_value == cmsg,
                "msg_trunc": bool(flags_value & trunc),
                "msg_ctrunc": bool(flags_value & ctrunc),
                "unknown_flag_bits": bool(flags_value & ~(cmsg | trunc | ctrunc)),
            },
        }
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return unavailable


def packet_predicate_judge(value: object) -> bool:
    """Closed DATA schema only; no peer identity, success or native acceptance."""
    if type(value) is not dict:
        return False
    row = cast("dict[str, object]", value)
    if set(row) != {"state", "predicates"}:
        return False
    if row["state"] == "UNAVAILABLE":
        return row["predicates"] is None
    if row["state"] != "OBSERVED" or type(row["predicates"]) is not dict:
        return False
    predicates = cast("dict[str, object]", row["predicates"])
    return set(predicates) == _PACKET_FIELDS and all(
        type(value) is bool for value in predicates.values()
    )
