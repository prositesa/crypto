"""One bounded public read and physical comparisons to its SAME-check witness."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Fixed CACHE bridge over original explicitly bound module APIs.
import json
import os
import re
import select
import sys
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

READ_NS = 2_000_000_000
HISTORICAL_UNKNOWN = ((6414, 33310753), (6416, 33310762))
LIFETIME_FIELDS = ("pid", "start_ticks", "ppid", "pgid", "session")
ID_WIDTH = 4


class BridgeRefusedError(ValueError):
    """Closed public reason; no raw exception messages or ownership conclusions."""


def require(ok: object, reason: str) -> None:
    if not ok:
        raise BridgeRefusedError(reason)


def active(timer: int) -> None:
    require(not select.select([timer], [], [], 0)[0], "BRIDGE_TOTAL_READ_DEADLINE")


def numeric(row: dict[str, Any]) -> dict[str, Any] | None:
    """Project actual probe samples to the official witness's public numeric shape."""
    if row.get("state") != "OBSERVED" or row.get("pidfd_terminal") is not False:
        return None
    credentials = row.get("credentials", {})
    if any(type(row.get(key)) is not int for key in LIFETIME_FIELDS):
        return None
    if any(
        type(credentials.get(key)) is not list
        or len(credentials[key]) != ID_WIDTH
        or any(type(value) is not int or value < 0 for value in credentials[key])
        for key in ("Uid", "Gid")
    ):
        return None
    return {
        **{key: row[key] for key in LIFETIME_FIELDS},
        "uid": credentials["Uid"],
        "gid": credentials["Gid"],
    }


def sample(row: dict[str, Any]) -> dict[str, Any]:
    projection = numeric(row)
    if projection is not None:
        return {"state": "OBSERVED", **projection}
    return {"pid": row.get("pid"), "state": row.get("state", "UNOBSERVED_CHANGED")}


def compare_lifetime(
    expected: dict[str, Any], before: dict[str, Any], after: dict[str, Any]
) -> dict[str, Any]:
    exact = numeric(before) == expected == numeric(after)
    return {
        "same_check_sample": expected,
        "before": sample(before),
        "after": sample(after),
        "physical_comparison": "EXACT_RECHECKED_NUMERIC_MATCH" if exact else "UNRESOLVED",
        "ownership_or_infrastructure_or_effect_grant": False,
    }


def compare_historical(
    pid: int, birth: int, before: dict[str, Any], after: dict[str, Any]
) -> dict[str, Any]:
    absent = before == after == {"pid": pid, "state": "ABSENT_AT_READ"}
    return {
        "pid": pid,
        "previous_birth": birth,
        "state": "FRESHLY_ABSENT_RECHECKED" if absent else "UNRESOLVED",
        "before": sample(before),
        "after": sample(after),
        "ownership_or_effect_grant": False,
    }


def boot_id(probe: Any) -> str:
    fd = os.open("/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        value = os.read(fd, 129).decode("ascii").strip()
        require(
            re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value),
            "BRIDGE_BOOT_UNOBSERVED",
        )
        return value
    finally:
        probe.close_all((fd,), sys.exception())


def capture(probe: Any, witness: dict[str, Any]) -> dict[str, Any]:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    try:
        os.timerfd_settime_ns(timer, initial=READ_NS, interval=0)
        started = time.monotonic_ns()  # noqa: TID251 -- Isolated system-Python public timestamp, matching the official witness producer.

        def read(call: Callable[[], Any]) -> Any:
            active(timer)
            value = call()
            active(timer)
            return value

        def process(pid: int) -> dict[str, Any]:
            active(timer)
            value: dict[str, Any] = probe.proc_record(pid)
            active(timer)
            return value

        # Original producer stays byte-held with its internal2s. Outer2s began FIRST.
        facts = read(probe.capture)
        rows = witness["ancestry"]  # Only the actual closed-parser check_target API object.
        require(len(rows) <= probe.ANCESTOR_LIMIT, "BRIDGE_WITNESS_BOUND")
        boot_before = read(lambda: boot_id(probe))
        namespace_before = read(probe._native_namespace_view)["mandatory"]  # noqa: SLF001 -- Exact reused public native namespace helper.
        require(boot_before == witness["boot_id"] == facts["native_boot_id"], "BRIDGE_BOOT_DIFFERS")
        require(
            namespace_before == witness["namespaces"] == facts["native_namespaces"]["mandatory"],
            "BRIDGE_MANDATORY_NAMESPACE_DIFFERS",
        )
        before = {row["pid"]: process(row["pid"]) for row in rows}
        historical_before = {pid: process(pid) for pid, _birth in HISTORICAL_UNKNOWN}
        after = {row["pid"]: process(row["pid"]) for row in rows}
        historical_after = {pid: process(pid) for pid, _birth in HISTORICAL_UNKNOWN}
        comparisons = []
        for row in rows:
            active(timer)
            comparisons.append(compare_lifetime(row, before[row["pid"]], after[row["pid"]]))
        historical = []
        for pid, birth in HISTORICAL_UNKNOWN:
            active(timer)
            historical.append(
                compare_historical(pid, birth, historical_before[pid], historical_after[pid])
            )
        matched = {
            row["same_check_sample"]["pid"]: row["same_check_sample"]
            for row in comparisons
            if row["physical_comparison"] == "EXACT_RECHECKED_NUMERIC_MATCH"
        }
        root_correspondence = []
        for row in facts["root_uid0_processes_at_read"]:
            active(timer)
            projection = numeric(row)
            exact = projection is not None and projection == matched.get(row["pid"])
            root_correspondence.append(
                {
                    "sample": sample(row),
                    "physical_comparison": "EXACT_RECHECKED_NUMERIC_MATCH"
                    if exact
                    else "UNRESOLVED",
                    "ownership_or_infrastructure_or_effect_grant": False,
                }
            )
        boot_after = read(lambda: boot_id(probe))
        namespace_after = read(probe._native_namespace_view)["mandatory"]  # noqa: SLF001 -- Exact reused public native namespace helper.
        require(
            boot_before == boot_after and namespace_before == namespace_after,
            "BRIDGE_CONTEXT_CHANGED",
        )
        active(timer)
        ended = time.monotonic_ns()  # noqa: TID251 -- Same isolated native public timestamp as the official witness.
        result = {
            "purpose": "READ_ONLY_SAME_CHECK_PHYSICAL_EVIDENCE_NOT_OWNERSHIP_OR_DISPOSITION",
            "state": "OBSERVED_NONATOMIC_RECHECKED",
            "incident_public_facts": facts,
            "same_check_witness": witness,
            "lifetime_comparisons": comparisons,
            "root_census_correspondence": root_correspondence,
            "historical_unknowns": historical,
            "boot_id": boot_after,
            "mandatory_namespaces": namespace_after,
            "read_started_mono_ns": started,
            "read_ended_mono_ns": ended,
            "outer_native_read_budget_ns": READ_NS,
            "original_capture_byte_held": True,
            "witness_mono_ns_is_recorded_not_a_cross_time_namespace_age_claim": True,
            "atomicity": "NONATOMIC_AT_READ_UNKNOWN_REMAINS_UNRESOLVED",
            "private_content_or_signal_or_flock_or_mutation_or_cleanup": False,
        }
        active(timer)
        return result
    finally:
        probe.close_all((timer,), sys.exception())


def run(probe: Any, witness: dict[str, Any]) -> int:
    try:
        value = capture(probe, witness)
    except BaseException as error:  # noqa: BLE001 -- Closed public refusal only; never expose raw proc/OS exception text.
        value = {
            "purpose": "READ_ONLY_SAME_CHECK_PHYSICAL_EVIDENCE_NOT_OWNERSHIP_OR_DISPOSITION",
            "state": "UNOBSERVED_REFUSED",
            "error_type": type(error).__name__,
            "errno": getattr(error, "errno", None),
            "reason": str(error)
            if isinstance(error, BridgeRefusedError)
            else "BRIDGE_READ_UNOBSERVED",
            "ownership_or_effect_grant": False,
        }
        try:
            sys.stdout.write(json.dumps(value, sort_keys=True) + "\n")
            sys.stdout.flush()
        except BaseException as output_error:  # noqa: BLE001 -- Preserve initiating refusal with output failure secondary.
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "bridge refusal output", ([prior] if prior else []) + [output_error]
            )
        return 3
    sys.stdout.write(json.dumps(value, sort_keys=True) + "\n")
    sys.stdout.flush()
    return 0
