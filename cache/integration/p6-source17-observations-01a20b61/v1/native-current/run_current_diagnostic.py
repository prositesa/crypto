"""Thin joined SOURCE4 binding; only Root executes the unchanged V11 native courier."""

from __future__ import annotations

# ruff: noqa: INP001, T201, SLF001 -- CACHE original workflow entry.
import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

A = Path(__file__).resolve().parent


def run(label: str) -> dict[str, object]:
    spec = importlib.util.spec_from_file_location(
        "p6_s17_current_binding", A / "current_binding.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Current metadata binding unavailable")
    adapter = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = adapter
    spec.loader.exec_module(adapter)
    courier = adapter.load_retained("native_courier.py", "p6_s17_original_courier")
    entry = adapter.load_retained("run_current_diagnostic.py", "p6_s17_original_load_owner")
    bindings = adapter.load_retained("native_bindings.py", "p6_s17_original_terminal")
    courier.HEAD = bindings.HEAD = adapter.HEAD
    courier.AREA = A
    courier.PAYLOAD_MAP = A / "PAYLOAD-REFERENCE-CURRENT.json"
    q = entry._load(adapter.C / "_wf/claude-85437152/qualify.py", "p6_s17_original_q")

    def terminal(
        frozen: Path, receipt: dict[str, Any], summary: dict[str, Any], guard: dict[str, Any]
    ) -> None:
        gate = entry._load(frozen / "scripts/linux_gate.py", "p6_s17_actual_frozen_gate")
        bindings.verify_terminal(gate, frozen, receipt, summary, guard)

    with entry.LoadOwner(label, bindings) as observer:
        result: dict[str, object] = courier.run(
            q,
            label,
            verify_ready=adapter.verify_ready,
            verify_terminal=terminal,
            observe_load=observer,
            project_timing=adapter.project_timing,
        )
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--label")
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({"mode": "PLAN_ONLY", "case": "core-trade-portal", "target": "test"}))
        return
    if not args.label:
        parser.error("Fresh original label required")
    print(json.dumps(run(args.label)))


if __name__ == "__main__":
    main()
