"""Exact v5 CLI, synthetic immutable historical v1 fixture, no source/identity injection."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

root = Path("/work")
mode, = sys.argv[1:]
assert mode in ("missing", "full")
candidate = root / "candidates-v5-diagnostic"
pins = json.loads((root / "frozen-v5-diagnostic-pins.json").read_text())
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert all(sha(candidate / name) == expected for name, expected in pins.items())
home = Path.home()
assert home == Path("/home/tester") and os.getuid() == 1000
original_home = os.environ.get("HOME")
assert not (home / ".dsh").exists()
setup = home / "ai-setup"
setup.mkdir()
old_source = root / "candidates-v4f/install_verified_dsh.py"
assert sha(old_source) == "fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"
shutil.copyfile(old_source, setup / "install_verified_dsh_v4.py")
(setup / "install_verified_dsh_v4.py").chmod(0o644)
previous = setup / "dsh-install-job-v1"
previous.mkdir(mode=0o700)
records = json.loads((candidate / "previous-v1-records.json").read_text())
for name, row in records.items():
    raw = (json.dumps(row["value"], sort_keys=True, allow_nan=False)+"\n").encode()
    assert len(raw) == row["size"] and hashlib.sha256(raw).hexdigest() == row["sha256"]
    path = previous / name
    path.write_bytes(raw)
    path.chmod(0o600)
(previous / "lock").write_bytes(b"")
(previous / "lock").chmod(0o600)
old_before = {path.name: sha(path) for path in previous.iterdir()}
source_before = sha(setup / "install_verified_dsh_v4.py")
deployed = setup / "install_verified_dsh_v5_diagnostic.py"
shutil.copyfile(candidate / "install_verified_dsh.py", deployed)
deployed.chmod(0o644)
if mode == "full":
    wheel = next(Path("/wheel").glob("*.whl"))
    assert wheel.stat().st_size == 96833408
    shutil.copyfile(wheel, setup / wheel.name)
else:
    assert not list(setup.glob("*.whl"))

def emit(value):
    print(json.dumps(value, sort_keys=True), flush=True)

def call(option, expected_exit=0):
    value = subprocess.run([sys.executable, "-I", "-S", "-B", str(deployed), option],
                           capture_output=True, text=True, timeout=20)
    assert value.returncode == expected_exit, (option, value.returncode, value.stdout, value.stderr)
    assert not value.stderr
    return json.loads(value.stdout)

started = time.monotonic()
launch = call("--start-staged-install")
assert launch["status"] == "JOB_STARTED" and launch["installed"] is False
emit({"event": "launch", "result": launch, "synthetic_historical_v1_fixture": True})
observations = []
while time.monotonic()-started < (60 if mode == "missing" else 200):
    result = call("--staged-install-status")
    observations.append({"status": result["status"], "seconds": round(time.monotonic()-started, 3)})
    emit({"event": "status", **observations[-1], "result": result})
    if result["status"] in ("JOB_SUCCEEDED", "JOB_FAILED", "JOB_START_FAILED"):
        break
    assert result["status"] in ("JOB_RUNNING", "JOB_UNKNOWN")
    time.sleep(2)
else:
    raise AssertionError("v5 did not reach terminal in bounded isolated fixture")
assert result["source_sha256"] == pins["install_verified_dsh.py"]
assert result["job_id"] == launch["job_id"]
assert result["wheel_sha256"] == "71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78"
if mode == "missing":
    assert result["status"] == "JOB_FAILED" and result["error"] == "FileNotFoundError"
    assert result["phase"] == "wheel-acquire"
    assert result["install"] is None and result["verification"] is None
    assert not (home / ".local/opt/dsh-0.2.1-rc.2").exists()
    assert not (home / ".local/bin/dsh").exists()
    repeated = call("--start-staged-install", 1)
else:
    assert result["status"] == "JOB_SUCCEEDED"
    assert result["install"]["status"] == "installed" and result["verification"]["status"] == "verified"
    for operation in ("install", "verification"):
        probes = result[operation]["probe_diagnostics"]
        assert [probe["check"] for probe in probes] == ["version", "help"]
        assert all(probe["status"] == "passed" for probe in probes)
        assert [probe["cap_seconds"] for probe in probes] == [15, 20]
    repeated = call("--start-staged-install")
assert repeated == result
assert {path.name: sha(path) for path in previous.iterdir()} == old_before
assert sha(setup / "install_verified_dsh_v4.py") == source_before
assert sha(deployed) == pins["install_verified_dsh.py"]
assert os.environ.get("HOME") == original_home and not (home / ".dsh").exists()
emit({"status": "passed", "mode": mode, "real_CLI": True,
      "source_or_identity_or_downloader_injection": False,
      "synthetic_historical_v1_fixture": True, "old_records_and_source_unchanged": True,
      "duplicate_start_no_relaunch": True, "HOME_unchanged": True,
      "network": "none", "account_mounts": False, "model_calls": 0,
      "observations": observations, "terminal": result})
