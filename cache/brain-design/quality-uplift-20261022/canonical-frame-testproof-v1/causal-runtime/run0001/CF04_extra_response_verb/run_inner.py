"""Granted private NEW52 only; canonical namespace, raw pytest IDs and original source pins."""

import base64
import hashlib
import importlib.metadata
import json
import locale
import os
from pathlib import Path
import platform
import shutil
import sys

CONTROL = Path("/control")
ROOT = Path("/tmp/source")
PINS = json.loads((CONTROL / "pins.json").read_bytes())
LEG, MACHINE, TARGET = sys.argv[1:]
assert TARGET.startswith("tests/unit/brain/test_framed_exchange_boundary.py::test_")
assert LEG in {"A", "B"}
assert MACHINE in {"x86_64", "aarch64"}
assert platform.python_version() == "3.14.8" and platform.machine() == MACHINE
assert os.getuid() == os.getgid() == 1000
assert os.path.expanduser("~") == "/home/tester"
assert sys.flags.utf8_mode == int(LEG == "B")
assert os.environ["PYTHONUTF8"] == str(int(LEG == "B"))
if LEG == "A":
    assert os.environ["LC_ALL"] == "C"
else:
    assert os.environ["LANG"] == "C.UTF-8" and os.environ["TZ"] == "UTC"
assert not any(name.startswith("trader") for name in sys.modules)
assert not any(name == "tests" or name.startswith("tests.") for name in sys.modules)
shutil.copytree("/prototype", ROOT)
for path in ROOT.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
before = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.rglob("*")) if p.is_file()}
assert before == PINS
assert not (ROOT / "tests/conftest.py").exists()
assert not (ROOT / "src/trader").exists()
assert not (ROOT / "src/trader_harness").exists()
os.chdir(ROOT)
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import pytest


class Recorder:
    def __init__(self):
        self.collected = []
        self.reports = []
        self.collection_reports = []
        self.deselected = []
        self.session_exit = None

    def pytest_collection_modifyitems(self, items):
        self.collected = [item.nodeid for item in items]

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)

    def pytest_collectreport(self, report):
        self.collection_reports.append({"nodeid": report.nodeid, "outcome": report.outcome})

    def pytest_runtest_logreport(self, report):
        self.reports.append({"nodeid": report.nodeid, "when": report.when, "outcome": report.outcome})

    def pytest_sessionfinish(self, exitstatus):
        self.session_exit = int(exitstatus)


recorder = Recorder()
command = ["--rootdir=/tmp/source", "-vv", "--strict-markers", "--strict-config", "-o", "verbosity_assertions=2", "--junitxml=/tmp/frame-junit.xml", TARGET]
print("FRAME_START " + json.dumps({"pytest_args": command, "python": sys.version, "platform": platform.machine(), "leg": LEG, "utf8_mode": sys.flags.utf8_mode, "home": os.path.expanduser("~"), "uid": os.getuid(), "LC_ALL": os.environ.get("LC_ALL"), "LANG": os.environ.get("LANG"), "TZ": os.environ.get("TZ"), "locale_encoding": locale.getencoding(), "original_conftest": "ABSENT/private fixture proof; not production gate", "source_pins": PINS}, sort_keys=True), flush=True)
code = int(pytest.main(command, plugins=[recorder]))
hook = {"collected": recorder.collected, "reports": recorder.reports, "collection_reports": recorder.collection_reports, "deselected": recorder.deselected, "session_exit": recorder.session_exit, "pytest_return": code}
hook_raw = (json.dumps(hook, sort_keys=True, indent=2) + "\n").encode("utf-8")
Path("/tmp/frame-hook.json").write_bytes(hook_raw)
xml_raw = Path("/tmp/frame-junit.xml").read_bytes()
print("FRAME_HOOK_BASE64 " + base64.b64encode(hook_raw).decode("ascii"), flush=True)
print("FRAME_XML_BASE64 " + base64.b64encode(xml_raw).decode("ascii"), flush=True)
after = {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in PINS}
assert after == PINS
origins = {}
for name in ("trader_domain.brain_context", "trader_domain.brain_grounding", "trader_domain.brain_wire", "trader_domain.brain_outputs", "tests.unit.brain.framed_exchange_fixture", "tests.unit.brain.test_framed_exchange_boundary"):
    module = sys.modules[name]
    location = Path(module.__file__).resolve()
    assert location.is_relative_to(ROOT)
    origins[name] = str(location)
assert not any(name == "trader" or name.startswith(("trader.", "trader_harness")) for name in sys.modules)
assert "tests.conftest" not in sys.modules
print("FRAME_RESULT " + json.dumps({"exit": code, "session_exit": recorder.session_exit, "collected": len(recorder.collected), "unique": len(set(recorder.collected)), "call_passed": sum(r["when"] == "call" and r["outcome"] == "passed" for r in recorder.reports), "reports": recorder.reports, "source_before": before, "source_after": after, "hook_sha256": hashlib.sha256(hook_raw).hexdigest(), "xml_sha256": hashlib.sha256(xml_raw).hexdigest(), "module_origins": origins, "no_core_or_harness_import": True, "original_conftest_absent": True, "python": platform.python_version(), "platform": MACHINE, "leg": LEG, "uid": os.getuid(), "home": os.path.expanduser("~"), "versions": {name: importlib.metadata.version(name) for name in ("pytest", "pydantic", "hypothesis")}, "functional_scope": "ONE selected causal target from accepted private52; no actual owner/phase/delivery"}, sort_keys=True), flush=True)
raise SystemExit(code)
