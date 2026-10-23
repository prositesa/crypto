"""Run container_inner.py (statics or mutations) in the pinned Linux runner image, offline.

Usage: C:/Python314/python.exe -I run_container.py PACKET_DIR SCRATCH_TREE RUN_NAME statics|mutations

The image is the amd64 runner of scripts/linux_gate.py (the tag its key names, by image id).
The container has no network, a read-only root, uid 1000, no capabilities, and two read-only
binds: the scratch tree at /tree and PACKET_DIR/runs/RUN_NAME at /control (container_inner.py
and, for mutations, mutations.json written by mutants.py). Writes stdout, stderr and
receipt.json into PACKET_DIR/runs/RUN_NAME/.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

IMAGE_TAG = "trader-linux-test:c4c2f8cdce5c"
MARKER = "SI7_CACHE_RESULT "


def main() -> int:
    packet, tree = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    folder, mode = packet / "runs" / sys.argv[3], sys.argv[4]
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(packet / "tools" / "container_inner.py", folder / "container_inner.py")
    if mode == "mutations":
        assert (folder / "mutations.json").is_file(), "run mutants.py first"
    image_id = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE_TAG],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    argv = ["docker", "run", "--rm", "--pull=never", "--name", f"si7-cache-{uuid.uuid4().hex[:12]}",
            "--label", "trader.task=SB-SI7-CACHE", "--platform", "linux/amd64",
            "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "2g",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--tmpfs", "/tmp:rw,exec,mode=1777,size=1073741824",
            "--mount", f"type=bind,source={tree},target=/tree,readonly",
            "--mount", f"type=bind,source={folder},target=/control,readonly",
            "--entrypoint", "/opt/venv/bin/python", image_id,
            "-I", "/control/container_inner.py", mode]  # fmt: skip
    done = subprocess.run(argv, capture_output=True, timeout=1800, check=False)
    (folder / f"{mode}.stdout.txt").write_bytes(done.stdout)
    (folder / f"{mode}.stderr.txt").write_bytes(done.stderr)
    result = None
    for line in done.stdout.decode("utf-8", errors="replace").splitlines():
        if line.startswith(MARKER):
            result = json.loads(line.removeprefix(MARKER))
    receipt = {
        "image_tag": IMAGE_TAG,
        "image_id": image_id,
        "command": argv,
        "exit": done.returncode,
        "network": "none",
        "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
        "inner_sha256": hashlib.sha256((folder / "container_inner.py").read_bytes()).hexdigest(),
        "result": result,
    }
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    if result and mode == "mutations":
        print(json.dumps({"exit": done.returncode, "killed": result["killed"],
                          "total": result["total"], "baseline": result["baseline"]["summary"]}))  # fmt: skip
    elif result:
        print(json.dumps({"exit": done.returncode,
                          "tools": [r["exit"] for r in result["tools"]]}))  # fmt: skip
    else:
        print(json.dumps({"exit": done.returncode, "result": None}))
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
