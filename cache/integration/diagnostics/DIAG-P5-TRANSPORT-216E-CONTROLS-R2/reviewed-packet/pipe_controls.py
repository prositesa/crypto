"""Linux-only finite controls for loss of the optional SSH echo sink.

No product modules, Git, Docker or SSH run. Each tested part is one real bounded
stdlib child in its own session. Source pins are checked before runner imports.
The original runner is used only to reproduce its pipe-failure vulnerability.
All files/processes belong to an owned TemporaryDirectory. Runtime is UNRUN
until Root invokes this packet through the official Linux control runner.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch


CANDIDATE_SHA256 = "61570a2c1da6875d2456789f5443afd4e46750f737e8daac79874e1ecf5c3676"
BASELINE_SHA256 = "b9906d16cb9d7c8c7e37dc37bf3eea54185c3aaee6b9c9b805ff288ed3dd315e"
WAIT_S = 15
REAL_POPEN = subprocess.Popen
CANDIDATE = BASELINE = None
RUN = "PIPE-CONTROL-20261129T120000Z"

CHILD_PROGRAM = r'''
import json, os, sys
from pathlib import Path
sentinel, bulk, status, result = sys.argv[1:]
Path(sentinel + '.started').write_text(str(os.getpid()), encoding='utf-8')
os.write(1, b'begin\n')
for index in range(int(bulk)):
    os.write(1, (str(index).encode('ascii') + b':' + b'x' * 16384 + b'\n'))
os.write(1, b'LINUX-GATE-RESULT ' + result.encode('utf-8') + b'\n')
Path(sentinel).write_text(json.dumps({'pid': os.getpid(), 'status': int(status)}), encoding='utf-8')
raise SystemExit(int(status))
'''


def load_runner(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("pinned runner unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class TrackedPipe:
    def __init__(self, raw):
        self.raw = raw
        self.lines = 0
        self.interrupt_after_first = False

    def readline(self, *args):
        value = self.raw.readline(*args)
        self.lines += bool(value)
        if value and self.interrupt_after_first:
            self.interrupt_after_first = False
            # A real cancellation delivered only to this control process. Its
            # child owns another session and is retired by Children.close.
            os.kill(os.getpid(), signal.SIGINT)
        return value

    def __getattr__(self, name):
        return getattr(self.raw, name)


class TrackedProcess:
    def __init__(self, raw):
        self.raw = raw
        self.stdout = TrackedPipe(raw.stdout) if raw.stdout is not None else None
        self.wait_calls = 0

    def wait(self, timeout=None):
        self.wait_calls += 1
        return self.raw.wait(timeout=WAIT_S if timeout is None else min(timeout, WAIT_S))

    def __getattr__(self, name):
        return getattr(self.raw, name)


class Children:
    """Own-process I/O adapter; the tested drain/parser/wait code remains real."""

    def __init__(self):
        self.started = []

    def popen(self, argv, **kwargs):
        if any(p.raw.poll() is None for p in self.started):
            raise AssertionError("control attempted concurrent or repeated live child")
        kwargs["start_new_session"] = True
        process = TrackedProcess(REAL_POPEN(argv, **kwargs))
        self.started.append(process)
        return process

    def close(self):
        for process in self.started:
            # Only children created above are eligible for this bounded fixture cleanup.
            if process.raw.poll() is None:
                process.raw.kill()
            try:
                process.raw.wait(timeout=WAIT_S)
            finally:
                if process.stdout is not None and not process.stdout.closed:
                    process.stdout.close()


@contextlib.contextmanager
def closed_stdout(*, buffered: bool):
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    binary = os.fdopen(write_fd, "wb", buffering=8192 if buffered else 0)
    stream = io.TextIOWrapper(binary, encoding="utf-8", write_through=True)
    try:
        with patch.object(sys, "stdout", stream):
            yield stream
    finally:
        try:
            stream.close()
        except BrokenPipeError:
            pass  # The intentional fault is the output endpoint, not fixture cleanup.
        with contextlib.suppress(OSError):
            os.close(write_fd)


class PipeControls(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="native-pipe-control-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    @contextlib.contextmanager
    def children(self, gate):
        tracker = Children()
        try:
            # The Linux controls run as uid1000. The real child needs no UID broker;
            # only the privilege transition at process I/O is substituted.
            with patch.object(gate, "regain_root", lambda: None), patch.object(gate.subprocess, "Popen", tracker.popen):
                yield tracker
        finally:
            tracker.close()

    def argv(self, sentinel: Path, *, bulk=256, status=0, result=None):
        result = result if result is not None else {"steps": {"pytest-B": {"exit": status}}, "fixture": "SYNTHETIC_PIPE_CONTROL"}
        compile(CHILD_PROGRAM, "<bounded-pipe-control-child>", "exec")
        return [sys.executable, "-I", "-u", "-c", CHILD_PROGRAM, str(sentinel), str(bulk), str(status), json.dumps(result)]

    def test_01_original_runner_reproduces_abort_before_drain_and_wait(self):
        for buffered in (False, True):
            with self.subTest(endpoint="flush" if buffered else "write"):
                sentinel = self.root / ("baseline-flush" if buffered else "baseline-write")
                with self.children(BASELINE) as tracker:
                    with closed_stdout(buffered=buffered):
                        with self.assertRaises(BrokenPipeError):
                            BASELINE._run_child(self.argv(sentinel), dict(os.environ), self.root, ())
                    self.assertEqual(len(tracker.started), 1)
                    child = tracker.started[0]
                    self.assertEqual(child.wait_calls, 0, "original code unexpectedly reached wait")
                    self.assertEqual(child.stdout.lines, 1, "original code unexpectedly drained beyond the broken echo")
                    self.assertFalse(child.stdout.closed)
                    self.assertTrue(Path(str(sentinel) + ".started").is_file())

    def candidate_drain(self, buffered):
        sentinel = self.root / ("candidate-flush" if buffered else "candidate-write")
        expected = {"steps": {"pytest-B": {"exit": 0}}, "fixture": "SYNTHETIC_PIPE_CONTROL"}
        with self.children(CANDIDATE) as tracker:
            with closed_stdout(buffered=buffered):
                code, result, tail = CANDIDATE._run_child(self.argv(sentinel, result=expected), dict(os.environ), self.root, ())
            self.assertEqual((code, result), (0, expected))
            self.assertEqual(len(tracker.started), 1, "repair launched another child")
            child = tracker.started[0]
            self.assertEqual(child.wait_calls, 1)
            self.assertTrue(child.stdout.closed, "drained child pipe was not closed")
            self.assertEqual(child.raw.returncode, 0)
            self.assertEqual(json.loads(sentinel.read_text()), {"pid": child.pid, "status": 0})
            self.assertIn("255:", tail, "tail/result did not come from the original fully drained child")
            self.assertNotIn("LINUX-GATE-RESULT", tail)

    def test_02_broken_write_drains_same_real_child_and_report(self):
        self.candidate_drain(False)

    def test_03_broken_flush_drains_same_real_child_and_report(self):
        self.candidate_drain(True)

    def test_04_child_nonzero_exit_and_result_are_not_converted_to_success(self):
        sentinel = self.root / "nonzero"
        expected = {"steps": {"pytest-B": {"exit": 7}}, "fixture": "SYNTHETIC_PIPE_CONTROL_FAILURE"}
        with self.children(CANDIDATE) as tracker:
            with closed_stdout(buffered=False):
                code, result, tail = CANDIDATE._run_child(self.argv(sentinel, bulk=1, status=7, result=expected), dict(os.environ), self.root, ())
            self.assertEqual((code, result), (7, expected))
            self.assertEqual(len(tracker.started), 1)
            self.assertEqual(tracker.started[0].wait_calls, 1)
            self.assertTrue(tracker.started[0].stdout.closed)
            self.assertEqual(json.loads(sentinel.read_text())["status"], 7)

    def test_05_non_pipe_io_error_is_preserved_and_child_is_closed(self):
        sentinel = self.root / "full-endpoint"
        # A real Linux ENOSPC endpoint, not a mocked exception from the validator.
        binary = open("/dev/full", "wb", buffering=0)
        stream = io.TextIOWrapper(binary, encoding="utf-8", write_through=True)
        try:
            with self.children(CANDIDATE) as tracker:
                with patch.object(sys, "stdout", stream):
                    with self.assertRaises(OSError) as caught:
                        CANDIDATE._run_child(self.argv(sentinel, bulk=0), dict(os.environ), self.root, ())
                self.assertEqual(caught.exception.errno, errno.ENOSPC)
                self.assertEqual(len(tracker.started), 1)
                self.assertEqual(tracker.started[0].wait_calls, 0, "exception path blocked in candidate.wait")
                self.assertTrue(tracker.started[0].stdout.closed)
                # The original owner, represented by this fixture's finally,
                # retires only its known bounded child after the observation.
        finally:
            stream.close()

    def test_06_original_router_inner_publishes_real_result_and_releases_lock(self):
        gate = CANDIDATE
        tree, runs = self.root / "source", self.root / "runs"
        tree.mkdir()
        for name in gate.IMAGE_LOCKS:
            (tree / name).write_text("SYNTHETIC_PIPE_CONTROL " + name, encoding="utf-8")
        (tree / "fixture.txt").write_text("SYNTHETIC_PIPE_CONTROL", encoding="utf-8")
        base = runs / RUN
        base.mkdir(parents=True)
        job = gate.RouterJob("pytest", "A", ("tests/fixture_control.py",), target="test3")
        document = gate.job_document("PIPE-CONTROL", job, venv=gate.venv_key(tree))
        gate.write_pack(tree, [*gate.IMAGE_LOCKS, "fixture.txt"], base / gate.ROUTER_PACK, document)
        with tarfile.open(base / gate.ROUTER_PACK) as archive:
            archive.extractall(base, filter="data")
        scratch = self.root / "scratch"
        scratch.mkdir(mode=0o755)
        sentinel = self.root / "inner-child"
        child_result = {"machine": "aarch64", "fixture": "SYNTHETIC_WORKFLOW_CONTROL_NOT_NATIVE_ACCEPTANCE", "steps": {"install": {"exit": 0}, "pytest-A": {"exit": 0, "report": {"exit_status": 0, "outcomes": {"passed": 1}, "failures": [], "skips": {}}}}}

        def build(target, locks, environment):
            (target / "bin").mkdir(parents=True)
            return 0, "SYNTHETIC offline build boundary"

        def child(argv, environment, cwd, keep_fds):
            return gate._run_child(self.argv(sentinel, bulk=256, result=child_result), environment, cwd, keep_fds)

        side = gate.RouterSide(runs=runs, venvs=self.root / "venvs", scratch=scratch, private=self.root / "private", uid=os.getuid(), tester=os.getuid(), build=build, child=child, target=lambda expected: gate.target_problems("trader-test3", [], "0", expected=expected), drop=lambda uid: None)
        with self.children(gate) as tracker:
            with closed_stdout(buffered=True):
                code = gate.router_inner_main(RUN, side)
            self.assertEqual(code, gate.EXIT_GREEN)
            self.assertEqual(len(tracker.started), 1)
            self.assertEqual(tracker.started[0].wait_calls, 1)
            self.assertTrue(tracker.started[0].stdout.closed)
            actual = json.loads((base / gate.ROUTER_RESULT).read_text())
            self.assertTrue(actual["complete"])
            self.assertEqual(actual["steps"]["pytest-A"]["report"]["outcomes"], {"passed": 1})
            self.assertEqual(actual["steps"]["tree-A"]["files"], 3)
            self.assertEqual((runs / gate.ROUTER_LOCK_NAME).read_bytes(), b"")
            self.assertEqual(json.loads(sentinel.read_text())["pid"], tracker.started[0].pid)

    def test_07_sigint_escapes_without_wait_and_owner_retires_its_child(self):
        sentinel = self.root / "cancelled-child"
        with self.children(CANDIDATE) as tracker:
            original_popen = tracker.popen

            def cancelling_popen(argv, **kwargs):
                process = original_popen(argv, **kwargs)
                process.stdout.interrupt_after_first = True
                return process

            previous_handler = signal.signal(signal.SIGINT, signal.default_int_handler)
            try:
                with patch.object(CANDIDATE.subprocess, "Popen", cancelling_popen):
                    with self.assertRaises(KeyboardInterrupt):
                        CANDIDATE._run_child(self.argv(sentinel), dict(os.environ), self.root, ())
                self.assertEqual(len(tracker.started), 1)
                self.assertEqual(tracker.started[0].wait_calls, 0, "cancellation path blocked in candidate.wait")
                self.assertTrue(tracker.started[0].stdout.closed)
                self.assertTrue(Path(str(sentinel) + ".started").is_file())
            finally:
                signal.signal(signal.SIGINT, previous_handler)
        # Children.close is the owner boundary: it terminates/reaps its own
        # bounded process after the candidate has returned the cancellation.
        self.assertIsNotNone(tracker.started[0].raw.returncode)


def main():
    global CANDIDATE, BASELINE
    if sys.platform != "linux":
        print(json.dumps({"status": "UNRUN-PENDING-LINUX", "classification": "WORKFLOW_CONTROLS_ONLY"}))
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    args = parser.parse_args()
    try:
        for path, expected in ((args.candidate, CANDIDATE_SHA256), (args.baseline, BASELINE_SHA256)):
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise RuntimeError("runner source pin mismatch: " + str(path))
        # All runner pins are checked before importing either original or repaired code.
        sys.dont_write_bytecode = True
        BASELINE = load_runner("pipe_control_original_gate", args.baseline)
        CANDIDATE = load_runner("pipe_control_candidate_gate", args.candidate)
    except (OSError, RuntimeError) as error:
        print(json.dumps({"status": "REFUSED", "error": str(error), "classification": "WORKFLOW_CONTROL_INPUT_ONLY"}))
        return 2
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PipeControls)
    result = unittest.TestResult()
    suite.run(result)
    complete = result.testsRun == 7 and not result.skipped
    success = complete and result.wasSuccessful()
    print(json.dumps({"schema": "native-router-pipe-controls-v1", "status": "GREEN" if success else "RED", "classification": "SYNTHETIC_WORKFLOW_CONTROLS_ONLY_NOT_PRODUCT_NATIVE_OR_PHASE_ACCEPTANCE", "tests_run": result.testsRun, "complete_control_suite": complete, "failures": len(result.failures), "errors": len(result.errors), "skipped": len(result.skipped), "issues": [{"test": test.id(), "traceback": trace[-6000:]} for test, trace in [*result.failures, *result.errors]]}, separators=(",", ":")), flush=True)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
