"""One finite installed-package proof in existing immutable no-network image."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import time

here = Path(__file__).resolve().parent
folder = here / "pack-snapshot-api-run0001"
folder.mkdir()
probe = here / "pack-snapshot-api-probe-01a16039.py"
snapshot = folder / "probe.py"
shutil.copyfile(probe, snapshot)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--platform", "linux/amd64",
        "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "256m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,mode=1777,size=33554432", "--mount",
        "type=bind,source=" + str(snapshot) + ",target=/control/probe.py,readonly",
        "--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "/control/probe.py"]
started = time.monotonic()
done = subprocess.run(argv, capture_output=True, timeout=45, check=False)
(folder / "stdout.txt").write_bytes(done.stdout)
(folder / "stderr.txt").write_bytes(done.stderr)
receipt = {"command": argv, "image": image, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3), "probe_sha256": sha(snapshot),
           "stdout_sha256": sha(folder / "stdout.txt"), "stderr_sha256": sha(folder / "stderr.txt"),
           "network": "none", "root_repo_mount": False, "account_mounts": False,
           "source_or_candidate_import": False, "raw_hash_semantics": "actual subprocess stdout/stderr bytes"}
for line in done.stdout.decode("ascii", errors="backslashreplace").splitlines():
    if line.startswith("PACK_SNAPSHOT_API_PROOF "):
        receipt["proof"] = json.loads(line.split(" ", 1)[1])
(folder / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
print(folder / "receipt.json", sha(folder / "receipt.json"), done.returncode)
raise SystemExit(done.returncode)
