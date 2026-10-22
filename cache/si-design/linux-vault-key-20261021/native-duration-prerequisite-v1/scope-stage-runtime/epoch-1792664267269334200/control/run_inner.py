"""Guarded container entry point; preparation reads/parses this file without running it."""
import base64
import hashlib
import json
import locale
import os
import platform
import shutil
import socket
import sys
import time
from pathlib import Path

leg, architecture, cohort = sys.argv[1:]
assert leg in ("A", "B") and architecture == "arm64" and cohort in ("NEW43", "CLOCK", "HYG", "SCOPE", "SUPPRESS")
assert platform.python_version() == "3.14.8"
assert platform.machine() == {"amd64": "x86_64", "arm64": "aarch64"}[architecture]
assert os.getuid() == os.getgid() == 1000
assert os.path.expanduser("~") == "/home/tester"
assert sys.flags.isolated and sys.dont_write_bytecode
assert sys.flags.utf8_mode == (0 if leg == "A" else 1)
assert os.environ["PYTHONUTF8"] == str(sys.flags.utf8_mode)
assert os.environ["HYPOTHESIS_PROFILE"] == "gate"
assert os.environ["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
assert leg != "B" or os.environ["TZ"] == "UTC"
interfaces = [name for _, name in socket.if_nameindex()]
assert interfaces == ["lo"]
status = {}
for line in Path("/proc/self/status").read_text().splitlines():
    if line.startswith(("CapEff:", "NoNewPrivs:")):
        key, value = line.split(":", 1)
        status[key] = value.strip()
assert status == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
mounts = [line for line in Path("/proc/self/mountinfo").read_text().splitlines()
          if line.split()[4] in ("/", "/tmp", "/prototype", "/control")]
assert len(mounts) == 4
mount_by_path = {line.split()[4]: line.split()[5].split(",") for line in mounts}
assert all("ro" in mount_by_path[path] for path in ("/", "/prototype", "/control"))
assert "rw" in mount_by_path["/tmp"]
plan = json.loads(Path("/control/runtime-plan.json").read_bytes())
group = next(g for g in plan["cohorts"] if g["leg"] == leg and g["architecture"] == architecture and g["cohort"] == cohort)
pins = json.loads(Path("/control/runtime-source981-pins.json").read_bytes())
assert len(pins) == 981


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_files(base):
    return {relative: sha(base / relative) for relative in pins}


snapshot = Path("/prototype")
assert expected_files(snapshot) == pins
assert {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()} == set(pins)
root = Path("/tmp/source")
shutil.copytree(snapshot, root)
for path in root.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
assert expected_files(root) == pins
os.chdir(root)
sys.path[:0] = [str(root / "src"), str(root)]

import pytest


class Proof:
    def __init__(self):
        self.ids = []
        self.reports = []
        self.collection_errors = []
        self.deselected = []
        self.item_markers = {}
        self.pytest_config = {}

    def pytest_configure(self, config):
        self.pytest_config = {"rootpath": str(config.rootpath), "inipath": str(config.inipath),
                              "configured_addopts": config.getini("addopts")}

    def pytest_collection_finish(self, session):
        self.ids = [item.nodeid for item in session.items]
        self.item_markers = {item.nodeid: sorted(mark.name for mark in item.iter_markers())
                             for item in session.items}

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append(report.nodeid)

    def pytest_runtest_logreport(self, report):
        self.reports.append({"nodeid": report.nodeid, "when": report.when, "outcome": report.outcome,
                             "longrepr": None if report.passed else str(report.longrepr)})


def _stage(name, pytest_exit=None):
    assert name in ("PYTEST_ENTER", "PYTEST_RETURNED", "CONFIG_CHECKS_ENTER", "CONFIG_CHECKS_DONE",
        "WRITABLE_981_HASH_ENTER", "WRITABLE_981_HASH_DONE", "READONLY_981_HASH_ENTER", "READONLY_981_HASH_DONE",
        "XML_READ_ENTER", "XML_READ_DONE", "RESULT_BUILD_ENTER", "RESULT_BUILD_DONE", "RESULT_EMITTED")
    print("DURATION_SCOPE_STAGE_FENCE " + json.dumps({"stage": name,
        "tool_monotonic_ns": time.monotonic_ns(), "architecture": architecture,
        "leg": leg, "pytest_exit": pytest_exit}, sort_keys=True), flush=True)


proof = Proof()
requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "-vv", "--tb=short",
             "--junitxml=/tmp/report.xml", *group["selectors"]]
requested_before = list(requested)
_stage("PYTEST_ENTER")
exit_code = int(pytest.main(requested, plugins=[proof]))
_stage("PYTEST_RETURNED", exit_code)
_stage("CONFIG_CHECKS_ENTER")
conftest = sys.modules.get("tests.conftest")
assert conftest is not None
assert Path(conftest.__file__).resolve() == root / "tests/conftest.py"
assert conftest.PROJECT_ROOT == root and conftest.TESTS_ROOT == root / "tests"
assert sha(Path(conftest.__file__)) == pins["tests/conftest.py"]
from hypothesis import settings

assert settings.default.max_examples == 500
assert settings.default.derandomize is True and settings.default.database is None
assert proof.pytest_config["rootpath"] == str(root)
assert proof.pytest_config["inipath"] == str(root / "pyproject.toml")
_stage("CONFIG_CHECKS_DONE")
_stage("WRITABLE_981_HASH_ENTER")
assert expected_files(root) == pins
_stage("WRITABLE_981_HASH_DONE")
_stage("READONLY_981_HASH_ENTER")
assert expected_files(snapshot) == pins
assert {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()} == set(pins)
_stage("READONLY_981_HASH_DONE")
calls = [row for row in proof.reports if row["when"] == "call"]
families = {node.split("[", 1)[0] for node in proof.ids}
selected_families = set(group["expected_families"])
sound = (exit_code == 0 and not proof.collection_errors and not proof.deselected
         and len(proof.ids) == len(set(proof.ids)) == group["expected_cases"]
         and len(calls) == len(proof.ids) and families == selected_families
         and len(proof.reports) == 3 * len(proof.ids)
         and all(row["outcome"] == "passed" for row in proof.reports))
assert not any(node.split("[", 1)[0] in plan["old37_unselected_families"] for node in proof.ids)
groups = {}
for node in proof.ids:
    path = node.split("::", 1)[0]
    groups[path] = groups.get(path, 0) + 1
_stage("XML_READ_ENTER")
report = Path("/tmp/report.xml").read_bytes()
_stage("XML_READ_DONE")
_stage("RESULT_BUILD_ENTER")
generated = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                   if p.is_file() and p.relative_to(root).as_posix() not in pins)
result = {"leg": leg, "architecture": architecture, "cohort": cohort, "python": sys.version,
    "machine": platform.machine(), "uid": os.getuid(), "gid": os.getgid(),
    "HOME": os.path.expanduser("~"), "LC_ALL": os.environ["LC_ALL"],
    "LANG": os.environ.get("LANG"), "TZ": os.environ.get("TZ"),
    "PYTHONUTF8": os.environ["PYTHONUTF8"], "utf8_mode": sys.flags.utf8_mode,
    "locale": locale.setlocale(locale.LC_ALL, None), "security_status": status,
    "network_interfaces": interfaces, "mountinfo_relevant": mounts,
    "requested_pytest_command_before_pytest": requested_before,
    "pytest_argument_list_after_original_config": requested, "pytest_config": proof.pytest_config,
    "pytest_exit": exit_code, "collected_unique_nodeids": proof.ids, "reports": proof.reports,
    "collection_errors": proof.collection_errors, "deselected": proof.deselected,
    "item_markers": proof.item_markers, "observed_cases_by_module": groups,
    "observed_families": sorted(families), "all_selected_passed_no_skips_errors": sound,
    "source981_before_after_exact": True, "original_conftest_loaded_without_stub": True,
    "original_conftest_sha256": pins["tests/conftest.py"], "PROJECT_ROOT": str(conftest.PROJECT_ROOT),
    "hypothesis_profile": "gate", "hypothesis_max_examples": settings.default.max_examples,
    "hypothesis_database": None, "hypothesis_derandomized": settings.default.derandomize,
    "property_examples_claimed": False, "private_generated_paths": generated,
    "old37_clock_cases_executed": False,
    "junit_raw_base64": base64.b64encode(report).decode("ascii"),
    "junit_raw_sha256": hashlib.sha256(report).hexdigest()}
_stage("RESULT_BUILD_DONE")
print("DURATION_ARM_COHORT_RESULT " + json.dumps(result, sort_keys=True))
_stage("RESULT_EMITTED")
raise SystemExit(exit_code if exit_code else (0 if sound else 92))
