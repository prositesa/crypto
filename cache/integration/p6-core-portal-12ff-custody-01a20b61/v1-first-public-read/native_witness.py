"""Exact generic W numeric-chain functions; no incident facts or disposition class."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Exact existing dynamic W module boundary.
import os
import sys
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
RESOURCE_NS = 30_000_000_000


def require(ok: object, word: str) -> None:
    if not ok:
        raise ValueError(word)


def verifier_row_matches(process: dict[str, Any], owned_rows: list[dict[str, Any]]) -> bool:
    """Only a live pidfd-associated process, projected into actual W numeric fields."""
    if process.get("state") != "OBSERVED" or process.get("pidfd_terminal") is not False:
        return False
    view = {key: process[key] for key in ("pid", "ppid", "pgid", "session", "start_ticks")}
    view["uid"] = process["credentials"]["Uid"]
    view["gid"] = process["credentials"]["Gid"]
    return any(view == row for row in owned_rows)


def verifier_rows_for_context(
    witness: dict[str, Any] | None,
    contract: dict[str, Any] | None,
    boot: str,
    mandatory_namespaces: dict[str, Any],
) -> list[dict[str, Any]]:
    """Actual W numeric fields; no synthetic Groups, status normalization or arbitrary PID list."""
    if contract is None or contract.get("format") is None or contract.get("state") is None:
        raise ValueError("TOOL_W_CONTRACT_UNBOUND_HOLD")
    if witness is None:
        raise ValueError("SAME_CALL_WITNESS_MISSING")
    require(
        witness["format"] == contract["format"] and witness["state"] == contract["state"],
        "SAME_CALL_WITNESS_NOT_COMPLETE",
    )
    require(
        witness["boot_id"] == boot and witness["namespaces"] == mandatory_namespaces,
        "SAME_CALL_WITNESS_CONTEXT_CHANGED",
    )
    rows: list[dict[str, Any]] = witness["ancestry"]
    return rows


def admitted_verifier_rows(
    witness: dict[str, Any] | None,
    contract: dict[str, Any] | None,
    boot: str,
    mandatory_namespaces: dict[str, Any],
) -> list[dict[str, Any]]:
    """Admission only within existing resource30; later boundaries use live chain+owned timers."""
    if witness is None:
        raise ValueError("SAME_CALL_WITNESS_MISSING")
    rows = verifier_rows_for_context(witness, contract, boot, mandatory_namespaces)
    now = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    require(
        0 <= now - witness["read_mono_ns"] <= RESOURCE_NS,
        "SAME_CALL_WITNESS_OUTSIDE_RESOURCE_ADMISSION",
    )
    return rows


def verifier_chain_snapshot(
    probe: Any, rows: list[dict[str, Any]], active: Callable[[], None]
) -> list[dict[str, Any]]:
    """Recheck the COMPLETE chain: absent stays absent, live matches all producer fields."""
    result = []
    for wanted in rows:
        active()
        pid = wanted["pid"]
        if pid > 1:
            actual = probe.proc_record(pid)
        else:
            require(pid == 1, "WITNESS_CHAIN_PID")
            pidfd = directory = -1
            try:
                pidfd = os.pidfd_open(pid)
                directory = os.open("/proc/1", DIRECTORY)
                actual = probe.process_from_held(pid, pidfd, directory)
            finally:
                probe.close_all((directory, pidfd), sys.exception())
        if actual["state"] == "ABSENT_AT_READ":
            result.append({"pid": pid, "state": "ABSENT_AT_READ"})
        else:
            require(verifier_row_matches(actual, [wanted]), "WITNESS_CHAIN_CHANGED_OR_UNOBSERVED")
            result.append({"pid": pid, "state": "OBSERVED", "process": wanted})
    active()
    return result


def present_verifier_rows(snapshot: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row["process"] for row in snapshot if row["state"] == "OBSERVED"]
