"""Bounded local sterile runs only; no deployment or account/network access."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
IMAGE = "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
MODE, NAME = sys.argv[1:]
assert MODE in {"unit", "windows", "missing", "full", "extra"}
OUT = ROOT / NAME
OUT.mkdir()
CANDIDATE = ROOT / "candidates-v6-startup-v2"
SNAPSHOT = OUT / "source"
SNAPSHOT.mkdir()
for path in CANDIDATE.iterdir():
    assert path.is_file()
    shutil.copyfile(path, SNAPSHOT / path.name)
pins = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in SNAPSHOT.iterdir()}
harness_dir = OUT / "harness"
harness_dir.mkdir()
for script in (Path(__file__), ROOT / "v6_v2_startup_actual_cli_01a16039.py"):
    shutil.copyfile(script, harness_dir / script.name)
if MODE == "extra":
    script=ROOT/"test_v6_startup_lifecycle_01a16039.py"
    shutil.copyfile(script,harness_dir/script.name)
harness_pins = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in harness_dir.iterdir()}
common = ["docker", "run", "--rm", "--platform", "linux/arm64", "--network", "none", "--read-only", "--memory", "1536m" if MODE == "full" else "512m", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,exec,size=268435456", "--tmpfs", "/home/tester:rw,exec,mode=0700,uid=1000,gid=1000,size=805306368", "--mount", f"type=bind,source={ROOT},target=/work,readonly"]
if MODE == "full":
    wheel = ROOT.parent / "dsh-account-router-20261021/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl"
    common += ["--mount", f"type=bind,source={wheel},target=/wheel.whl,readonly"]
if MODE == "windows":
    command = [sys.executable, "-I", "-S", "-B", str(CANDIDATE / "run_unit_suite.py")]
else:
    script = "candidates-v6-startup-v2/run_unit_suite.py" if MODE == "unit" else "test_v6_startup_lifecycle_01a16039.py" if MODE == "extra" else "v6_v2_startup_actual_cli_01a16039.py"
    command = common + ["--entrypoint", "python3", IMAGE, "-I", "-S", "-B", "/work/" + script]
    if MODE in {"missing", "full"}:
        command.append(MODE)
(OUT / "invocation.json").write_text(json.dumps({"argv": command, "HOME_override": False, "network": "none" if MODE != "windows" else "not-used", "source_pins": pins}, indent=2)+"\n", encoding="utf-8")
started = time.monotonic()
try:
    result = subprocess.run(command, capture_output=True, timeout=1080 if MODE == "full" else 200 if MODE == "missing" else 75)
    stdout, stderr, code = result.stdout, result.stderr, result.returncode
except subprocess.TimeoutExpired as error:
    stdout, stderr, code = error.stdout or b"", error.stderr or b"", "HOST_TIMEOUT"
elapsed = time.monotonic()-started
(OUT / "stdout.txt").write_bytes(stdout)
(OUT / "stderr.txt").write_bytes(stderr)
after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in CANDIDATE.iterdir()}
receipt = {"mode": MODE, "exit": code, "seconds": round(elapsed,3), "image": IMAGE if MODE != "windows" else None, "pins": pins, "pins_after": after, "source_unchanged": pins == after, "harness_pins": harness_pins, "raw_sha256": {"stdout.txt": hashlib.sha256(stdout).hexdigest(), "stderr.txt": hashlib.sha256(stderr).hexdigest()}, "HOME_override": False, "scope": "Dedicated v6 diagnostic proof; never installation, router readiness or v5 lifecycle preservation"}
(OUT / "receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
print(json.dumps(receipt,sort_keys=True))
raise SystemExit(0 if code == 0 and pins == after else 1)
