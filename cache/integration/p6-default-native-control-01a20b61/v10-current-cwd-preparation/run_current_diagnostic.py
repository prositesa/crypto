"""One fixed original native diagnostic; no product route or controller is added."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- CACHE orchestration of original workflow modules.
import argparse
import importlib.util
import json
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".claude/worktrees/p6-phase-join-01a20b61"
HEAD = "12ff07ffcd71791b1d4dc32b4490254f241fb7f4"


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class LoadOwner:
    """Own one bounded metadata observer; the original Gate owns all native work."""

    def __init__(self, label: str, bindings: ModuleType) -> None:
        self.frozen = C / ".cache/integration/frozen" / label
        self.label, self.bindings = label, bindings
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.error: BaseException | None = None
        self.closed = self.delivered = self.sampled = False
        self.metadata_written = False
        self.finish_attempt = 0
        self.output: Path | None = None
        self.gate: ModuleType | None = None
        self.clock: Any = None

    def __enter__(self) -> Self:
        return self

    def _observer_state(self) -> tuple[Path, ModuleType]:
        if self.output is None or self.gate is None:
            raise RuntimeError("Metadata observer has no owned output")
        return self.output, self.gate

    def _during(self) -> None:
        try:
            while not self.stop.wait(0.5):
                logs = list((C / ".cache/linux-gate" / self.label).glob("run-*/root-role.log"))
                if logs:
                    output, gate = self._observer_state()
                    self.bindings.observe_load(gate, self.clock, "during", output)
                    self.sampled = True
                    (output / "during-stage.json").write_text(
                        json.dumps(
                            {
                                "stage": "ORIGINAL_ROOT_ROLE_LOG_CREATED",
                                "log": str(logs[0]),
                                "not_peak_or_isolated_latency": True,
                            }
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                    return
        except BaseException as error:  # noqa: BLE001 -- Transfer actual observer failure to its owner.
            self.error = error

    def finish(self) -> None:
        self.stop.set()
        failures: list[BaseException] = []
        if self.error is not None and not self.delivered:
            failures.append(self.error)
        if not self.closed:
            try:
                # Original remote read is15s; existing functional wait is30s.
                # A failed/interrupted join remains retryable from __exit__.
                if self.thread is not None:
                    self.thread.join(45)
                    if self.thread.is_alive():
                        _retirement_unknown()
                self.closed = True
            except BaseException as error:  # noqa: BLE001 -- Preserve incomplete retirement for retry.
                failures.append(error)
        if (
            self.error is not None
            and not self.delivered
            and all(error is not self.error for error in failures)
        ):
            failures.append(self.error)
        if self.output is not None and not self.sampled and not self.metadata_written:
            self.finish_attempt += 1
            try:
                (self.output / f"during-unmeasured-{self.finish_attempt}.json").write_text(
                    json.dumps(
                        {
                            "measurement": "UNMEASURED",
                            "retirement_confirmed": self.closed,
                            "error": None
                            if self.error is None
                            else f"{type(self.error).__name__}: {self.error}",
                            "not_zero_or_peak": True,
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                self.metadata_written = True
            except BaseException as error:  # noqa: BLE001 -- Recording is independent of original failure.
                failures.append(error)
        if failures:
            if any(error is self.error for error in failures):
                self.delivered = True
            _raise_lifetime_failures(failures)

    def __exit__(self, _kind: object, primary: BaseException | None, _traceback: object) -> None:
        try:
            self.finish()
        except BaseException as error:
            if primary is None:
                raise
            _raise_lifetime_failures([primary, error])

    def __call__(self, phase: str, output: Path) -> object:
        if phase == "before":
            self.output = output
            self.gate = _load(SOURCE / "scripts/linux_gate.py", "p6_v5_load_original_gate")
            self.clock = self.gate.source_clock(SOURCE)
            value = self.bindings.observe_load(self.gate, self.clock, phase, output)
            self.thread = threading.Thread(target=self._during, daemon=False)
            self.thread.start()
            return value
        if phase != "after" or self.gate is None:
            raise ValueError("Only the fixed before/after ownership callbacks are supported")
        self.finish()
        return self.bindings.observe_load(self.gate, self.clock, phase, output)


def run(label: str) -> dict[str, object]:
    """Root calls this after consuming the actual component evidence; one job only."""
    if HEAD == "UNBOUND":
        raise RuntimeError("V10_FUTURE_CARRIER_UNBOUND_HOLD_BEFORE_ANY_EFFECT")
    hold = json.loads((A / "PREPARATION-HOLD.json").read_bytes())
    if hold["actual_retirement_result_supplied"] is not True:
        raise RuntimeError("V10_TARGET_CUSTODY_HELD_BEFORE_ANY_EFFECT")
    q = _load(C / "_wf/claude-85437152/qualify.py", "p6_v5_original_qualify")
    courier = _load(A / "native_courier.py", "p6_v5_original_courier")
    ready = _load(A / "component_ready.py", "p6_v5_component_ready")
    bindings = _load(A / "native_bindings.py", "p6_v5_native_bindings")
    timing = _load(A / "native_timing_projection.py", "p6_v5_native_timing")

    def terminal(
        frozen: Path, receipt: dict[str, Any], summary: dict[str, Any], guard: dict[str, Any]
    ) -> None:
        gate = _load(frozen / "scripts/linux_gate.py", "p6_v5_actual_frozen_gate")
        bindings.verify_terminal(gate, frozen, receipt, summary, guard)

    with LoadOwner(label, bindings) as observer:
        result: dict[str, object] = courier.run(
            q,
            label,
            verify_ready=ready.verify_ready,
            verify_terminal=terminal,
            observe_load=observer,
            project_timing=timing.project_timing,
        )
        return result


def _retirement_unknown() -> None:
    raise RuntimeError("Owned bounded load observer retirement unconfirmed")


def _raise_lifetime_failures(failures: list[BaseException]) -> None:
    primary, *secondary = failures
    if secondary:
        if primary.__cause__ is not None:
            secondary.insert(0, primary.__cause__)
        raise primary from BaseExceptionGroup("owned load observer retirement", secondary)
    raise primary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--label")
    args = parser.parse_args()
    if not args.execute:
        print(
            json.dumps(
                {
                    "mode": "PLAN_ONLY",
                    "head": HEAD,
                    "case": "core-trade-portal",
                    "target": "test",
                    "ordinary_qualification_or_phase": False,
                }
            )
        )
        return
    if not args.label:
        parser.error("A fresh owned label is required")
    print(json.dumps(run(args.label)))


if __name__ == "__main__":
    main()
