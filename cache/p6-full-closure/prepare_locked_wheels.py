"""Prepare locked ARM wheel DATA on Windows; never install or execute ARM code."""
import hashlib
import json
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
target = sys.argv[1] if len(sys.argv) == 2 else "aarch64"
assert target in {"aarch64", "x86_64"}
base = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/offline-wheels") / target
source = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/root-policy-native-repair-v1/native-893/source")
lock = source / "deps/locks/safebox.lock"
data = lock.read_bytes()
allowed = set(re.findall(rb"--hash=sha256:([0-9a-f]{64})", data))
names = re.findall(rb"^([a-z][a-z0-9_-]*)==([^\s\\]+)", data, re.M)
assert len(names) == 4 and len(allowed) == 7
base.mkdir(parents=True, exist_ok=False)
wheels = base / "wheels"
wheels.mkdir()
argv = [
    "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "pip", "download",
    "--isolated", "--disable-pip-version-check", "--no-cache-dir", "--no-deps",
    "--only-binary=:all:", "--require-hashes", "--implementation", "cp",
    "--python-version", "314", "--abi", "cp314", "--abi", "abi3",
    "--platform", "manylinux_2_34_" + target, "--platform", "manylinux_2_28_" + target,
    "--platform", "manylinux_2_17_" + target, "--platform", "manylinux2014_" + target,
    "--dest", str(wheels), "-r", str(lock),
]
result = {"scope": "locked dependency wheel DATA only; no ARM execution, install, test or deployment", "source_head": "7b16726fac8ee9a498bfac77ff47c515747b21e1", "lock_sha256": hashlib.sha256(data).hexdigest(), "argv": argv}
completed = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300, check=False)
(base / "raw.log").write_bytes(completed.stdout)
inventory = []
for path in sorted(wheels.iterdir()):
    blob = path.read_bytes()
    sha = hashlib.sha256(blob).hexdigest()
    inventory.append({"name": path.name, "size": len(blob), "sha256": sha, "matches_locked_hash": sha.encode() in allowed})
result.update(exit=completed.returncode, inventory=inventory, log_sha256=hashlib.sha256(completed.stdout).hexdigest())
result["qualified"] = completed.returncode == 0 and len(inventory) == 4 and all(row["matches_locked_hash"] for row in inventory) and lock.read_bytes() == data
(base / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
if not result["qualified"]:
    print(completed.stdout.decode("utf-8", "replace")[-4000:])
    raise SystemExit(1)
