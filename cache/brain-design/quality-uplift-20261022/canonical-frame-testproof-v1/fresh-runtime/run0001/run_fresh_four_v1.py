"""Four sequential granted fresh test-only containers; stop on any RED or source drift."""

import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
grant_path = HERE / "fresh-runtime-root-grant-20261022.json"
assert sha(grant_path.read_bytes()) == "ba617e18c7e0e60528fd51e91b12acb81e69f663996b5f6e7ea9043ce94322a9"
packet_raw = (HERE / "packet.json").read_bytes()
assert sha(packet_raw) == "9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8"
packet = json.loads(packet_raw)
pins = packet["source_pins"]
assert len(pins) == 24
source = HERE / "source"
for rel, h in pins.items():
    assert sha((source / rel).read_bytes()) == h
    if rel not in packet["new2"]:
        assert sha((ROOT / rel).read_bytes()) == h
OUT = HERE / "fresh-runtime/run0001"
assert not OUT.exists()
OUT.mkdir(parents=True)
shutil.copytree(source, OUT / "source")
shutil.copyfile(HERE / "run_fresh_inner_v1.py", OUT / "run_inner.py")
(OUT / "pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
shutil.copyfile(grant_path, OUT / grant_path.name)
shutil.copyfile(Path(__file__), OUT / Path(__file__).name)
images = {"amd64": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba", "arm64": "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"}
metadata = {}
for arch, image in images.items():
    done = subprocess.run(["docker", "image", "inspect", image, "--format", "{{json .Id}} {{json .Architecture}} {{json .Os}}"], capture_output=True, timeout=20)
    assert done.returncode == 0
    (OUT / (arch + "-image.stdout")).write_bytes(done.stdout)
    (OUT / (arch + "-image.stderr")).write_bytes(done.stderr)
    metadata[arch] = done.stdout.decode("ascii").strip()
records = []
for arch, leg in [("amd64", "A"), ("amd64", "B"), ("arm64", "A"), ("arm64", "B")]:
    stem = arch + "-" + leg
    folder = OUT / stem
    folder.mkdir()
    command = ["docker", "run", "--rm", "--pull=never", "--name", "frame52-" + uuid.uuid4().hex[:12], "--label", "codex.task=canonical-frame-testproof-01a16039", "--platform", "linux/" + arch, "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m", "--pids-limit", "128", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456", "--mount", "type=bind,source=" + str(OUT / "source") + ",target=/prototype,readonly", "--mount", "type=bind,source=" + str(OUT) + ",target=/control,readonly", "--workdir", "/prototype", "--env", "PYTHONUTF8=" + str(int(leg == "B"))]
    if leg == "A":
        command += ["--env", "LC_ALL=C"]
    else:
        command += ["--env", "LANG=C.UTF-8", "--env", "TZ=UTC"]
    command += ["--entrypoint", "/opt/venv/bin/python", images[arch], "-I", "-B", "-X", "utf8=" + str(int(leg == "B")), "/control/run_inner.py", leg, "x86_64" if arch == "amd64" else "aarch64"]
    (folder / "start.json").write_bytes((json.dumps({"command": command, "source_pins": pins, "image": images[arch], "grant_sha256": sha(grant_path.read_bytes()), "inner_sha256": sha((OUT / "run_inner.py").read_bytes()), "host_sha256": sha(Path(__file__).read_bytes())}, indent=2) + "\n").encode())
    print(json.dumps({"started": stem, "folder": str(folder)}, sort_keys=True), flush=True)
    started = time.monotonic()
    try:
        done = subprocess.run(command, capture_output=True, timeout=180, check=False)
        stdout, stderr, exit_code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, exit_code = error.stdout or b"", error.stderr or b"", -999
        cleanup = subprocess.run(["docker", "stop", "--time", "2", command[command.index("--name") + 1]], capture_output=True, timeout=10)
        (folder / "timeout-own-container-stop.stdout").write_bytes(cleanup.stdout)
        (folder / "timeout-own-container-stop.stderr").write_bytes(cleanup.stderr)
    (folder / "stdout.txt").write_bytes(stdout)
    (folder / "stderr.txt").write_bytes(stderr)
    proof = None
    for line in stdout.decode("utf-8", errors="backslashreplace").splitlines():
        if line.startswith("FRAME_HOOK_BASE64 "):
            (folder / "hook.json").write_bytes(base64.b64decode(line.split(" ", 1)[1], validate=True))
        elif line.startswith("FRAME_XML_BASE64 "):
            (folder / "junit.xml").write_bytes(base64.b64decode(line.split(" ", 1)[1], validate=True))
        elif line.startswith("FRAME_RESULT "):
            proof = json.loads(line.split(" ", 1)[1])
    current = {rel: sha((source / rel).read_bytes()) for rel in pins}
    snap_after = {rel: sha((OUT / "source" / rel).read_bytes()) for rel in pins}
    actual = {rel: sha((ROOT / rel).read_bytes()) for rel in pins if rel not in packet["new2"]}
    stable = current == snap_after == pins and all(actual[rel] == pins[rel] for rel in actual)
    record = {"leg": stem, "command": command, "image": images[arch], "image_metadata": metadata[arch], "exit": exit_code, "seconds": round(time.monotonic() - started, 3), "proof": proof, "source_before": pins, "source_after": current, "snapshot_after": snap_after, "actual_original_dependencies_after": actual, "source_stable": stable, "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr), "raw_bytes": "write_bytes exact subprocess bytes; hook/JUnit bytes decoded from captured base64 without text conversion", "grant": "NEW52 only; sequential/MAXONE cache functional container; no original conftest or production gate claim"}
    (folder / "receipt.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
    records.append(record)
    print(json.dumps({"terminal": stem, "exit": exit_code, "seconds": record["seconds"], "collected": None if proof is None else proof["collected"], "passed": None if proof is None else proof["call_passed"], "stable": stable}, sort_keys=True), flush=True)
    if exit_code != 0 or not stable or proof is None:
        break
summary = {"status": "FOUR_TERMINAL_NEEDS_COMPLETED_AUDIT" if len(records) == 4 and all(r["exit"] == 0 and r["source_stable"] for r in records) else "RED_STOP_REMAINING_PRESERVED", "legs": [{"path": r["leg"] + "/receipt.json", "exit": r["exit"], "receipt_sha256": sha((OUT / r["leg"] / "receipt.json").read_bytes())} for r in records], "planned_legs": 4, "completed_legs": len(records), "source_pins": pins, "grant_sha256": sha(grant_path.read_bytes()), "runtime_source_packet_sha256": sha(packet_raw), "actual_owner_adoption": False}
(OUT / "terminal.json").write_bytes((json.dumps(summary, indent=2) + "\n").encode())
print(json.dumps({"status": summary["status"], "terminal": str(OUT / "terminal.json")}, sort_keys=True), flush=True)
raise SystemExit(0 if summary["status"].startswith("FOUR_TERMINAL") else 1)
