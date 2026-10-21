"""Run two bounded immutable sterile diagnostic containers; never acceptance."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid

root = Path(__file__).resolve().parent
image = "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
source = root / "candidates-v4d/install_verified_dsh.py"
before = hashlib.sha256(source.read_bytes()).hexdigest()
receipts = []
for mode in ("traced-launcher",):
    name = "dsh-worker-diagnostic-01a16039-" + uuid.uuid4().hex[:8]
    stdout = root / ("worker-taskstat-diagnostic-01a16039-" + mode + ".stdout.txt")
    stderr = root / ("worker-taskstat-diagnostic-01a16039-" + mode + ".stderr.txt")
    assert not stdout.exists() and not stderr.exists()
    argv = ["docker", "run", "--rm", "--name", name,
            "--label", "codex.task=dsh-worker-taskstat-diagnostic-01a16039",
            "--platform", "linux/arm64", "--network", "none", "--read-only",
            "--memory", "1536m", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--tmpfs", "/tmp:rw,exec,size=268435456",
            "--tmpfs", "/home/tester:rw,exec,mode=0700,uid=1000,gid=1000,size=67108864",
            "--workdir", "/work", "--mount", "type=bind,source="+str(root)+",target=/work,readonly",
            "--entrypoint", "python3", image, "-I", "-S", "-B",
            "/work/worker-taskstat-diagnostic-01a16039.py", mode]
    started = time.monotonic()
    with stdout.open("x") as out, stderr.open("x") as err:
        try:
            completed = subprocess.run(argv, stdout=out, stderr=err, text=True, timeout=60)
            code = completed.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)
            code = None
    receipts.append({"mode": mode, "exit": code, "seconds": round(time.monotonic()-started, 3),
                     "stdout": stdout.name, "stderr": stderr.name})
    print(json.dumps(receipts[-1]), flush=True)
    print(stdout.read_text()[-20000:], flush=True)
    print(stderr.read_text()[-4000:], flush=True)
after = hashlib.sha256(source.read_bytes()).hexdigest()
assert before == after
receipt = {"image_id": image, "source_before": before, "source_after": after,
           "network": "none", "account_mounts": False, "wheel_mounted": False,
           "HOME_override": False, "candidate_edits": False, "acceptance_evidence": False,
           "runs": receipts}
(root / "worker-taskstat-diagnostic-01a16039-receipt.json").write_text(json.dumps(receipt, indent=2)+"\n")
