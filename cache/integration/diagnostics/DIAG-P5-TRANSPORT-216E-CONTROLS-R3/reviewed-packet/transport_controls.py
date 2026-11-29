"""Linux-only finite original-run transport controls; no actual SSH/Git/Docker/product tests.

The real pack, schema, result evaluator, process-owner and owned-cleanup code run
against temporary files. Only snapshot enumeration and the SSH/SCP runner are
fixture I/O adapters. Active-owner/cancellation fixtures own real Linux sessions.
All executable input pins are checked before imports. Runtime remains UNRUN.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch


CANDIDATE_SHA256 = "5e53917b9e816eb2937ac54bdf0e502cacd1299a53e53f5d5757578848a77fe9"
BASELINE_SHA256 = "b9906d16cb9d7c8c7e37dc37bf3eea54185c3aaee6b9c9b805ff288ed3dd315e"
G = B = None
LABEL = "SYNTHETIC-TRANSPORT"
RUN = LABEL + "-20261129T120000Z"
CHILD = "import os,signal; os.write(1,b'READY\\n'); signal.pause()"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("runner unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class Fixture:
    def __init__(self, case, gate):
        self.g = gate
        self.temp = tempfile.TemporaryDirectory(prefix="router-transport-control-")
        self.stack = contextlib.ExitStack()
        case.addCleanup(self.close)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.files = [*gate.IMAGE_LOCKS, "tests/unit/control/test_transport.py"]
        for name in self.files:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# SYNTHETIC_WORKFLOW_CONTROL_ONLY " + name, encoding="utf-8")
        self.output = self.root / "logs"
        self.output.mkdir()
        self.runs, self.scratch, self.private = (self.root / n for n in ("runs", "scratch", "private"))
        for path in (self.runs, self.scratch, self.private):
            path.mkdir()
        self.base = self.runs / RUN
        self.trace = []
        self.status = 255
        self.result_kind = "complete"
        self.job_change = None
        self.owner_change = False
        self.cancel_at = None
        self.start_error = None
        self.fetch_error = None
        self.owner = {"pgid": 2147483000, "leader_start": 1}
        self.process = None
        self.document = None
        self.stack.enter_context(patch.object(gate, "ROOT", self.source))
        self.stack.enter_context(patch.object(gate, "snapshot_files", self.snapshot_files))
        self.target = gate.RouterTarget("root@172.31.0.5", 22, "", "test3")
        self.link = gate.RouterLink(self.target, "SYNTHETIC-SSH", "SYNTHETIC-SCP", self.runner)
        self.job = gate.RouterJob("pytest", "B", ("tests/unit/control/test_transport.py",), target="test3")

    def close(self):
        try:
            self.retire_child()
        finally:
            self.stack.close()
            self.temp.cleanup()

    def snapshot_files(self, root):
        if Path(root) != self.source:
            raise AssertionError("snapshot outside owned fixture")
        return self.files

    def child(self):
        compile(CHILD, "<owned-transport-control-child>", "exec")
        self.process = subprocess.Popen([sys.executable, "-I", "-c", CHILD], stdout=subprocess.PIPE, start_new_session=True)
        if self.process.stdout.readline() != b"READY\n":
            raise AssertionError("owned child did not report readiness")
        self.owner = {"pgid": self.process.pid, "leader_start": self.g.process_start(self.process.pid)}

    def retire_child(self):
        if self.process is not None:
            if self.process.poll() is None:
                # Only this fixture's direct child/session, never an unknown process.
                self.process.kill()
            self.process.wait(timeout=15)
            if self.process.stdout is not None:
                self.process.stdout.close()

    def result(self):
        failed = self.result_kind == "failed"
        report = {"exit_status": int(failed), "outcomes": {"passed": 2, "failed": 1} if failed else {"passed": 3}, "failures": [{"id": "tests/unit/control/test_transport.py::test_synthetic", "kind": "failed", "lines": ["E SYNTHETIC FAILURE"]}] if failed else [], "skips": {}, "skip_ids": {}}
        return {"complete": self.result_kind != "partial", "machine": "x86_64" if self.result_kind == "wrong_machine" else "aarch64", "router": {"run": "FOREIGN-20261129T120000Z" if self.result_kind == "foreign_run" else RUN}, "steps": {"snapshot": {"exit": 0}, "venv": {"exit": 0}, "tree-B": {"exit": 0}, "install-B": {"exit": 0}, "pytest-B": {"exit": int(failed), "seconds": 0.2, "report": report}}, "fixture": "SYNTHETIC_WORKFLOW_CONTROL_NOT_NATIVE_CREDIT"}

    def runner(self, argv, *, cwd, timeout_s, log=None):
        argv, cwd = list(argv), Path(cwd)
        if argv[0] == "SYNTHETIC-SCP":
            source, destination = argv[-2:]
            if source.startswith("./"):
                self.trace.append(("upload", timeout_s))
                with tarfile.open(cwd / source) as saved:
                    saved.extractall(self.base, filter="data")
                self.document = json.loads((self.base / "job.json").read_text())
                write(self.base / "owner.json", self.owner)
                return 0, ""
            name = source.rsplit("/", 1)[-1]
            self.trace.append(("fetch:" + name, timeout_s))
            if self.cancel_at == "fetch":
                raise KeyboardInterrupt("SYNTHETIC explicit cancellation during fetch")
            if self.fetch_error is not None:
                raise self.fetch_error
            if name == "result.json":
                if self.result_kind == "missing":
                    return 1, "actual fixture result missing"
                write(cwd / destination, self.result())
                return 0, ""
            if name == "job.json" and self.job_change is not None:
                value = copy.deepcopy(self.document)
                self.job_change(value)
                write(cwd / destination, value)
                return 0, ""
            (cwd / destination).write_bytes((self.base / name).read_bytes())
            return 0, ""
        if argv[0] != "SYNTHETIC-SSH":
            raise AssertionError("unexpected real process boundary")
        command = argv[-1].removeprefix("export PATH=" + self.g.ROUTER_SYSTEM_PATH + " && ")
        if command == self.g.target_command():
            self.trace.append(("probe", timeout_s))
            return 0, self.g.TARGET_MARKER + "trader-test3 0\n"
        if command.startswith("exec setpriv --reuid=1000 "):
            self.trace.append(("mkrun", timeout_s))
            self.base.mkdir()
            return 0, RUN + "\n"
        if "router-clean" in command:
            self.trace.append(("clean", timeout_s))
            if self.owner_change:
                write(self.base / "owner.json", {"pgid": 2147482999, "leader_start": 2})
            expected = None
            if "--owner-pgid" in command:
                parsed = self.g._parser().parse_args(shlex.split(command)[4:])
                expected = {"pgid": parsed.owner_pgid, "leader_start": parsed.owner_start}
                digest = parsed.job_sha256
            else:
                digest = ""
            kwargs = {"runs": self.runs, "scratch": self.scratch, "private": self.private}
            if expected is not None:
                kwargs.update(expected_owner=expected, expected_job_sha256=digest)
            with contextlib.redirect_stdout(io.StringIO()):
                code = self.g.router_clean_main(RUN, **kwargs)
            return code, "SYNTHETIC official owner cleanup boundary"
        self.trace.append(("start", timeout_s))
        if self.cancel_at == "start":
            raise KeyboardInterrupt("SYNTHETIC explicit cancellation at start")
        if self.start_error is not None:
            raise self.start_error
        if log is not None:
            log.write_text("SYNTHETIC original transport exit " + str(self.status), encoding="utf-8")
        return self.status, "SYNTHETIC original SSH output, no fabricated result marker"

    def run(self):
        raw = io.BytesIO()
        observer = io.TextIOWrapper(raw, encoding="utf-8", write_through=True)
        try:
            with contextlib.redirect_stdout(observer):
                return self.g._router_run(self.link, LABEL, self.job, self.output)
        finally:
            observer.flush()
            self.observed_stdout = raw.getvalue()
            observer.detach()  # Keep the byte buffer open until capture is complete.
            raw.close()

    def kinds(self):
        return [name for name, timeout in self.trace]


class TransportControls(unittest.TestCase):
    def fixture(self, gate=None):
        return Fixture(self, gate or G)

    def test_01_original_missing255_cleanup_vulnerability_is_reproduced(self):
        h = self.fixture(B)
        h.result_kind = "missing"
        run, result, removed, counts = h.run()
        self.assertIsNone(result)
        self.assertTrue(removed)
        self.assertIn("clean", h.kinds())
        self.assertFalse(h.base.exists())
        # This proves the code vulnerability in the fixture, not the historical B2 cause.

    def test_02_actual_complete255_is_same_original_job_with_guarded_cleanup(self):
        h = self.fixture()
        run, result, removed, counts = h.run()
        self.assertEqual(run, RUN)
        self.assertTrue(removed)
        self.assertEqual(G.router_findings(h.job, result), [])
        self.assertEqual(h.kinds().count("mkrun"), 1)
        self.assertEqual(h.kinds().count("start"), 1)
        self.assertEqual(h.kinds().count("fetch:result.json"), 1)
        self.assertEqual(h.kinds()[-3:], ["fetch:job.json", "fetch:owner.json", "clean"])
        self.assertEqual(next(t for n, t in h.trace if n == "start"), G.ROUTER_BUDGETS["pytest"] + G.ROUTER_MARGIN_S)
        self.assertEqual(G.start_command(RUN, "pytest"), B.start_command(RUN, "pytest"))
        record = json.loads((h.output / "transport.json").read_text())
        self.assertEqual(record["ssh_exit"], 255)
        self.assertFalse(record["automatic_wait_or_relaunch"])
        self.assertFalse(h.base.exists())

    def test_03_missing_partial_and_expired_are_infra_and_preserved(self):
        for kind, status in (("missing", 255), ("partial", 255), ("complete", 124), ("complete", 137)):
            with self.subTest(kind=kind, status=status):
                h = self.fixture()
                h.result_kind, h.status = kind, status
                run, result, removed, counts = h.run()
                self.assertIsNone(result)
                self.assertFalse(removed)
                self.assertTrue(h.base.is_dir())
                self.assertNotIn("clean", h.kinds())
                self.assertEqual(h.kinds().count("start"), 1)
                self.assertEqual(h.kinds().count("fetch:result.json"), 1)

    def test_04_foreign_job_run_machine_and_changing_owner_refuse(self):
        mutations = [lambda h: setattr(h, "result_kind", "foreign_run"), lambda h: setattr(h, "result_kind", "wrong_machine"), lambda h: setattr(h, "job_change", lambda j: j.update(target="test2")), lambda h: setattr(h, "job_change", lambda j: j.update(args=["tests/foreign.py"])), lambda h: setattr(h, "job_change", lambda j: j.update(venv="f" * 64)), lambda h: setattr(h, "owner_change", True)]
        for mutate in mutations:
            h = self.fixture()
            mutate(h)
            run, result, removed, counts = h.run()
            self.assertIsNone(result)
            self.assertFalse(removed)
            self.assertTrue(h.base.is_dir())

    def test_05_active_original_owner_is_never_stopped_by_completion_cleanup(self):
        h = self.fixture()
        h.child()
        run, result, removed, counts = h.run()
        self.assertIsNone(result)
        self.assertFalse(removed)
        self.assertIsNone(h.process.poll())
        self.assertTrue(h.base.exists())

    def test_06_transport_exception_fetches_once_and_retains_primary(self):
        h = self.fixture()
        primary = G.InfraError("SYNTHETIC original transport timeout, no exit code")
        h.start_error = primary
        h.fetch_error = OSError(errno.EIO, "SYNTHETIC fetch refused")
        caught = None
        try:
            h.run()
        except BaseException as error:
            caught = error
        self.assertIs(caught, primary)
        self.assertIn("original-run result fetch: OSError:", "\n".join(primary.__notes__))
        self.assertEqual(h.kinds().count("fetch:result.json"), 1)
        self.assertNotIn("clean", h.kinds())
        self.assertTrue(h.base.exists())

    def test_07_explicit_cancel_at_start_or_fetch_retires_own_original_session(self):
        for boundary in ("start", "fetch"):
            with self.subTest(boundary=boundary):
                h = self.fixture()
                h.child()
                h.cancel_at = boundary
                with self.assertRaises(KeyboardInterrupt):
                    h.run()
                self.assertIn("clean", h.kinds())
                self.assertFalse(h.base.exists())
                self.assertEqual(h.process.wait(timeout=15), -signal.SIGTERM)

    def test_08_logger_and_read_errors_are_never_suppressed_as_observer_epipe(self):
        with open("/dev/full", "wb", buffering=0) as logger:
            with self.assertRaises(OSError) as caught:
                G._copy_stream(io.BytesIO(b"actual log bytes\n"), logger, echo=False)
            self.assertEqual(caught.exception.errno, errno.ENOSPC)
        primary = OSError(errno.EIO, "SYNTHETIC read error")
        class ReadFailure:
            def readline(self):
                raise primary
        with self.assertRaises(OSError) as caught:
            G._copy_stream(ReadFailure(), io.BytesIO(), echo=True)
        self.assertIs(caught.exception, primary)

    def test_09_actual_failed_native_test_stays_red_after255(self):
        h = self.fixture()
        h.result_kind = "failed"
        run, result, removed, counts = h.run()
        self.assertTrue(removed)
        findings = G.router_findings(h.job, result)
        self.assertTrue(findings)
        self.assertTrue(any("test_synthetic" in finding for finding in findings))
        self.assertEqual(result["steps"]["pytest-B"]["report"]["outcomes"]["failed"], 1)
        self.assertEqual(json.loads((h.output / "transport.json").read_text())["ssh_exit"], 255)


def main():
    global G, B
    if sys.platform != "linux":
        print(json.dumps({"status": "UNRUN-PENDING-LINUX"}))
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    args = parser.parse_args()
    try:
        for path, expected in ((args.candidate, CANDIDATE_SHA256), (args.baseline, BASELINE_SHA256)):
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise RuntimeError("runner input pin mismatch: " + str(path))
        sys.dont_write_bytecode = True
        B = load("transport_control_original", args.baseline)
        G = load("transport_control_candidate", args.candidate)
    except (OSError, RuntimeError) as error:
        print(json.dumps({"status": "REFUSED", "error": str(error)}))
        return 2
    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(TransportControls).run(result)
    complete = result.testsRun == 9 and not result.skipped
    success = complete and result.wasSuccessful()
    print(json.dumps({"schema": "router-original-transport-controls-v1", "status": "GREEN" if success else "RED", "classification": "SYNTHETIC_WORKFLOW_CONTROLS_ONLY_NOT_PRODUCT_NATIVE_OR_PHASE_ACCEPTANCE", "complete_control_suite": complete, "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped), "issues": [{"test": test.id(), "traceback": detail[-6000:]} for test, detail in [*result.failures, *result.errors]]}, separators=(",", ":")), flush=True)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
