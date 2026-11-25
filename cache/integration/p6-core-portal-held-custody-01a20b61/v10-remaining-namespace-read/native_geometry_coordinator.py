"""Fixed P6 metadata-only observation after its recorded partial namespace removal."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401, T201 -- Original bounded CACHE module interfaces and public metadata.
import json
from typing import Any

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


def _emit(phase: str, **fields: Any) -> None:
    print(json.dumps({"purpose": "FIXED_P6_READONLY_REMAINING_GEOMETRY", "phase": phase, **fields}))


def run(
    modules: dict[str, Any],
    expected: dict[str, Any],
    witness: dict[str, Any] | None,
    contract: dict[str, str],
) -> int:
    """No execute, retirement, restoration, marker recovery or namespace writes."""
    probe, core, namespace, original, geometry = (
        modules[name] for name in ("probe", "core", "namespace", "coordinator", "geometry")
    )
    owner = original.FixedDisposition(probe, core, namespace, expected, witness, contract)
    primary: BaseException | None = None
    report: dict[str, Any] | None = None
    try:
        owner.open()
        original.admitted_verifier_rows(
            witness,
            contract,
            expected["native_boot_id"],
            expected["native_namespaces"]["mandatory"],
        )
        owner.witness_admission_checked = True
        owner.kernel_guard()
        prefixes = _absent_prefixes(probe, owner.fast)
        basis = expected["public_records"]["data_before"]["public"]
        data_before = geometry.observe_restored_data(
            core, owner.parents["/"], owner.parents["/data"], basis, active=owner.fast
        )
        marker = probe.read_record(
            owner.base, "uncertainty.json", frozenset({"format", "run"}), uid=0
        )
        probe.require(
            marker["sha256"] == expected["public_records"]["uncertainty"]["sha256"],
            "READONLY_UNCERTAINTY_CHANGED",
        )
        limits_before = geometry.observe_limits(active=owner.fast)
        observed = geometry.observe_namespace(
            namespace, owner.base, uid=0, gid=0, active=owner.fast
        )
        owner.kernel_guard()
        _absent_prefixes(probe, owner.fast)
        data_after = geometry.observe_restored_data(
            core, owner.parents["/"], owner.parents["/data"], basis, active=owner.fast
        )
        marker_after = probe.read_record(
            owner.base, "uncertainty.json", frozenset({"format", "run"}), uid=0
        )
        probe.require(
            marker_after["sha256"] == marker["sha256"]
            and tuple(marker_after["stat"]) == tuple(marker["stat"]),
            "READONLY_MARKER_CHANGED_DURING_CAPTURE",
        )
        report = {
            "metadata_only": True,
            "namespace_removed": False,
            "prefixes_absent_before_and_after": prefixes,
            "restored_DATA_before": data_before,
            "restored_DATA_after": data_after,
            "marker_sha256": marker["sha256"],
            "marker_unchanged": True,
            "geometry": observed,
            "limits_before": limits_before,
            "limits_after": geometry.observe_limits(active=owner.fast),
            "previous_N1_pending_durability": True,
            "prior_durability_settlement": "UNOBSERVED_NOT_PERFORMED_BY_READ",
            "filesystem_mutations_or_fsync": 0,
            "current_boot_W_and_old_dead_owner_rechecked": True,
        }
    except BaseException as error:  # noqa: BLE001 -- Every failure must retire the actual owned FDs.
        primary = error
        try:
            _emit(
                "READONLY_GEOMETRY_REFUSED",
                error_type=type(error).__name__,
                errno=getattr(error, "errno", None),
                filesystem_mutations_or_fsync=0,
            )
        except BaseException as secondary:  # noqa: BLE001 -- Keep output failure secondary to the first error.
            prior = error.__cause__
            error.__cause__ = BaseExceptionGroup(
                "readonly evidence", ([prior] if prior else []) + [secondary]
            )
    finally:
        owner.close(primary)
    if primary is not None:
        raise primary
    _emit("READONLY_NAMESPACE_GEOMETRY_COMPLETE", report=report)
    return 0
