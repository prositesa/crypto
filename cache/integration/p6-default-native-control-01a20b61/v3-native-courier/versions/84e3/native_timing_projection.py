"""Pure observation projection of the ORIGINAL core-trade-portal Gate summary.

Contract read: 84e3b971d5864ccd61c4b4152a40ae9f27331a75, linux_gate.py
router_role_inner_main/router_role_main and default_ca_native_controls.py
owner_role/_connected_worker/_save_cancel_report/_issuer_transition/run_controls.

JSON pointer paths and raw values remain explicit. Derived intervals are signed
integer subtraction in the producer's original nanoseconds, without rounding,
clamping or conversion. The owner span includes the whole fixture watch and is
NOT isolated issuance/startup latency. No percentile, production budget, status,
verdict or acceptance is inferred. The original Gate remains the sole judge.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Standalone CACHE workflow helper, not an installed package.
from collections.abc import Mapping
from copy import deepcopy

_DEFAULT = ("root_control", "default_ca_control")
_OWNER = (*_DEFAULT, "owner")
_CANCEL = (*_DEFAULT, "inflight_cancel", "control")
_SOCKET = (*_CANCEL, "actual_worker_socket")
_STOP = (*_DEFAULT, "inflight_cancel", "issuer_stop")
_CONTINUE = (*_DEFAULT, "inflight_cancel", "issuer_continue")
_UNMEASURED = "UNMEASURED"


def _pointer(path: tuple[str, ...]) -> str:
    return "/" + "/".join(part.replace("~", "~0").replace("/", "~1") for part in path)


def _lookup(summary: Mapping[str, object], path: tuple[str, ...]) -> tuple[bool, object]:
    value: object = summary
    for name in path:
        if not isinstance(value, Mapping) or name not in value:
            return False, None
        value = value[name]
    return True, value


def _raw(summary: Mapping[str, object], path: tuple[str, ...]) -> dict[str, object]:
    present, value = _lookup(summary, path)
    return {
        "source_path": _pointer(path),
        "present": present,
        "measurement": "REPORTED" if present and value is not None else _UNMEASURED,
        # Preserve an explicitly reported null; absence is a separate fact.
        "value": deepcopy(value) if present else _UNMEASURED,
    }


def _difference(
    summary: Mapping[str, object],
    start_path: tuple[str, ...],
    end_path: tuple[str, ...],
    meaning: str,
) -> dict[str, object]:
    start_present, start = _lookup(summary, start_path)
    end_present, end = _lookup(summary, end_path)
    # This only permits integer subtraction; it is not native evidence validation.
    available = start_present and end_present and type(start) is int and type(end) is int
    value: object = _UNMEASURED
    if type(start) is int and type(end) is int and available:
        value = end - start
    return {
        "source_paths": [_pointer(start_path), _pointer(end_path)],
        "measurement": "DERIVED_FROM_REPORTED_NS" if available else _UNMEASURED,
        "value": value,
        "meaning": meaning,
    }


def project_timing(summary: Mapping[str, object]) -> dict[str, object]:
    """Copy native observations and derive only explicitly scoped raw NS differences.

    No file, clock, process, network, wheel or archive is read. Input objects are
    not mutated or aliased into the returned raw observations. Missing/null and
    non-integer clocks never become zero. Negative differences remain negative;
    the original Gate alone validates chronology, custody and qualification.
    """
    return {
        "scope": "original_summary_observations_only",
        "raw": {
            "source_head": _raw(summary, ("root_control", "source_head")),
            "owner_started_mono_ns": _raw(summary, (*_OWNER, "started_mono_ns")),
            "owner_terminal_mono_ns": _raw(summary, (*_OWNER, "terminal_mono_ns")),
            "certificate_not_after_ns": _raw(summary, (*_OWNER, "not_after_ns")),
            "inflight_cancel": _raw(summary, (*_DEFAULT, "inflight_cancel")),
            "worker_socket": _raw(summary, _SOCKET),
            "cancel_terminal_mono_ns": _raw(summary, (*_CANCEL, "terminal_mono_ns")),
            "issuer_stop": _raw(summary, _STOP),
            "issuer_continue": _raw(summary, _CONTINUE),
            "actual_target_caps": _raw(summary, (*_DEFAULT, "caps")),
        },
        "derived_ns": {
            "owner_watch_span": _difference(
                summary,
                (*_OWNER, "started_mono_ns"),
                (*_OWNER, "terminal_mono_ns"),
                "Whole Root fixture watch span including setup/services/restart/stop; "
                "not TLS issuance latency.",
            ),
            "socket_observation_to_cancel_terminal": _difference(
                summary,
                (*_SOCKET, "observed_mono_ns"),
                (*_CANCEL, "terminal_mono_ns"),
                "Same Root owner: connected-worker observation to its cancellation-report sample.",
            ),
            "original_job_horizon_remaining_at_socket_observation": _difference(
                summary,
                (*_SOCKET, "observed_mono_ns"),
                (*_SOCKET, "original_deadline_ns"),
                "Original absolute job horizon minus the actual socket-read clock; "
                "not elapsed latency.",
            ),
            "issuer_stop_to_continue_observation": _difference(
                summary,
                (*_STOP, "observed_mono_ns"),
                (*_CONTINUE, "observed_mono_ns"),
                "Same parent fixture: observed issuer stop to observed issuer continue.",
            ),
        },
        "original_step_seconds": {
            name: _raw(summary, ("steps", name, "seconds"))
            for name in ("snapshot", "root-control", "snapshot-after")
        },
        "preconditions_raw": {
            name: _raw(summary, (name,))
            for name in (
                "precondition_census",
                "precondition_census_before_mkrun",
                "precondition_census_comparison",
            )
        },
        "target_load": {
            "measurement": _UNMEASURED,
            "value": _UNMEASURED,
            "source_paths": [],
            "reason": (
                "Original84e3 core-trade-portal summary emits no load sample; "
                "external observations stay separate."
            ),
        },
    }
