"""Prepared only: root-released immutable private B8 NEW-module runner."""

import base64
import hashlib
import json
import os
import platform
import shutil
import socket
import sys
from collections import Counter
from pathlib import Path

leg, architecture = sys.argv[1:]
assert leg in ("A", "B") and architecture in ("amd64", "arm64")
assert platform.python_version() == "3.14.8"
assert platform.machine() == {"amd64": "x86_64", "arm64": "aarch64"}[architecture]
assert os.getuid() == os.getgid() == 1000 and os.path.expanduser("~") == "/home/tester"
assert sys.flags.isolated and sys.dont_write_bytecode
assert sys.flags.utf8_mode == (0 if leg == "A" else 1)
assert os.environ["PYTHONUTF8"] == str(sys.flags.utf8_mode)
assert os.environ["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
assert os.environ["HYPOTHESIS_PROFILE"] == "gate"
assert leg != "B" or os.environ["TZ"] == "UTC"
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
assert all("ro" in mount_by_path[path] for path in ("/", "/prototype", "/control"))
assert "rw" in mount_by_path["/tmp"]
plan = json.loads(Path("/control/runtime-plan.json").read_bytes())
pins = json.loads(Path("/control/runtime-input-pins.json").read_bytes())
group = next(item for item in plan["legs"] if item["architecture"] == architecture and item["leg"] == leg)
assert len(pins) == plan["runtime_input_files"] == 30
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
expected = lambda root: {relative: sha(root / relative) for relative in pins}
snapshot = Path("/prototype")
assert expected(snapshot) == pins
assert {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()} == set(pins)
root = Path("/tmp/source")
shutil.copytree(snapshot, root)
for path in root.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
assert expected(root) == pins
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
        self.markers = {}
        self.config = {}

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
requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml",
    "--confcutdir=/tmp/source", "-vv", "--tb=short", "--junitxml=/tmp/report.xml",
    *group["selectors"]]
requested_before = list(requested)
exit_code = int(pytest.main(requested, plugins=[reports]))
conftest = sys.modules.get("tests.conftest")
assert conftest is not None and Path(conftest.__file__).resolve() == root / "tests/conftest.py"
assert conftest.PROJECT_ROOT == root and conftest.TESTS_ROOT == root / "tests"
assert sha(Path(conftest.__file__)) == pins["tests/conftest.py"]
from hypothesis import settings

assert settings.default.max_examples == 500
assert settings.default.derandomize is True and settings.default.database is None
assert reports.config["rootpath"] == str(root)
assert reports.config["inipath"] == str(root / "pyproject.toml")
assert expected(root) == pins and expected(snapshot) == pins
assert {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()} == set(pins)
family_counts = Counter(node.split("[", 1)[0] for node in reports.ids)
module_counts = Counter(node.split("::", 1)[0] for node in reports.ids)
sound = (exit_code == 0 and not reports.collection_errors and not reports.deselected
    and len(reports.ids) == len(set(reports.ids)) == group["expected_cases"]
    and reports.ids == group["expected_nodeids"]
    and dict(family_counts) == group["expected_family_case_counts_from_AST_and_prior_actual_IDs"]
    and dict(module_counts) == group["expected_module_case_counts_from_AST_and_prior_actual_IDs"]
    and reports.phases == [{"nodeid": node, "when": phase, "outcome": "passed", "longrepr": None}
        for node in reports.ids for phase in ("setup", "call", "teardown")])
xml = Path("/tmp/report.xml").read_bytes()
generated = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
    if p.is_file() and p.relative_to(root).as_posix() not in pins)
result = {"leg": leg, "architecture": architecture, "cohort": group["cohort"], "python": sys.version,
    "machine": platform.machine(), "uid": os.getuid(), "gid": os.getgid(),
    "HOME": os.path.expanduser("~"), "LC_ALL": os.environ["LC_ALL"],
    "LANG": os.environ.get("LANG"), "TZ": os.environ.get("TZ"),
    "PYTHONUTF8": os.environ["PYTHONUTF8"], "utf8_mode": sys.flags.utf8_mode,
    "network_interfaces": interfaces, "security_status": security, "mountinfo_relevant": mounts,
    "source30_before_after_exact": True, "candidate29_raw_exact": True,
    "original_full_conftest_without_stub": True, "original_conftest_sha256": pins["tests/conftest.py"],
    "PROJECT_ROOT": str(conftest.PROJECT_ROOT), "pytest_requested_before_config": requested_before,
    "pytest_arguments_after_config": requested, "pytest_config": reports.config,
    "pytest_exit": exit_code, "collected_unique_nodeids": reports.ids, "phase_reports": reports.phases,
    "collection_errors": reports.collection_errors, "deselected": reports.deselected,
    "markers": reports.markers, "observed_family_case_counts": dict(family_counts),
    "observed_module_case_counts": dict(module_counts), "all_selected_passed_no_skips_errors": sound,
    "hypothesis_profile": "gate", "hypothesis_max_examples": 500, "hypothesis_database": None,
    "hypothesis_derandomized": True, "property_examples_claimed": False,
    "original_52_139_87_suites_rerun": False, "private_generated_paths": generated,
    "junit_raw_base64": base64.b64encode(xml).decode("ascii"),
    "junit_raw_sha256": hashlib.sha256(xml).hexdigest()}
print("B8_OWNER_NEW_MODULE_RESULT " + json.dumps(result, sort_keys=True))
raise SystemExit(exit_code if exit_code else (0 if sound else 92))
