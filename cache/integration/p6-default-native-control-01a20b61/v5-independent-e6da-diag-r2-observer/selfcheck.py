"""Workflow-only Linux controls: real owned threads, no product/native/SSH calls."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import threading
from pathlib import Path
from types import ModuleType

WAIT = 30  # Current FUNCTIONAL_JOURNAL_WAIT_MS /1000, not a production horizon.


def load(path: Path, name: str) -> ModuleType:
    if path.resolve().parent != Path(__file__).resolve().parent:
        raise ValueError("Only the copied workflow module beside this control is supported")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class InterruptedJoin(threading.Thread):
    def __init__(self, release: threading.Event) -> None:
        super().__init__(target=lambda: release.wait(WAIT), daemon=False)
        self.joins = 0

    def join(self, timeout: float | None = None) -> None:
        self.joins += 1
        if self.joins == 1:
            raise KeyboardInterrupt("declared interruption of the owned join")
        super().join(timeout)


def interrupted_join(module: ModuleType) -> None:
    owner = module.LoadOwner("workflow-only", ModuleType("unused_no_remote_binding"))
    release = threading.Event()
    worker = InterruptedJoin(release)
    owner.thread = worker
    worker.start()
    try:
        caught = None
        try:
            owner.finish()
        except KeyboardInterrupt as error:
            caught = error
        if caught is None or owner.closed or not worker.is_alive():
            raise AssertionError("interrupted_join_published_retirement_before_confirmation")
        release.set()
        owner.__exit__(KeyboardInterrupt, caught, caught.__traceback__)
        if not owner.closed or worker.is_alive() or worker.joins < 2:
            raise AssertionError("exit_did_not_retry_and_confirm_owned_retirement")
    finally:
        release.set()
        threading.Thread.join(worker, WAIT)
        if worker.is_alive():
            raise RuntimeError("Control fixture's real thread did not retire")


def leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for item in error.exceptions for leaf in leaves(item)]
    return [error]


def secondary_write(module: ModuleType) -> None:
    owner = module.LoadOwner("workflow-only", ModuleType("unused_no_remote_binding"))
    initiating = ValueError("actual owned observation callback failed")
    previous = LookupError("existing observation cause")
    initiating.__cause__ = previous

    def observe() -> None:
        try:
            raise initiating
        except ValueError as error:
            owner.error = error

    worker = threading.Thread(target=observe, daemon=False)
    owner.thread = worker
    with tempfile.TemporaryDirectory(prefix="workflow-v5-", dir="/scratch") as temp:
        missing = Path(temp) / "gone"
        missing.mkdir()
        missing.rmdir()
        owner.output = missing
        worker.start()
        try:
            caught = None
            try:
                owner.finish()
            except BaseException as error:
                caught = error
            if caught is not initiating:
                raise AssertionError("metadata_write_failure_masked_the_original_observation")
            cause = caught.__cause__
            if cause is None or previous not in leaves(cause):
                raise AssertionError("existing_observation_cause_was_lost")
            if not any(isinstance(error, OSError) for error in leaves(cause)):
                raise AssertionError("actual_secondary_write_failure_was_discarded")
            if not owner.closed or worker.is_alive():
                raise AssertionError("owned_thread_retirement_not_confirmed")
        finally:
            threading.Thread.join(worker, WAIT)
            if worker.is_alive():
                raise RuntimeError("Control fixture's real observation thread did not retire")


def batch(path: Path, name: str) -> dict[str, object]:
    module = load(path, "workflow_lifetime_" + name)
    results = []
    for control in (interrupted_join, secondary_write):
        try:
            control(module)
        except BaseException as error:
            results.append({"name": control.__name__, "passed": False,
                            "error": type(error).__name__ + ": " + str(error)})
        else:
            results.append({"name": control.__name__, "passed": True})
    return {"results": results, "passed": sum(row["passed"] is True for row in results),
            "failed": sum(row["passed"] is False for row in results)}


def main() -> None:
    if len(sys.argv) not in (2, 3):
        raise ValueError("Use selfcheck.py CURRENT_MODULE [R1_MODULE]")
    current = batch(Path(sys.argv[1]), "current")
    report: dict[str, object] = {"scope": "WORKFLOW_ONLY_REAL_THREAD_LIFETIMES_NO_PRODUCT_NATIVE_SSH", "current": current}
    ok = current["passed"] == 2 and current["failed"] == 0
    if len(sys.argv) == 3:
        old = batch(Path(sys.argv[2]), "r1")
        report["original_R1"] = old
        ok = ok and old["failed"] == 2 and old["passed"] == 0
    print("WORKFLOW-V5-LIFETIME " + json.dumps(report, sort_keys=True))
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
