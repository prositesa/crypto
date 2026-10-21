"""Frozen CACHE ONLY isolated diagnostics; no router, accounts or network."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

root = Path(__file__).resolve().parent
mode, = sys.argv[1:]
assert mode in ("windows-tests", "linux-tests", "missing", "full")
pins_path = root / "frozen-v5-diagnostic-pins.json"
candidate = root / "candidates-v5-diagnostic"
pins = json.loads(pins_path.read_text())
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert all(sha(candidate / name) == expected for name, expected in pins.items())
stem = "installer-v5-diagnostic-" + mode
output_path, error_path = root / (stem + ".stdout.txt"), root / (stem + ".stderr.txt")
receipt_path = root / (stem + "-receipt.json")
assert not any(path.exists() for path in (output_path, error_path, receipt_path))
image = "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
name = "dsh-v5-diagnostic-" + mode + "-" + uuid.uuid4().hex[:8]
if mode == "windows-tests":
    argv = [sys.executable, "-I", "-S", "-B", str(candidate / "test_install_verified_dsh.py")]
else:
    argv = ["docker", "run", "--rm", "--name", name,
            "--label", "codex.task=dsh-v5-diagnostic-01a16039", "--platform", "linux/arm64",
            "--network", "none", "--read-only", "--memory", "1536m" if mode == "full" else "512m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--tmpfs", "/tmp:rw,exec,size=268435456",
            "--tmpfs", "/home/tester:rw,exec,mode=0700,uid=1000,gid=1000,size=805306368",
            "--workdir", "/work", "--mount", "type=bind,source="+str(root)+",target=/work,readonly"]
    if mode == "full":
        argv += ["--mount", "type=bind,source="+str(root.parent / "dsh-account-router-20261021")+",target=/wheel,readonly"]
    argv += ["--entrypoint", "python3", image, "-I", "-S", "-B"]
    argv += (["/work/candidates-v5-diagnostic/test_install_verified_dsh.py"] if mode == "linux-tests"
             else ["/work/offline_v5_diagnostic_real_job_cli_01a16039.py", mode])
started = time.monotonic()
with output_path.open("xb") as output, error_path.open("xb") as errors:
    try:
        done = subprocess.run(argv, stdout=output, stderr=errors, timeout=240 if mode == "full" else 120)
        code = done.returncode
    except subprocess.TimeoutExpired:
        if mode != "windows-tests":
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)
        code = None
assert all(sha(candidate / name) == expected for name, expected in pins.items())
receipt = {"mode": mode, "image_id": None if mode == "windows-tests" else image,
           "exit": code, "seconds": round(time.monotonic()-started, 3), "candidate_pins": pins,
           "network": "none", "account_mounts": False, "HOME_override": False,
           "router_commands": 0, "synthetic_historical_v1_fixture": True,
           "source_or_identity_injection_into_actual_CLI": False,
           "stdout": output_path.name, "stderr": error_path.name,
           "raw_sha256": {p.name: sha(p) for p in (output_path, error_path)}}
receipt_path.write_text(json.dumps(receipt, indent=2)+"\n")
print(json.dumps(receipt, indent=2))
print(error_path.read_text()[-8000:])
print(output_path.read_text()[-5000:])
raise SystemExit(code if code is not None else 2)
