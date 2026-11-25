"""Readonly bridge: genuine same-call W context, then unchanged public capture."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Fixed dynamic native CACHE observation module.
import os
import re
import sys
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable


def boot_id(probe: Any) -> str:
    descriptor = os.open(
        "/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        boot = os.read(descriptor, 129).decode("ascii").strip()
        probe.require(
            re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot), "CURRENT_BOOT"
        )
        return boot
    finally:
        probe.close_all((descriptor,), sys.exception())


def capture(
    probe: Any,
    verifier: Any,
    namespace_view: Callable[[], dict[str, Any]],
    witness: dict[str, Any] | None,
    contract: dict[str, str],
) -> dict[str, Any]:
    """No W-based exemptions: retain the original Root candidates and public facts."""
    probe.require(
        sys.platform == "linux"
        and os.uname().machine == "aarch64"
        and os.uname().nodename == "trader-test"
        and sys.version_info[:3] == (3, 14, 8),
        "FIXED_P6_NATIVE_PROFILE",
    )
    probe.require(os.getresuid() == os.getresgid() == (0, 0, 0), "ACTUAL_ROOT")
    timer = -1
    try:
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        os.timerfd_settime_ns(timer, initial=2_000_000_000, interval=0)

        def active() -> None:
            probe.active(timer)

        active()
        boot = boot_id(probe)
        namespace_before = namespace_view()
        rows = verifier.admitted_verifier_rows(
            witness, contract, boot, namespace_before["mandatory"]
        )
        before = verifier.verifier_chain_snapshot(probe, rows, active)
        facts: dict[str, Any] = probe.capture(parent_timer=timer)
        after = verifier.verifier_chain_snapshot(probe, rows, active)
        namespace_after = namespace_view()
        probe.require(boot_id(probe) == boot, "SAME_CALL_BOOT_CHANGED")
        probe.require(
            namespace_before == namespace_after == facts["native_namespaces"]
            and boot == facts["native_boot_id"],
            "SAME_CALL_OBSERVER_CONTEXT_CHANGED",
        )
        probe.require(before == after, "SAME_CALL_COMPLETE_CHAIN_CHANGED")
        active()
        facts["same_call_target_verifier"] = {
            "state": "COMPLETE_CHAIN_RECHECKED_AT_READ_ONLY",
            "before": before,
            "after": after,
            "present_numeric_rows_at_read": verifier.present_verifier_rows(after),
            "actual_boot_id": boot,
            "actual_mandatory_namespaces": namespace_after["mandatory"],
            "root_candidate_list_unchanged": True,
            "ownership_or_disposition_authority": False,
        }
        return facts
    finally:
        probe.close_all((timer,), sys.exception())
