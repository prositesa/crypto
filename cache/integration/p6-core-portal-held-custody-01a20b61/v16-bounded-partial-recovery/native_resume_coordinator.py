"""Fixed remaining-namespace context; unbound by default, never repeat prefix/DATA work."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- Bounded CACHE interfaces to the original reviewed modules.
import os
import sys
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

NAMESPACE_NS = 2_000_000_000  # Original final namespace lifetime, never a new work chunk.
PREFIXES = (
    "/data/sb",
    "/data/portal",
    "/run/trader-portal",
    "/run/trader-core",
    "/run/trader-trade-portal-control",
)


def _absent_prefixes(probe: Any, active: Any) -> dict[str, Any]:
    result = {}
    for path in PREFIXES:
        active()
        row = probe.stat_leaf(path)
        probe.require(row == {"state": "ABSENT"}, "RESTORED_PROGRESS_PREFIX_NOT_ABSENT")
        result[path] = row
    return result


def arm_namespace_timer(timer: int, fresh: Callable[[], None]) -> None:
    """Never renew an expired resource lifetime into the original final2s phase."""
    fresh()
    os.timerfd_settime_ns(timer, initial=NAMESPACE_NS, interval=0)


def _restored_context(owner: Any, geometry: Any) -> dict[str, Any]:
    prefixes = _absent_prefixes(owner.probe, owner.fast)
    data = geometry.observe_restored_data(
        owner.core,
        owner.parents["/"],
        owner.parents["/data"],
        owner.expected["public_records"]["data_before"]["public"],
        active=owner.fast,
    )
    return {"prefixes_absent": prefixes, "restored_DATA": data}


def _marker(owner: Any) -> dict[str, Any]:
    marker: dict[str, Any] = owner.probe.read_record(
        owner.base, "uncertainty.json", frozenset({"format", "run"}), uid=0
    )
    owner.probe.require(
        marker["sha256"] == owner.expected["public_records"]["uncertainty"]["sha256"],
        "FINAL_UNCERTAINTY_CHANGED",
    )
    return marker


def _preflight(
    owner: Any, original: Any, geometry: Any
) -> tuple[dict[str, Any], dict[str, Any], Any]:
    owner.open()
    original.admitted_verifier_rows(
        owner.verifier_witness,
        owner.witness_contract,
        owner.expected["native_boot_id"],
        owner.expected["native_namespaces"]["mandatory"],
    )
    owner.witness_admission_checked = True
    owner.kernel_guard()
    before = _restored_context(owner, geometry)
    limits_before = geometry.observe_limits(active=owner.fast)
    marker = _marker(owner)
    plan: dict[str, Any] = owner.namespace.capture(owner.base, uid=0, gid=0, active=owner.fast)
    owner.phase = "HISTORICAL_NAMESPACE_DEBT"
    started = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    try:
        prepared = owner.namespace.settle_prior_debt(
            owner.base,
            plan,
            uid=0,
            gid=0,
            active=owner.fast,
            progress=owner.namespace_progress,
        )
    finally:
        owner.historical_debt_elapsed_ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC) - started
    owner.phase = "POST_PREPARATION_GUARDS"
    owner.kernel_guard()
    after = _restored_context(owner, geometry)
    marker_after = _marker(owner)
    owner.probe.require(
        marker_after["sha256"] == marker["sha256"]
        and tuple(marker_after["stat"]) == tuple(marker["stat"]),
        "RESUME_MARKER_CHANGED_DURING_PREFLIGHT",
    )
    owner.probe.require(
        owner.namespace.capture(owner.base, uid=0, gid=0, active=owner.fast) == plan,
        "NAMESPACE_CHANGED_BEFORE_FINAL_STAGE",
    )
    prepared.recheck(owner.base, uid=0, gid=0, active=owner.fast)
    return (
        plan,
        {
            "before_preparation": before,
            "after_preparation": after,
            "limits_before_preparation": limits_before,
            "historical_debt_elapsed_ns": owner.historical_debt_elapsed_ns,
            "historical_directory_syncs_confirmed": (
                owner.namespace_progress.confirmed_directory_syncs
            ),
        },
        prepared,
    )


def _remove_namespace(owner: Any, original: Any, plan: dict[str, Any], prepared: Any) -> int:
    # Same fresh resource30 -> final2s boundary as the original N1 transaction.
    prepared.recheck(owner.base, uid=0, gid=0, active=owner.fast)
    arm_namespace_timer(owner.timer, owner.fast)
    owner.phase = "NAMESPACE_ENTRIES"
    removed: int = owner.namespace.remove_entries(
        owner.base,
        plan,
        uid=0,
        gid=0,
        active=owner.fast,
        progress=owner.namespace_progress,
        prepared=prepared,
    )
    owner.kernel_guard()
    marker = _marker(owner)
    original.require(tuple(marker["stat"]) == plan["uncertainty.json"], "FINAL_MARKER_IDENTITY")
    owner.phase = "FINAL_MARKER_AND_NAMESPACE"
    owner.fast()
    os.unlink("uncertainty.json", dir_fd=owner.base)
    owner.marker_removed = True
    os.fsync(owner.base)
    original.require(
        owner.probe.identity(
            os.stat(original.RUN, dir_fd=owner.stage_parent, follow_symlinks=False)
        )[:2]
        == (original.DEV, original.INO),
        "FINAL_NAMESPACE_CHANGED",
    )
    owner.fast()
    os.rmdir(original.RUN, dir_fd=owner.stage_parent)
    owner.namespace_removed = True
    os.fsync(owner.stage_parent)
    try:
        os.stat(original.RUN, dir_fd=owner.stage_parent, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        raise ValueError("NAMESPACE_REMOVAL_UNPROVEN")
    return removed


def _retain_marker(owner: Any, original: Any) -> str:
    if owner.namespace_removed:
        return "NAMESPACE_REMOVED"
    if owner.base < 0:
        return "UNOBSERVED"
    try:
        os.stat("uncertainty.json", dir_fd=owner.base, follow_symlinks=False)
        return "PRESENT"  # noqa: TRY300 -- Same held namespace scope, no fallback effect.
    except FileNotFoundError:
        if not owner.marker_removed:
            return "MISSING_UNEXPECTEDLY"
    # Only recover this invocation's own last-step marker removal.
    original.require(
        owner.probe.identity(os.fstat(owner.base))[:2]
        == (original.DEV, original.INO)
        == owner.probe.identity(
            os.stat(original.RUN, dir_fd=owner.stage_parent, follow_symlinks=False)
        )[:2],
        "MARKER_RESTORE_SCOPE",
    )
    raw = owner.probe.canonical({"format": "linux-gate.role-uncertainty.v1", "run": original.RUN})
    fd = os.open(
        "uncertainty.json",
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o444,
        dir_fd=owner.base,
    )
    try:
        original.require(os.write(fd, raw) == len(raw), "MARKER_RESTORE_WRITE")
        os.fchmod(fd, 0o444)
        os.fsync(fd)
        os.fsync(owner.base)
    finally:
        owner.probe.close_all((fd,), sys.exception())
    return "RESTORED_AFTER_OWN_LAST_STEP_FAILURE"


def run(
    modules: dict[str, Any],
    expected: dict[str, Any],
    witness: dict[str, Any] | None,
    contract: dict[str, str],
    namespace_source_sha256: str | None = None,
) -> int:
    """Preparation HOLD precedes Root construction; host owns actual source/review binding."""
    if namespace_source_sha256 is None:
        raise RuntimeError("NAMESPACE_SOURCE_UNBOUND_HOLD_BEFORE_OPEN")
    probe, core, namespace, original, geometry = (
        modules[name] for name in ("probe", "core", "namespace", "coordinator", "geometry")
    )
    owner = original.FixedDisposition(probe, core, namespace, expected, witness, contract)
    primary: BaseException | None = None
    result: dict[str, Any] | None = None
    try:
        plan, context, prepared = _preflight(owner, original, geometry)
        original.emit(
            "RESUME_PREFLIGHT_COMPLETE",
            namespace_entries=len(plan),
            prefixes_and_DATA=context,
            previous_N1_pending_durability=True,
        )
        namespace_started = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        removed = _remove_namespace(owner, original, plan, prepared)
        final_context = _restored_context(owner, geometry)
        limits_after = geometry.observe_limits(active=owner.fast)
        namespace_elapsed = time.clock_gettime_ns(time.CLOCK_MONOTONIC) - namespace_started
        result = {
            "namespace_removed": True,
            "namespace_entries_removed": removed,
            "namespace_progress": owner.namespace_progress.public(),
            "namespace_source_sha256": namespace_source_sha256,
            "prefixes_and_DATA_before_namespace_effects": context,
            "prefixes_and_DATA_after_namespace_removed": final_context,
            "limits_after_namespace_removed": limits_after,
            "namespace_call_elapsed_ns_including_resource_recheck_and_final_context": (
                namespace_elapsed
            ),
            "previous_N1_pending_durability": True,
            "runner_lock_record_unchanged": True,
            "original_case_is_still_INFRA": True,
        }
    except BaseException as error:  # noqa: BLE001 -- Keep the actual primary and independent custody debts.
        primary = error
        try:
            marker = _retain_marker(owner, original)
        except BaseException as marker_error:  # noqa: BLE001 -- Preserve uncertainty restoration debt.
            marker = "RETENTION_UNCONFIRMED"
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "marker retention", ([prior] if prior else []) + [marker_error]
            )
        try:
            original.emit(
                "PARTIAL_OR_REFUSED",
                failed_phase=owner.phase,
                error_type=type(error).__name__,
                error=str(error),
                namespace_removed=owner.namespace_removed,
                uncertainty=marker,
                namespace_progress=owner.namespace_progress.public(),
                previous_N1_pending_durability=True,
                historical_debt_elapsed_ns=getattr(owner, "historical_debt_elapsed_ns", None),
                no_prefix_or_DATA_repeat_effects=True,
            )
        except BaseException as secondary:  # noqa: BLE001 -- Evidence failure cannot replace the original primary.
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "partial disposition evidence", ([prior] if prior else []) + [secondary]
            )
    finally:
        owner.close(primary)
    if primary is not None:
        raise primary
    original.emit("DISPOSITION_COMPLETE", result=result)
    return 0
