"""Raw-byte receipts for granted statics or the sole x64 B selected runtime."""

from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import time
import uuid

here = Path(__file__).resolve().parent
assert sys.argv[1:] in [["--statics"], ["--runtime"]]
runtime = sys.argv[1:] == ["--runtime"]
runs = here / "runs"
runs.mkdir(exist_ok=True)
folder = runs / ("run" + str(len(list(runs.iterdir())) + 1).zfill(4))
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
for name in ["run_inner.py", "pins.json", "pytest.ini", "selected-node-families.json", "architecture-helper-pins.json"]:
    shutil.copyfile(here / name, folder / name)
shutil.copytree(here / "architecture-helpers", folder / "architecture-helpers")
pins = json.loads((folder / "pins.json").read_bytes())
for relative, expected in pins.items():
    assert hashlib.sha256((source / relative).read_bytes()).hexdigest() == expected
label = "pytest-B" if runtime else "statics"
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
command = ["docker", "run", "--rm", "--pull=never", "--name", "canonical-grounding-" + uuid.uuid4().hex[:12],
           "--label", "codex.task=canonical-grounding-context-01a16039", "--platform", "linux/amd64",
           "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m",
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456", "--mount",
           "type=bind,source=" + str(source) + ",target=/prototype,readonly", "--mount",
           "type=bind,source=" + str(folder) + ",target=/control,readonly", "--workdir", "/prototype",
           "--env", "LC_ALL=C.UTF-8", "--entrypoint", "/opt/venv/bin/python", image,
           "-I", "-B", "-X", "utf8=1", "/control/run_inner.py", "runtime-B" if runtime else "statics"]
started = time.monotonic()
done = subprocess.run(command, capture_output=True, timeout=180, check=False)
(folder / (label + ".stdout.txt")).write_bytes(done.stdout)
(folder / (label + ".stderr.txt")).write_bytes(done.stderr)
proof, import_proof = None, None
for line in done.stdout.decode("utf-8", errors="backslashreplace").splitlines():
    if line.startswith("CANONICAL_RESULT "):
        proof = json.loads(line.split(" ", 1)[1])
    elif line.startswith("CANONICAL_IMPORT_RESULT "):
        import_proof = json.loads(line.split(" ", 1)[1])
after = {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted(source.rglob("*")) if p.is_file()}
assert pins == after
receipt = {"label": label, "command": command, "image": image, "platform": "linux/amd64",
           "network": "none", "root_project_mount": False, "account_mounts": False,
           "source_before": pins, "source_after": after, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3), "proof": proof,
           "production_import_proof": import_proof,
           "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
           "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
           "raw_hash_semantics": "actual subprocess stdout/stderr bytes saved with write_bytes",
           "scope": "CACHE ONLY NEW4 namespace placement; root-selected12 families only; no canonical138/old87 runtime claim"}
(folder / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"label": label, "exit": done.returncode, "seconds": receipt["seconds"],
                  "cases": None if proof is None else proof.get("cases"),
                  "receipt": str(folder / "receipt.json")}, sort_keys=True), flush=True)
raise SystemExit(done.returncode)
