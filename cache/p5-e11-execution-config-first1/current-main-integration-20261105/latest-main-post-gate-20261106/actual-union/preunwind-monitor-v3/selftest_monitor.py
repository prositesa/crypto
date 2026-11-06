"""Isolated stdlib DATA only. Never imports project code, pytest or native fixtures."""

import ast
import importlib.util
import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

path = Path(__file__).with_name("monitor_core.py")
spec = importlib.util.spec_from_file_location("_stdlib_monitor_data", path)
assert spec and spec.loader
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


class DataWriter:
    def __init__(self, timeout=1):
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.timeout = timeout

    def call(self, operation):
        future = self.executor.submit(self._work, operation)
        return future.result(timeout=self.timeout)

    def _work(self, operation):
        return operation()

    def close(self):
        self.executor.shutdown(wait=True)


def audit_failure():
    seen = [0]

    def audit(event, _ignored_arguments):
        if event == "sys.monitoring.register_callback":
            seen[0] += 1
            if seen[0] == 3:
                raise RuntimeError("PUBLIC_DATA_AUDIT_REFUSAL")

    sys.addaudithook(audit)
    monitor = core.Monitor(DataWriter)
    try:
        monitor.start()
    except RuntimeError:
        pass
    else:
        raise AssertionError("audit refusal must remain visible")
    assert seen[0] >= 3
    assert sys.monitoring.get_tool(core.TOOL) is None
    assert monitor.claimed is False
    assert monitor.report()["successful_start"] is False
    assert monitor.report()["completeness"] == "UNKNOWN"
    assert monitor.report()["events"] == []
    print(json.dumps({"audit_partial_setup_cleanup": True}))


def run():
    assert sys.version_info[:2] == (3, 14)
    assert sys.monitoring.get_tool(core.TOOL) is None
    completed = []

    # API boundary probe, never used by the real monitor's local masks.
    sys.monitoring.use_tool_id(core.TOOL, "data-api-probe")
    try:
        try:
            sys.monitoring.set_local_events(core.TOOL, DataWriter.call.__code__,
                                            sys.monitoring.events.PY_UNWIND)
        except ValueError:
            local_unwind = "REJECTED"
        else:
            local_unwind = "UNDOCUMENTED_ACCEPTANCE_NOT_USED"
    finally:
        sys.monitoring.free_tool_id(core.TOOL)

    writer = DataWriter()
    monitor = core.Monitor(DataWriter)
    try:
        monitor.start()
        assert sys.monitoring.get_events(core.TOOL) == sys.monitoring.events.PY_UNWIND
        local = sys.monitoring.get_local_events(core.TOOL, DataWriter.call.__code__)
        assert local & sys.monitoring.events.PY_UNWIND == 0

        def public_operation():
            return "PUBLIC_RETURN_SENTINEL_MUST_NOT_APPEAR"

        assert writer.call(public_operation) == "PUBLIC_RETURN_SENTINEL_MUST_NOT_APPEAR"
        assert writer.call(public_operation) == "PUBLIC_RETURN_SENTINEL_MUST_NOT_APPEAR"
    finally:
        writer.close()
        monitor.close()
    report = monitor.report()
    assert report["completeness"] == "BOUNDED_EVENTS", report
    assert report["open_spans"] == 0
    assert sys.monitoring.get_tool(core.TOOL) is None
    assert "PUBLIC_RETURN_SENTINEL" not in json.dumps(report)
    assert {event["token"] for event in report["events"]} == {1, 2}
    for token in (1, 2):
        events = [e for e in report["events"] if e["token"] == token]
        assert any(e["event"] == "SUBMIT_CALL" for e in events)
        assert any(e["event"] == "BIND_FUTURE" for e in events)
        assert any(e["lane"] == "WORKER" and e["event"] == "START" for e in events)
        assert any(e["lane"] == "WORKER" and e["event"] == "RETURN" for e in events)
        assert all(type(e["thread_cpu_ns"]) is int for e in events)
        assert [e["monotonic_ns"] for e in events] == sorted(e["monotonic_ns"] for e in events)
    completed.append("frame-local-binding-future-native-return-privacy-sequential-token")

    # Native timeout while actual callback is still blocked, before teardown joins.
    entered, release = threading.Event(), threading.Event()
    writer, monitor = DataWriter(0.03), core.Monitor(DataWriter)
    try:
        monitor.start()

        def blocked():
            entered.set()
            release.wait(5)

        try:
            writer.call(blocked)
        except TimeoutError:
            assert entered.is_set()
        else:
            raise AssertionError("DATA callback must remain blocked")
    finally:
        release.set()
        writer.close()
        monitor.close()
    events = monitor.report()["events"]
    unwind = next(e for e in events if e["lane"] == "CALLER" and e["event"] == "UNWIND")
    start = next(e for e in events if e["lane"] == "WORKER" and e["event"] == "START")
    end = next(e for e in events if e["lane"] == "WORKER" and e["event"] == "RETURN")
    assert unwind["exception_class"] == "builtins.TimeoutError"
    assert unwind["future_state"] == "RUNNING"
    assert start["monotonic_ns"] <= unwind["monotonic_ns"] <= end["monotonic_ns"]
    assert monitor.report()["completeness"] == "BOUNDED_EVENTS", monitor.report()
    completed.append("global-unwind-before-join-running-callback-not-commit")

    # Native queue blocked first: the submitted observed operation has not begun.
    gate, entered = threading.Event(), threading.Event()
    writer, monitor = DataWriter(0.03), core.Monitor(DataWriter)
    blocker = writer.executor.submit(lambda: (entered.set(), gate.wait(5)))
    assert entered.wait(2)
    try:
        monitor.start()
        try:
            writer.call(public_operation)
        except TimeoutError:
            pass
        else:
            raise AssertionError("queued DATA operation must time out")
    finally:
        gate.set()
        blocker.result(timeout=2)
        writer.close()
        monitor.close()
    events = monitor.report()["events"]
    unwind = next(e for e in events if e["lane"] == "CALLER" and e["event"] == "UNWIND")
    start = next(e for e in events if e["lane"] == "WORKER" and e["event"] == "START")
    assert unwind["future_state"] == "PENDING"
    assert start["monotonic_ns"] > unwind["monotonic_ns"]
    completed.append("pending-at-timeout-later-worker-start-identity")

    writer, monitor = DataWriter(), core.Monitor(DataWriter)
    original = RuntimeError("PUBLIC_EXCEPTION_MESSAGE_MUST_NOT_APPEAR")
    try:
        monitor.start()

        def raises():
            raise original

        try:
            writer.call(raises)
        except RuntimeError as observed:
            assert observed is original
        else:
            raise AssertionError("original exception identity lost")
    finally:
        writer.close()
        monitor.close()
    assert sum(e["event"] == "UNWIND" for e in monitor.events) == 2
    assert "PUBLIC_EXCEPTION_MESSAGE" not in json.dumps(monitor.report())
    assert not any(e["lane"] == "WORKER" and e["event"] == "RETURN" for e in monitor.events)
    completed.append("callback-unwind-versus-return-original-error-identity-privacy")

    writer, monitor = DataWriter(), core.Monitor(DataWriter, limit=2)
    try:
        monitor.start()
        assert writer.call(public_operation) == "PUBLIC_RETURN_SENTINEL_MUST_NOT_APPEAR"
    finally:
        writer.close()
        monitor.close()
    assert len(monitor.events) <= 2 and monitor.report()["completeness"] == "UNKNOWN"
    completed.append("bounded-overflow-unknown")

    writer, monitor = DataWriter(), core.Monitor(DataWriter)
    try:
        monitor.start()
        with monitor.lock:
            assert writer.call(public_operation) == "PUBLIC_RETURN_SENTINEL_MUST_NOT_APPEAR"
    finally:
        writer.close()
        monitor.close()
    assert monitor.dropped and monitor.report()["completeness"] == "UNKNOWN"
    completed.append("nonblocking-buffer-contention-does-not-block-producer")

    sys.monitoring.use_tool_id(core.TOOL, "owned-by-data-other")
    try:
        refused = core.Monitor(DataWriter)
        try:
            refused.start()
        except core.MonitoringUnavailableError:
            pass
        else:
            raise AssertionError("busy tool stolen")
        refused.close()
        assert refused.report()["successful_start"] is False
        assert refused.report()["completeness"] == "UNKNOWN"
        assert refused.report()["events"] == []
        assert sys.monitoring.get_tool(core.TOOL) == "owned-by-data-other"
    finally:
        sys.monitoring.free_tool_id(core.TOOL)
    completed.append("busy-tool-refused-no-steal")

    # A second tool's disabled location must stay disabled: never restart_events().
    other = 3
    assert sys.monitoring.get_tool(other) is None
    count = [0]

    def signal_operation():
        return None

    def other_callback(code, _offset):
        if code is signal_operation.__code__:
            count[0] += 1
            return sys.monitoring.DISABLE
        return None

    sys.monitoring.use_tool_id(other, "data-other-disabled")
    try:
        sys.monitoring.register_callback(other, sys.monitoring.events.PY_START, other_callback)
        sys.monitoring.set_local_events(other, signal_operation.__code__, sys.monitoring.events.PY_START)
        signal_operation()
        assert count == [1]
        monitor = core.Monitor(DataWriter)
        monitor.start()
        monitor.close()
        signal_operation()
        assert count == [1]
        assert sys.monitoring.get_tool(other) == "data-other-disabled"
        assert sys.monitoring.get_local_events(other, signal_operation.__code__) == sys.monitoring.events.PY_START
    finally:
        sys.monitoring.free_tool_id(other)
    completed.append("other-tool-disabled-location-and-mask-preserved")

    # Concurrent reuse cannot be attributed by guessed queue order.
    writer = DataWriter(timeout=2)
    gate = threading.Event()
    blocked = writer.executor.submit(lambda: gate.wait(3))
    results = []

    def reused_operation():
        return 9

    monitor = core.Monitor(DataWriter)
    monitor.start()
    callers = [threading.Thread(target=lambda: results.append(writer.call(reused_operation)))
               for _ in range(2)]
    try:
        for caller in callers:
            caller.start()
        # DATA harness observes its own diagnostic rows, never product internals.
        for _ in range(1000):
            if sum(bool(row["submitted"]) for row in monitor.admissions) == 2:
                break
            threading.Event().wait(0.001)
        assert sum(bool(row["submitted"]) for row in monitor.admissions) == 2
        gate.set()
        blocked.result(timeout=2)
        for caller in callers:
            caller.join(timeout=2)
            assert not caller.is_alive()
        assert results == [9, 9]
    finally:
        gate.set()
        for caller in callers:
            caller.join(timeout=2)
        writer.close()
        monitor.close()
    assert monitor.report()["ambiguous_identity"] is True
    assert monitor.report()["completeness"] == "UNKNOWN"
    assert not any(e["lane"] == "WORKER" for e in monitor.report()["events"])
    completed.append("concurrent-identical-operation-never-guessed-by-queue-order")

    # Execute only the actual pure classifier AST in stdlib DATA, no pytest/project imports.
    adapter = ast.parse(Path(__file__).with_name("uid_writer_monitor.py").read_text(encoding="utf-8"))
    classifier = next(node for node in adapter.body
                      if isinstance(node, ast.FunctionDef) and node.name == "_classification")
    namespace = {}
    exec(compile(ast.Module(body=[classifier], type_ignores=[]), "actual-diagnostic-classifier", "exec"), namespace)
    classify = namespace["_classification"]
    assert classify(failed=True, unavailable=True, events=[]) == "FAILED_CONTEXT_UNKNOWN"
    assert classify(failed=True, unavailable=False, events=[]) == "FAILED_CONTEXT_UNKNOWN"
    partial = [{"event": "START"}]
    assert classify(failed=True, unavailable=True, events=partial) == "FAILED_CONTEXT_UNKNOWN"
    assert partial == [{"event": "START"}]
    assert classify(failed=True, unavailable=False, events=partial) == "FAILED_CONTEXT_OBSERVED"
    assert classify(failed=False, unavailable=False, events=partial) == "NONREPRODUCTION_CONTEXT_UNKNOWN"
    completed.append("actual-classifier-empty-unavailable-partial-never-observed-complete")

    # Native tool ownership changed by an independent DATA actor: do not free it.
    monitor = core.Monitor(DataWriter)
    monitor.start()
    sys.monitoring.free_tool_id(core.TOOL)
    sys.monitoring.use_tool_id(core.TOOL, "replacement-data-owner")
    try:
        monitor.close()
        assert sys.monitoring.get_tool(core.TOOL) == "replacement-data-owner"
        assert monitor.report()["cleanup_failed"] is True
        assert monitor.report()["completeness"] == "UNKNOWN"
    finally:
        sys.monitoring.free_tool_id(core.TOOL)
    completed.append("lost-tool-ownership-does-not-free-replacement")

    child = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                            "--audit-failure"], capture_output=True, timeout=20)
    assert child.returncode == 0, child.stdout + child.stderr
    assert json.loads(child.stdout) == {"audit_partial_setup_cleanup": True}
    completed.append("partial-registration-audit-refusal-always-cleans-owned-state")
    assert sys.monitoring.get_tool(core.TOOL) is None
    print(json.dumps({"status": "ISOLATED_STDLIB_DATA_SELFTEST_ONLY", "python": sys.version.split()[0],
                      "local_unwind_probe": local_unwind, "cases": completed,
                      "project_or_native_gate_accepted": False}, sort_keys=True))


if __name__ == "__main__":
    if sys.argv[1:] == ["--audit-failure"]:
        audit_failure()
    else:
        assert sys.argv[1:] == []
        run()
