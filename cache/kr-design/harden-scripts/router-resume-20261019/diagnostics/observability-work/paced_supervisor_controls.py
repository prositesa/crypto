"""Pure supervisor protocol controls; no Docker, container or pipeline execution."""
from __future__ import annotations

import ast
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TARGET = HERE / "run_paced_pipeline.py"
spec = importlib.util.spec_from_file_location("paced_supervisor_under_review", TARGET)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def identity_case():
    vendor = {name: {"sha256": str(index) * 64, "bytes": 100 + index,
                     "literal_variant_matches": ["reviewed-literal"]}
              for index, name in enumerate(module.IDENTITY_FILES, 1)}
    value = {"schema": "paced-runtime-identity-v1", "version": "3.14.8 (synthetic protocol control)",
             "version_info": [3, 14, 8, "final", 0], "executable": "/usr/local/bin/python",
             "implementation": {"name": "cpython", "version": [3, 14, 8, "final", 0],
                                "cache_tag": "cpython-314"},
             "python_implementation": "CPython", "os_name": "posix", "sys_platform": "linux",
             "system": "Linux", "machine": "x86_64",
             "websockets": {"version": "17.2", "file": "/vendor/websockets/__init__.py",
                 "client_file": "/vendor/websockets/asyncio/client.py",
                 "source_files": {name: {"path": "/vendor/websockets/" + name,
                     "sha256": fact["sha256"], "bytes": fact["bytes"]} for name, fact in vendor.items()}}}
    return value, {"os": "linux", "architecture": "amd64"}, vendor


class ProtocolControls(unittest.TestCase):
    def test_literal_local_endpoints_are_preserved_without_normalization(self):
        for value in ("npipe:////./pipe/docker_engine", "npipe:////./pipe/dockerDesktopLinuxEngine",
                      "npipe:////./pipe/Custom-1.2_local", "unix:///var/run/docker.sock",
                      "unix:///run/user/1000/docker.sock"):
            with self.subTest(value=value):
                self.assertEqual(module.validate_local_endpoint(value), value)

    def test_remote_and_ambiguous_endpoints_are_refused(self):
        remote = "npipe:////other-host/pipe/docker_engine"
        self.assertTrue(remote.startswith(("npipe://", "unix://")))  # historical bug trigger
        bad = [remote, "npipe:////localhost/pipe/docker_engine", "npipe://user@./pipe/docker_engine",
               "npipe:////user@./pipe/docker_engine", "npipe:////./pipe/a/b", "npipe:////./pipe/",
               "npipe:////./pipe/..", "npipe:////%2e/pipe/docker_engine", "npipe:////./pipe/a%2fb",
               "npipe:////./pipe/docker_engine?x=1", "npipe:////./pipe/docker_engine#x",
               "npipe:////./pipe/docker_engine\\other", "npipe://\\\\.\\pipe\\docker_engine",
               "unix://other-host/var/run/docker.sock", "unix://user@host/var/run/docker.sock",
               "unix://relative", "unix:/var/run/docker.sock", "unix:////var/run/docker.sock",
               "unix:///var/../run/docker.sock", "unix:///var/./run/docker.sock",
               "unix:///var/run/a%2fb.sock", "unix:///var/run/docker.sock?x", "unix:///var/run/docker.sock#x",
               "unix:///var/run/docker.sock\n", " unix:///var/run/docker.sock", "unix:///var/run/a b.sock",
               "tcp://127.0.0.1:2375", "ssh://localhost", "https://localhost", None, 1, True,
               "npipe:////./pipe/" + "x" * 4096]
        for value in bad:
            with self.subTest(value=repr(value)[:120]):
                with self.assertRaises(ValueError):
                    module.validate_local_endpoint(value)

    def test_runtime_identity_protocol_has_positive_and_wrong_identity_controls(self):
        original, image, vendor = identity_case()
        self.assertEqual(module.runtime_identity_errors(original, image, vendor), [])
        mutations = [("version_info", [3, 14, 7, "final", 0]), ("version", "3.14.7 wrong"),
                     ("python_implementation", "PyPy"), ("os_name", "nt"),
                     ("sys_platform", "win32"), ("system", "Windows"),
                     ("machine", "aarch64"), ("executable", "python"), ("schema", "other")]
        for key, changed in mutations:
            value = copy.deepcopy(original)
            value[key] = changed
            with self.subTest(field=key):
                self.assertTrue(module.runtime_identity_errors(value, image, vendor))
        for key, changed in (("name", "pypy"), ("cache_tag", "cpython-313"),
                             ("version", [3, 14, 8, "candidate", 1])):
            value = copy.deepcopy(original)
            value["implementation"][key] = changed
            self.assertTrue(module.runtime_identity_errors(value, image, vendor))
        for key, changed in (("version", "17.1"), ("file", "/outside/websockets/__init__.py"),
                             ("client_file", "/outside/client.py")):
            value = copy.deepcopy(original)
            value["websockets"][key] = changed
            self.assertTrue(module.runtime_identity_errors(value, image, vendor))
        for key, changed in (("sha256", "f" * 64), ("bytes", 99), ("path", "/outside/version.py")):
            value = copy.deepcopy(original)
            value["websockets"]["source_files"]["version.py"][key] = changed
            self.assertTrue(module.runtime_identity_errors(value, image, vendor))
        value = copy.deepcopy(original)
        del value["websockets"]["source_files"]["version.py"]
        self.assertTrue(module.runtime_identity_errors(value, image, vendor))
        self.assertTrue(module.runtime_identity_errors(None, image, vendor))
        self.assertTrue(module.runtime_identity_errors(original, {"os": "windows", "architecture": "amd64"}, vendor))

    def test_identity_argv_keeps_same_pinned_isolation_and_no_pipeline_command(self):
        supervisor = object.__new__(module.Supervisor)  # no receipt or process construction
        supervisor.nonce = "control-owner"
        supervisor.names = {arm: "control-" + arm for arm in ("identity", "baseline", "observed")}
        supervisor.docker_prefix = ["docker", "--host", "npipe:////./pipe/docker_engine"]
        identity = supervisor.container_argv("identity") + ["-c", module.RUNTIME_IDENTITY_PROGRAM]
        baseline = supervisor.argv("baseline")
        for argv in (identity, baseline):
            self.assertEqual(argv[:3], supervisor.docker_prefix)
            self.assertIn(module.IMAGE, argv)
            for option in ("--pull=never", "--network=none", "--read-only", "-I", "-B"):
                self.assertIn(option, argv)
            self.assertEqual(argv.count("--mount"), 3)
            self.assertTrue(all("readonly" in argv[i + 1] for i, token in enumerate(argv) if token == "--mount"))
            self.assertIn(module.OWNER_LABEL + "=control-owner", argv)
        self.assertEqual(identity[identity.index("--name") + 1], "control-identity")
        self.assertEqual(identity[-2], "-c")
        self.assertNotIn("--seconds", identity)
        self.assertNotIn("xv_observed_replay.py", identity[-1])
        ast.parse(identity[-1])  # syntax only; does not run or import the vendor program
        self.assertEqual(baseline[baseline.index("--seconds") + 1], "120")
        self.assertEqual(baseline[baseline.index("--guard-root") + 1], "/repo/.cache/recorder")


def main():
    started = datetime.now(timezone.utc).isoformat()
    source_before = hashlib.sha256(TARGET.read_bytes()).hexdigest()
    stream = io.StringIO()
    with patch.object(module.subprocess, "Popen", side_effect=AssertionError("daemon/process call forbidden in pure controls")) as popen:
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ProtocolControls))
        process_calls = popen.call_count
    source_after = hashlib.sha256(TARGET.read_bytes()).hexdigest()
    receipt = {"schema": "paced-supervisor-pure-controls-v1", "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(), "host_python": sys.version,
        "supervisor_sha256_before": source_before, "supervisor_sha256_after": source_after,
        "control_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "tests": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
        "skipped": len(result.skipped), "process_calls": process_calls, "output": stream.getvalue(),
        "scope": "Pure source protocol controls only; synthetic identity JSON is not an actual runtime identity. No daemon/container/benchmark/router executed.",
        "passed": result.wasSuccessful() and process_calls == 0 and source_before == source_after}
    path = HERE / ("paced-supervisor-controls-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(receipt, handle, indent=2)
        handle.write("\n")
    print(json.dumps({"receipt": str(path), "passed": receipt["passed"], "tests": result.testsRun,
                      "failures": len(result.failures), "errors": len(result.errors), "process_calls": process_calls}))
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
