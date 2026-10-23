"""SB-ARM x64 container entry point (cache only; never product code).

Derived from the closed ARM harness scope_stage_inner_linux_01a16039_v1.py so the x64 numbers are
taken the same way the ARM numbers were: read-only tree at /prototype, a private copy in the
/tmp tmpfs, one in-process ``pytest.main`` with the tree's own pyproject (addopts unchanged),
``-vv --tb=short --junitxml``, one selected node per container. Differences, all deliberate:
architecture amd64 (gate image b04f04597a1f), any pinned tree (not only the 981 one), and the
per-phase ``report.duration`` values are printed with the result.

v2 adds two load-robust observations: the CPU time (user + system, getrusage of this process)
spent inside the call phase, and /proc/loadavg of the Docker VM around the call (the shared host
was busy with other lanes' jobs during run-01, so wall time alone over-reads the x64 cost).

argv: leg (A|B), variant name, node id. /control/pins-<variant>.json: {relative path: sha256}.
"""

import base64
import hashlib
import json
import os
import resource
import platform
import shutil
import socket
import sys
import time
from pathlib import Path

leg, variant, node = sys.argv[1:]
assert leg in ("A", "B")
assert platform.python_version() == "3.14.8"
assert platform.machine() == "x86_64"
assert os.getuid() == os.getgid() == 1000
assert sys.flags.isolated and sys.dont_write_bytecode
assert sys.flags.utf8_mode == (0 if leg == "A" else 1)
assert os.environ["PYTHONUTF8"] == str(sys.flags.utf8_mode)
assert os.environ["HYPOTHESIS_PROFILE"] == "gate"
assert os.environ["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
assert leg != "B" or os.environ["TZ"] == "UTC"
interfaces = [name for _, name in socket.if_nameindex()]
assert interfaces == ["lo"], interfaces
status = {}
for line in Path("/proc/self/status").read_text().splitlines():
    if line.startswith(("CapEff:", "NoNewPrivs:")):
        key, value = line.split(":", 1)
        status[key] = value.strip()
assert status == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}, status


def fence(name: str, **extra: object) -> None:
    record = {"stage": name, "ns": time.monotonic_ns(), "leg": leg, "variant": variant, **extra}
    print("SBARM_FENCE " + json.dumps(record, sort_keys=True), flush=True)


fence("INNER_START")
pins = json.loads(Path(f"/control/pins-{variant}.json").read_bytes())


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_files(base: Path) -> set[str]:
    return {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()}


snapshot = Path("/prototype")
assert tree_files(snapshot) == set(pins)
assert {relative: sha(snapshot / relative) for relative in pins} == pins
root = Path("/tmp/source")
shutil.copytree(snapshot, root)
for path in root.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
assert {relative: sha(root / relative) for relative in pins} == pins
os.chdir(root)
sys.path[:0] = [str(root / "src"), str(root)]
fence("COPY_VERIFIED", files=len(pins))

import pytest  # noqa: E402


class Proof:
    def __init__(self) -> None:
        self.ids: list[str] = []
        self.phases: list[dict[str, object]] = []
        self.collection_errors: list[str] = []
        self.deselected: list[str] = []
        self.addopts: object = None
        self.call_cpu_s: float | None = None
        self.loadavg: dict[str, str] = {}

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):  # noqa: ANN001, ANN201
        self.loadavg["before_call"] = Path("/proc/loadavg").read_text().strip()
        before = resource.getrusage(resource.RUSAGE_SELF)
        yield
        after = resource.getrusage(resource.RUSAGE_SELF)
        self.loadavg["after_call"] = Path("/proc/loadavg").read_text().strip()
        self.call_cpu_s = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)

    def pytest_configure(self, config) -> None:  # noqa: ANN001
        self.addopts = config.getini("addopts")

    def pytest_collection_finish(self, session) -> None:  # noqa: ANN001
        self.ids = [item.nodeid for item in session.items]
        fence("COLLECTED", count=len(self.ids))

    def pytest_deselected(self, items) -> None:  # noqa: ANN001
        self.deselected.extend(item.nodeid for item in items)

    def pytest_collectreport(self, report) -> None:  # noqa: ANN001
        if report.failed:
            self.collection_errors.append(report.nodeid)

    def pytest_runtest_logreport(self, report) -> None:  # noqa: ANN001
        self.phases.append(
            {
                "nodeid": report.nodeid,
                "when": report.when,
                "outcome": report.outcome,
                "duration_s": report.duration,
                "longrepr": None if report.passed else str(report.longrepr)[-4000:],
            }
        )
        fence("PHASE_" + report.when.upper(), outcome=report.outcome, duration_s=report.duration)


proof = Proof()
requested = [
    "--rootdir=/tmp/source",
    "-c",
    "/tmp/source/pyproject.toml",
    "-vv",
    "--tb=short",
    "--junitxml=/tmp/report.xml",
    node,
]
fence("PYTEST_ENTER")
exit_code = int(pytest.main(requested, plugins=[proof]))
fence("PYTEST_RETURNED", pytest_exit=exit_code)
report = Path("/tmp/report.xml").read_bytes()
assert {relative: sha(root / relative) for relative in pins} == pins
fence("POST_HASH_DONE")
sound = (
    exit_code == 0
    and proof.ids == [node]
    and not proof.collection_errors
    and not proof.deselected
    and [row["when"] for row in proof.phases] == ["setup", "call", "teardown"]
    and all(row["outcome"] == "passed" for row in proof.phases)
)
result = {
    "leg": leg,
    "variant": variant,
    "node": node,
    "python": sys.version,
    "machine": platform.machine(),
    "network_interfaces": interfaces,
    "security_status": status,
    "pins_count": len(pins),
    "requested": requested,
    "addopts": proof.addopts,
    "pytest_exit": exit_code,
    "collected": proof.ids,
    "phases": proof.phases,
    "call_cpu_s": proof.call_cpu_s,
    "loadavg": proof.loadavg,
    "cpu_count_visible": os.cpu_count(),
    "collection_errors": proof.collection_errors,
    "deselected": proof.deselected,
    "sound_single_case_pass": sound,
    "junit_raw_base64": base64.b64encode(report).decode("ascii"),
    "junit_raw_sha256": hashlib.sha256(report).hexdigest(),
}
print("SBARM_X64_RESULT " + json.dumps(result, sort_keys=True), flush=True)
fence("RESULT_EMITTED")
raise SystemExit(exit_code if exit_code else (0 if sound else 92))
