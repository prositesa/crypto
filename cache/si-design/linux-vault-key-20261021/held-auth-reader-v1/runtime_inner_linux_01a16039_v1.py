"""Prepared only: exact held-auth28 + affected original reader70 in private22."""

import base64
import hashlib
import json
import locale
import os
import platform
import shutil
import socket
import sys
from collections import Counter
from pathlib import Path


def file_pins(base):
    return {p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(base.rglob("*")) if p.is_file()}


leg, architecture = sys.argv[1:]
assert leg in ("A", "B") and architecture in ("amd64", "arm64")
assert platform.python_version() == "3.14.8"
assert platform.machine() == {"amd64": "x86_64", "arm64": "aarch64"}[architecture]
assert os.getuid() == os.getgid() == 1000
assert os.path.expanduser("~") == "/home/tester"
assert sys.flags.isolated and sys.dont_write_bytecode
assert sys.flags.utf8_mode == (0 if leg == "A" else 1)
assert os.environ["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
assert os.environ["PYTHONUTF8"] == ("0" if leg == "A" else "1")
assert os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] == "1"
assert leg != "B" or os.environ["TZ"] == "UTC"
interfaces = [name for _, name in socket.if_nameindex()]
assert interfaces == ["lo"]
security = {}
for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
    if line.startswith(("CapEff:", "NoNewPrivs:")):
        key, value = line.split(":", 1)
        security[key] = value.strip()
assert security == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
mounts = [line for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
          if line.split()[4] in ("/", "/tmp", "/vault-test", "/prototype", "/control")]
assert len(mounts) == 5
mount_flags = {line.split()[4]: line.split()[5].split(",") for line in mounts}
assert all("ro" in mount_flags[path] for path in ("/", "/prototype", "/control"))
assert all("rw" in mount_flags[path] for path in ("/tmp", "/vault-test"))
vault = Path("/vault-test").stat()
assert vault.st_uid == vault.st_gid == 1000 and vault.st_mode & 0o7777 == 0o700
root = Path("/tmp/source")
shutil.copytree("/prototype", root)
for path in root.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
expected = json.loads(Path("/control/source22-pins.json").read_bytes())
assert len(expected) == 22 and file_pins(root) == file_pins(Path("/prototype")) == expected
assert not list(root.rglob("conftest.py"))
assert not any(name == "trader_safebox" or name.startswith("trader_safebox.") for name in sys.modules)
environment = {"leg": leg, "architecture": architecture, "python": sys.version,
    "machine": platform.machine(), "uid": os.getuid(), "gid": os.getgid(),
    "HOME": os.path.expanduser("~"), "locale": locale.setlocale(locale.LC_ALL, None),
    "LC_ALL": os.environ["LC_ALL"], "PYTHONUTF8": os.environ["PYTHONUTF8"],
    "TZ": os.environ.get("TZ"), "utf8_mode": sys.flags.utf8_mode,
    "network_interfaces": interfaces, "security_status": security,
    "mountinfo_relevant": mounts, "vault_test_mode": oct(vault.st_mode & 0o7777),
    "source22_private_before": expected, "source22_ro_before": expected,
    "conftest": "No stub and no conftest source in accepted minimal22; original isolated reader INI/confcutdir reused"}
print("HELD_AUTH_RUNTIME_ENV " + json.dumps(environment, sort_keys=True), flush=True)
os.chdir(root)
sys.path[:0] = [str(root / "src"), str(root)]
from hypothesis import HealthCheck, settings
from hypothesis.configuration import set_hypothesis_home_dir
set_hypothesis_home_dir("/tmp/hypothesis")
settings.register_profile("held-auth-reader", max_examples=500, derandomize=True,
    database=None, deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.load_profile("held-auth-reader")
import pytest

targets = ["tests/safebox/vault/test_held_index_auth.py",
           "tests/safebox/vault/test_file_vault_read.py"]
expected_counts = dict(zip(targets, (28, 70), strict=True))


class Proof:
    def __init__(self):
        self.ids = []
        self.reports = []
        self.collection_errors = []
        self.deselected = []

    def pytest_collection_finish(self, session):
        assert settings().max_examples == 500 and settings().derandomize and settings().database is None
        for item in session.items:
            path = Path(item.module.__file__).resolve()
            relative = path.relative_to(root).as_posix()
            assert relative in targets
            assert hashlib.sha256(path.read_bytes()).hexdigest() == expected[relative]
            self.ids.append(item.nodeid)

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append(report.nodeid)

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)

    def pytest_runtest_logreport(self, report):
        self.reports.append({"nodeid": report.nodeid, "when": report.when, "outcome": report.outcome})


proof = Proof()
command = ["--rootdir=/tmp/source", "-c", "/control/pytest.ini",
    "--confcutdir=/tmp/source/tests/safebox/vault", "--import-mode=importlib",
    "-p", "no:cacheprovider", "--basetemp=/tmp/pytest", "-vv", "--tb=short",
    "--junitxml=/tmp/report.xml", *targets]
exit_code = int(pytest.main(command, plugins=[proof]))
report_path = Path("/tmp/report.xml")
report = report_path.read_bytes() if report_path.exists() else b""
observed_counts = dict(Counter(node.split("::", 1)[0] for node in proof.ids))
families = sorted({node.split("[", 1)[0] for node in proof.ids})
phase_counts = Counter((row["nodeid"], row["when"]) for row in proof.reports)
all_pass = (exit_code == 0 and not proof.collection_errors and not proof.deselected
    and len(proof.ids) == len(set(proof.ids)) == 98 and observed_counts == expected_counts
    and len(families) == 39 and len(proof.reports) == 294
    and all(row["outcome"] == "passed" for row in proof.reports)
    and all(phase_counts[(node, phase)] == 1 for node in proof.ids
            for phase in ("setup", "call", "teardown")))
unexpected = [name for name in sys.modules if name == "trader" or name.startswith("trader.")
    or name == "trader_domain" or name.startswith("trader_domain.")
    or name.endswith("test_atomic_file_replace") or name == "tests.conftest"]
assert unexpected == []
for name, module in list(sys.modules.items()):
    if name == "trader_safebox" or name.startswith("trader_safebox."):
        assert Path(module.__file__).resolve().is_relative_to(root / "src/trader_safebox")
private_after = file_pins(root)
ro_after = file_pins(Path("/prototype"))
assert private_after == ro_after == expected
result = {**environment, "source22_private_after": private_after, "source22_ro_after": ro_after,
    "pytest_command": command, "pytest_exit": exit_code, "collected_unique_nodeids": proof.ids,
    "cases_by_file": observed_counts, "families": families, "reports": proof.reports,
    "collection_errors": proof.collection_errors, "deselected_nodeids": proof.deselected,
    "unexpected_product_or_kernel_modules": unexpected,
    "hypothesis_profile": {"max_examples": 500, "derandomize": True, "database": None,
        "deadline": None, "property_examples_executed_claim": False},
    "junit_raw_base64": base64.b64encode(report).decode("ascii"),
    "junit_raw_sha256": hashlib.sha256(report).hexdigest(),
    "all98_passed_no_skips_errors_deselections": all_pass}
print("HELD_AUTH_RUNTIME_RESULT " + json.dumps(result, sort_keys=True), flush=True)
raise SystemExit(exit_code if exit_code else (0 if all_pass else 92))
