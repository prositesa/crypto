"""Capture one Linux CPython-only proof using an existing immutable image."""
from pathlib import Path
import hashlib
import json
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
sha = lambda data: hashlib.sha256(data).hexdigest()
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
command = ["docker", "run", "--rm", "--pull=never", "--name", "precall-lifetime-" + uuid.uuid4().hex[:12], "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "128m", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--mount", "type=bind,source=" + str(here) + ",target=/control,readonly", "--workdir", "/tmp", "--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "/control/probe.py"]
started = time.monotonic()
done = subprocess.run(command, capture_output=True, timeout=30, check=False)
for stream in ("stdout", "stderr"):
    (here / (stream + ".txt")).write_bytes(getattr(done, stream))
proof = json.loads(done.stdout)
assert done.returncode == 0 and done.stderr == b"" and proof["status"] == "PASS"
assert proof["python"] == "3.14.8" and proof["machine"] == "x86_64"
receipt = {"command": command, "image": image, "exit": done.returncode, "seconds": round(time.monotonic() - started, 3), "network": "none", "root_repo_mount": False, "account_mounts": False, "product_imports": False, "probe_sha256": sha((here / "probe.py").read_bytes()), "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr), "proof": proof, "prior_host_tool_observation": "First direct host tool invocation reported the same4 builtin-only PASS proofs under Windows CPython3.14.6; no host raw-file/3.14.8 claim. This receipt is fresh immutable Linux3.14.8 execution with literal subprocess-byte capture."}
out = here / "receipt.json"
assert not out.exists()
out.write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
print(out, sha(out.read_bytes()))
