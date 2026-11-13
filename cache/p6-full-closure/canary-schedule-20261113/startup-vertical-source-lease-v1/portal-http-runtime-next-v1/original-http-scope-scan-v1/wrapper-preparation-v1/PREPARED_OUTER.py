"""Read-only source, cached native x86 image, original scanner only; never build or pytest."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-http-runtime"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "portal-http-runtime-next-v1/original-http-scope-scan-v1/actual-v1"
T = R / "_wf/codex-01a187fc/scan_http_scope_original_linux_20261114.py"
IMAGE = "sha256:d91606a560efe3c4bcbb520caf2a32bfbf815255ec4d563f9faab4e96cec201d"
NAME = "p6-http-scope-static-20261114-7320"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
cp_path = B / "portal-http-runtime-next-v1/author-v1/safe-operands-repair-v1/checkpoint-001-final-source5/CHECKPOINT.json"
assert sha(cp_path.read_bytes()) == "7320df074d07526a252f8d9ffd76e549796841120761a130fb1b651fdaae2769"
cp = json.loads(cp_path.read_bytes())
names = {"tests/__init__.py", "tests/conftest.py", "tests/architecture/__init__.py",
         "src/trader_dash/core.py"}
targets = {name: cp["sources"][name]["sha256"] for name in ("src/trader_dash/app.py", "src/trader_dash/security.py", "src/trader_dash/__init__.py")}
names.update(targets)
names.update(path.relative_to(W).as_posix() for path in (W / "tests/architecture/rules").glob("*.py"))
pins = {name: sha((W / name).read_bytes()) for name in sorted(names)}
assert all(pins[name] == value for name, value in targets.items())
assert not E.exists()
E.mkdir()
inputs = {"source_pins": pins, "target_sha256": targets,
          "checkpoint_sha256": sha(cp_path.read_bytes()), "inner_script_sha256": sha(T.read_bytes())}
(E / "INPUTS.json").write_bytes((json.dumps(inputs, indent=2) + "\n").encode("utf-8"))


def call(label: str, command: list[str]) -> subprocess.CompletedProcess[bytes]:
    with (E / (label + ".stdout.log")).open("xb") as out, (E / (label + ".stderr.log")).open("xb") as err:
        child = subprocess.Popen(command, cwd=R, stdout=out, stderr=err)
        (E / (label + ".PROCESS.json")).write_bytes((json.dumps({"command": command, "pid": child.pid, "workflow_pid": os.getpid()}) + "\n").encode("utf-8"))
        code = child.wait(timeout=120)
    return subprocess.CompletedProcess(command, code, (E / (label + ".stdout.log")).read_bytes(), (E / (label + ".stderr.log")).read_bytes())


image = call("image-identity", ["docker", "image", "inspect", "--format", "{{.Id}} {{.Architecture}} {{.Os}}", IMAGE])
assert image.returncode == 0 and image.stdout.decode("utf-8").strip() == IMAGE + " amd64 linux"
command = ["docker", "run", "--name", NAME, "--rm", "--init", "--pull=never", "--platform", "linux/amd64",
           "--network", "none", "--user", "1000:1000", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--memory", "512m", "--cpus", "1", "--workdir", "/tmp", "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
           "--mount", "type=bind,source=" + str(W) + ",target=/src,readonly",
           "--mount", "type=bind,source=" + str(E) + ",target=/input,readonly",
           "--mount", "type=bind,source=" + str(T) + ",target=/task.py,readonly",
           IMAGE, "/opt/venv/bin/python", "-I", "-B", "-X", "utf8", "-X", "pycache_prefix=/tmp/scan-pycache", "/task.py"]
run = call("actual-original-scope-scan", command)
after = {name: sha((W / name).read_bytes()) for name in pins}
result = {"utc": datetime.now(UTC).isoformat(), "exit": run.returncode, "source_inputs_before": pins,
          "source_inputs_after": after, "source_before_after_exact": after == pins,
          "inner_script_before_after_exact": sha(T.read_bytes()) == inputs["inner_script_sha256"],
          "image": IMAGE, "stdout_sha256": sha(run.stdout), "stderr_sha256": sha(run.stderr),
          "scope": "ACTUAL_STATIC_RAW_SCANNER_ONLY_NO_TESTS_GATE_BUILD_GRANT_SOURCE_EDIT"}
if run.returncode == 0:
    actual = json.loads(run.stdout)
    assert actual["source_pins_before"] == actual["source_pins_after"] == pins
    assert actual["targets"] == targets and actual["uid"] == 1000
    assert actual["python"] == "3.14.8" and actual["machine"] == "x86_64"
    result["actual_findings"] = actual["findings"]
    result["actual_finding_count"] = actual["finding_count"]
    (E / "FINDINGS.json").write_bytes(run.stdout)
else:
    result["failure"] = "Original import/scan failed; no findings inferred; actual stderr preserved"
(E / "RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({key: result.get(key) for key in ("exit", "actual_finding_count", "actual_findings", "source_before_after_exact")}))
print("RESULT_SHA256", sha((E / "RESULT.json").read_bytes()))
assert after == pins and result["inner_script_before_after_exact"]
raise SystemExit(run.returncode)
