"""Mechanical adapters to the original Gate; no readiness or execute grant.

This CACHE module is compiled/static-checked only during preparation. Root must
bind current actual source review and qualifying B/required A independently.
"""

from __future__ import annotations

# ruff: noqa: INP001, SLF001 -- Existing original Gate and receipt are workflow modules.
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

HEAD = "c5933442f8b356c61652927e8dc1d6df5204de99"
PINS = (
    "linux_gate.py",
    "linux_si9_root_control.py",
    "linux_trade_portal_control.py",
    "linux_trade_portal_data.py",
    "linux_default_ca_control.py",
)


class _UTC(Protocol):
    def isoformat(self) -> str: ...


class Clock(Protocol):
    def now_utc(self) -> _UTC: ...


def verify_ready(_source: Path, _before: Mapping[str, Any]) -> None:
    """The delivered preparation is honestly unbound and refuses before effects."""
    raise RuntimeError(
        "HOLD: current whole-source review/closure and original normal-main qualifying "
        "B/required-A receipts are not bound. Component99/scoped34/static alone do not suffice."
    )


def verify_terminal(
    gate: ModuleType,
    frozen: Path,
    receipt: Mapping[str, Any],
    summary: Mapping[str, Any],
    guard: Mapping[str, Any],
) -> None:
    """Forward the actual report to its original judge, then retain host custody."""
    if Path(gate.ROOT).resolve() != frozen.resolve():
        raise RuntimeError("The original result judge must use the actual frozen source")
    pack = summary.get("pack")
    inputs = pack.get("role_inputs") if isinstance(pack, dict) else None
    if not isinstance(inputs, dict):
        raise TypeError("Missing original pack.role_inputs; retain the owned freeze")
    pins = {
        name: hashlib.sha256((frozen / "scripts" / name).read_bytes()).hexdigest() for name in PINS
    }
    failures = gate._trade_portal_control_module().findings(summary, inputs, pins)
    if (
        failures
        or summary.get("verdict") != "GREEN"
        or summary.get("qualification") != "NATIVE_TRADE_PORTAL_CONTROL_ONLY"
        or summary.get("findings") != []
        or summary.get("namespace_removed") is not True
        or inputs.get("head") != HEAD
        or guard.get("held") is not True
        or guard.get("head") != HEAD
        or guard.get("inputs") != inputs
        or receipt.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
        or receipt.get("exit") != 0
    ):
        raise RuntimeError(
            "Original native result/source/namespace is not clean terminal: " + repr(failures)
        )


def observe_load(gate: ModuleType, clock: Clock, phase: str, output: Path) -> dict[str, Any]:
    """Reuse the existing RouterLink+Clock fixed public read; no raw SSH or peak claim."""
    if phase not in {"before", "after"}:
        raise ValueError("Only the original before/after read is supported")
    link = gate.RouterLink.default("test")
    if link.target.name != "test" or link.target.host != "root@172.31.0.3":
        raise RuntimeError("The dedicated P6 target is required")
    started = clock.now_utc().isoformat()
    primary: BaseException | None = None
    code: int | None = None
    raw: str | None = None
    ended: str | None = None
    try:
        code, raw = link.remote("cat /proc/loadavg /proc/meminfo", cwd=output, timeout_s=15)
    except BaseException as error:  # noqa: BLE001 -- Retain original interruption until finally Clock read.
        primary = error
    finally:
        try:
            ended = clock.now_utc().isoformat()
        except BaseException as error:  # noqa: BLE001 -- Secondary metadata cannot mask the original failure.
            if primary is not None:
                primary.add_note(
                    "read-ended central Clock metadata unavailable: "
                    f"{type(error).__name__}: {error}"
                )
            else:
                primary = error
    if primary is not None:
        raise primary
    if code is None or raw is None or ended is None:
        raise RuntimeError("No original observation result; preserve evidence")
    value = {
        "scope": "PUBLIC_AT_READ_LOAD_AND_MEMORY_NOT_PEAK_OR_CAUSAL_PERFORMANCE",
        "phase": phase,
        "read_started_utc": started,
        "read_ended_utc": ended,
        "target": gate.target_record(link.target),
        "exit": code,
        "raw": raw,
    }
    with (output / ("load-memory-" + phase + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
    if code != 0:
        raise RuntimeError("Bounded official public-load observation failed")
    return value
