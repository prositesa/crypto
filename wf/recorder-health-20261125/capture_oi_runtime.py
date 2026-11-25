"""Capture one bounded readonly SSH packet and preserve failures as failures."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/oi-recovery-20261125"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("label")
args = parser.parse_args()
assert args.label.isascii() and args.label.replace("-", "").isalnum()
output = AREA / (args.label + ".json")
status = AREA / (args.label + "-ssh-status.json")
assert not output.exists() and not status.exists()
prior_path = CANON / ".cache/integration/okx-margin-reload-20261125/production-postdeploy-live.json"
prior_body = prior_path.read_bytes()
prior = json.loads(prior_body)
expected = []
for mode in prior["modes"].values():
    assert len(mode["workers"]) == 1
    worker = mode["workers"][0]
    locks = [lock for lock in worker["locks"] if lock["flock_write"]
             and lock["path"] != "/data/archive/.lock"]
    assert len(locks) == 1
    expected.append({"pid": worker["pid"], "lock_path": locks[0]["path"]})
assert len(expected) == 7
source_path = CANON / "_wf/recorder-health-20261125/oi_runtime_observation.py"
source_body = source_path.read_bytes()
source = source_body.decode()
needle = "EXPECTED_PUBLIC_WORKERS = []"
assert source.count(needle) == 1
source = source.replace(needle, "EXPECTED_PUBLIC_WORKERS = " + repr(expected), 1)
assert len(ast.parse(source).body) == len(ast.parse(source_body).body)
script = AREA / (args.label + "-observer.py")
with script.open("xb") as stream:
    stream.write(source.encode())
command = ["C:/Windows/System32/OpenSSH/ssh.exe", "-o", "BatchMode=yes", "-o",
           "ConnectTimeout=20", "trader@172.31.0.2",
           "timeout -k 2 35 /data/recorder/venv/bin/python -I -"]
try:
    result = subprocess.run(command, input=source.encode(), capture_output=True, timeout=60)
    code, stdout, stderr = result.returncode, result.stdout, result.stderr
except subprocess.TimeoutExpired as exc:
    code, stdout, stderr = 124, exc.stdout or b"", exc.stderr or b""
with (AREA / (args.label + ".stdout.txt")).open("xb") as stream:
    stream.write(stdout)
with (AREA / (args.label + ".stderr.txt")).open("xb") as stream:
    stream.write(stderr)
record = {"code": code, "observer_sha256": hashlib.sha256(source.encode()).hexdigest(),
          "template_sha256": hashlib.sha256(source_body).hexdigest(),
          "known_worker_prior_sha256": hashlib.sha256(prior_body).hexdigest(),
          "remote_mutation_or_product_test": False}
if code == 0:
    value = json.loads(stdout)
    with output.open("xb") as stream:
        stream.write((json.dumps(value, indent=2) + "\n").encode())
    record["output_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
    record["observed_utc"] = value["observed_utc"]
with status.open("xb") as stream:
    stream.write((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps(record))
raise SystemExit(code)
