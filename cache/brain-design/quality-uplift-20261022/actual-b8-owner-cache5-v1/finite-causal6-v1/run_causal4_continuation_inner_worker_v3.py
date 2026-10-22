"""Prepared causal one-case runner; not executed during preparation."""
import base64
import hashlib
import json
import os
import platform
import shutil
import socket
import sys
from pathlib import Path

case = json.loads(Path("/control/case.json").read_bytes())
pins = json.loads(Path("/control/source-pins.json").read_bytes())
assert sys.argv[1:] == [case["id"]]
assert platform.python_version() == "3.14.8" and platform.machine() == "x86_64"
assert os.getuid() == os.getgid() == 1000 and os.path.expanduser("~") == "/home/tester"
assert sys.flags.isolated and sys.dont_write_bytecode and sys.flags.utf8_mode == 0
assert os.environ["PYTHONUTF8"] == "0" and os.environ["LC_ALL"] == "C"
assert os.environ["HYPOTHESIS_PROFILE"] == "gate"
interfaces = [name for _, name in socket.if_nameindex()]
assert interfaces == ["lo"]
security = {}
for line in Path("/proc/self/status").read_text().splitlines():
    if line.startswith(("CapEff:", "NoNewPrivs:")):
        name, value = line.split(":", 1)
        security[name] = value.strip()
assert security == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
mounts = [line for line in Path("/proc/self/mountinfo").read_text().splitlines()
    if line.split()[4] in ("/", "/tmp", "/prototype", "/control")]
mount_by_path = {line.split()[4]: line.split()[5].split(",") for line in mounts}
assert len(mounts) == 4
assert all("ro" in mount_by_path[p] for p in ("/", "/prototype", "/control"))
assert "rw" in mount_by_path["/tmp"]
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
inventory = lambda path: {p.relative_to(path).as_posix(): sha(p) for p in sorted(path.rglob("*")) if p.is_file()}
snapshot = Path("/prototype")
assert len(pins) == 30 and inventory(snapshot) == pins
root = Path("/tmp/source")
shutil.copytree(snapshot, root)
for path in root.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
root.chmod(0o755)
assert inventory(root) == pins
os.chdir(root)
sys.path[:0] = [str(root / "src"), str(root)]
assert not any(name.startswith("trader") for name in sys.modules)

import pytest


class Reports:
    def __init__(self):
        self.ids = []
        self.phases = []
        self.collection_errors = []
        self.deselected = []
        self.config = {}
        self.markers = {}

    def pytest_configure(self, config):
        self.config = {"rootpath": str(config.rootpath), "inipath": str(config.inipath),
            "configured_addopts": config.getini("addopts")}

    def pytest_collection_finish(self, session):
        self.ids = [item.nodeid for item in session.items]
        self.markers = {item.nodeid: sorted(mark.name for mark in item.iter_markers()) for item in session.items}

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append(report.nodeid)

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)

    def pytest_runtest_logreport(self, report):
        self.phases.append({"nodeid": report.nodeid, "when": report.when,
            "outcome": report.outcome, "longrepr": None if report.passed else str(report.longrepr)})


reports = Reports()
requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "--confcutdir=/tmp/source",
    "-vv", "--tb=short", "--junitxml=/tmp/report.xml", case["nodeid"]]
before_arguments = list(requested)
exit_code = int(pytest.main(requested, plugins=[reports]))
conftest = sys.modules.get("tests.conftest")
assert conftest is not None and Path(conftest.__file__).resolve() == root / "tests/conftest.py"
assert conftest.PROJECT_ROOT == root and conftest.TESTS_ROOT == root / "tests"
assert sha(Path(conftest.__file__)) == pins["tests/conftest.py"]
from hypothesis import settings

assert settings.default.max_examples == 500
assert settings.default.derandomize is True and settings.default.database is None
assert reports.config["rootpath"] == str(root) and reports.config["inipath"] == str(root / "pyproject.toml")
assert all(sha(root / relative) == digest for relative, digest in pins.items())
assert inventory(snapshot) == pins
xml = Path("/tmp/report.xml").read_bytes()
print("B8_CAUSAL6_RESULT " + json.dumps({
    "case_id": case["id"], "selected_original_baseline_PASS_nodeid": case["nodeid"],
    "architecture": "amd64", "leg": "A", "python": sys.version, "machine": platform.machine(),
    "uid": os.getuid(), "gid": os.getgid(), "HOME": os.path.expanduser("~"),
    "LC_ALL": os.environ["LC_ALL"], "PYTHONUTF8": os.environ["PYTHONUTF8"],
    "utf8_mode": sys.flags.utf8_mode, "network_interfaces": interfaces,
    "security_status": security, "mountinfo_relevant": mounts,
    "mutant30_before_after_exact": True, "original_full_conftest_without_stub": True,
    "original_conftest_sha256": pins["tests/conftest.py"],
    "pytest_requested_before_config": before_arguments, "pytest_arguments_after_config": requested,
    "pytest_config": reports.config, "pytest_exit": exit_code,
    "collected_unique_nodeids": reports.ids, "phase_reports": reports.phases,
    "collection_errors": reports.collection_errors, "deselected": reports.deselected,
    "markers": reports.markers, "hypothesis_profile": "gate", "hypothesis_max_examples": 500,
    "hypothesis_database": None, "hypothesis_derandomized": True,
    "private_generated_paths": sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.relative_to(root).as_posix() not in pins),
    "original65_or_other_baseline_suite_rerun": False, "first_oracle_credit_not_classified_by_inner": True,
    "junit_raw_base64": base64.b64encode(xml).decode("ascii"),
    "junit_raw_sha256": hashlib.sha256(xml).hexdigest(),
}, sort_keys=True))
raise SystemExit(exit_code)
