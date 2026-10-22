"""No execution without a separate root release pinning this host/inner/source/plan."""
import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def pins_of(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


parser = argparse.ArgumentParser()
parser.add_argument("--execute", action="store_true", required=True)
parser.add_argument("--root-release", type=Path, required=True)
args = parser.parse_args()
grant = read(args.root_release)
assert grant["status"] == "ROOT_RELEASE_DURATION_FOCUSED_RUNTIME_FOUR_LEGS"
assert grant["host_runner_sha256"] == sha(Path(__file__))
assert grant["inner_runner_sha256"] == sha(HERE / "runtime_inner_linux_01a16039.py")
assert grant["runtime_plan_sha256"] == sha(HERE / "runtime-plan-linux-01a16039-v1.json")
assert grant["runtime_source981_pins_sha256"] == sha(HERE / "runtime-source981-pins.json")
assert grant["source_static_packet_sha256"] == sha(HERE / "packet.json")
assert grant["root_source_static_review_sha256"] == sha(HERE / "source-static-completed-root-review-v1.json")
assert grant["independent_source_static_review_sha256"] == sha(HERE / "source-static-completed-independent-peer-r11-v1.json")
plan = read(HERE / "runtime-plan-linux-01a16039-v1.json")
expected = read(HERE / "runtime-source981-pins.json")
assert len(expected) == 981 and pins_of(HERE / "runtime-source") == expected
assert plan["candidate6_pins"] == read(HERE / "candidate-pins.json")
assert all(sha(HERE / "candidate" / p) == value for p, value in plan["candidate6_pins"].items())
assert all(sha(HERE / "frozen-candidate6" / p) == value for p, value in plan["candidate6_pins"].items())
run = HERE / "focused-runtime" / ("epoch-" + str(time.time_ns()))
run.mkdir(parents=True)
control = run / "control"
control.mkdir()
shutil.copyfile(HERE / "runtime_inner_linux_01a16039.py", control / "run_inner.py")
shutil.copyfile(HERE / "runtime-plan-linux-01a16039-v1.json", control / "runtime-plan.json")
shutil.copyfile(HERE / "runtime-source981-pins.json", control / "runtime-source981-pins.json")
shutil.copyfile(Path(__file__), run / "host_runner.py")
write(run / "start.json", {"status": "FOUR_SEQUENTIAL_MAX_ONE_FRESH_CONTAINERS",
    "root_release_path": str(args.root_release), "root_release_sha256": sha(args.root_release),
    "host_sha256": sha(Path(__file__)), "inner_sha256": sha(control / "run_inner.py"),
    "source981_pins_sha256": sha(control / "runtime-source981-pins.json"),
    "selectors": plan["selectors"], "static_forecast_not_actual": plan["static_case_forecast"]})
print(json.dumps({"event": "START", "directory": str(run)}), flush=True)
rows = []
for architecture, leg in (("amd64", "A"), ("amd64", "B"), ("arm64", "A"), ("arm64", "B")):
    assert pins_of(HERE / "runtime-source") == expected
    out = run / (architecture + "-" + leg)
    out.mkdir()
    image = plan["images"][architecture]
    command = ["docker", "run", "--rm", "--pull=never", "--name", "duration-focused-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=duration-focused-cache47", "--platform", "linux/" + architecture,
        "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--mount", "type=bind,source=" + str(HERE / "runtime-source") + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(control) + ",target=/control,readonly",
        "--workdir", "/prototype", "--env", "HYPOTHESIS_PROFILE=gate",
        "--env", "LC_ALL=" + ("C" if leg == "A" else "C.UTF-8"),
        "--env", "PYTHONUTF8=" + ("0" if leg == "A" else "1")]
    if leg == "B":
        command.extend(["--env", "LANG=C.UTF-8", "--env", "TZ=UTC"])
    command.extend(["--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "-X",
                    "utf8=" + ("0" if leg == "A" else "1"), "/control/run_inner.py", leg, architecture])
    write(out / "start.json", {"command": command, "image": image, "source981_pins_sha256": sha(control / "runtime-source981-pins.json")})
    started = time.monotonic()
    try:
        done = subprocess.run(command, capture_output=True, timeout=300, check=False)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, code = error.stdout or b"", error.stderr or b"", 124
        name = command[command.index("--name") + 1]
        killed = subprocess.run(["docker", "kill", name], capture_output=True, check=False)
        (out / "timeout-kill-stdout.txt").write_bytes(killed.stdout)
        (out / "timeout-kill-stderr.txt").write_bytes(killed.stderr)
    (out / "stdout.txt").write_bytes(stdout)
    (out / "stderr.txt").write_bytes(stderr)
    values = [line.split(b" ", 1)[1] for line in stdout.splitlines() if line.startswith(b"DURATION_RUNTIME_RESULT ")]
    proof = json.loads(values[0]) if len(values) == 1 else None
    if proof is not None:
        report = base64.b64decode(proof.pop("junit_raw_base64"), validate=True)
        (out / "report.xml").write_bytes(report)
        assert sha(out / "report.xml") == proof["junit_raw_sha256"]
        write(out / "proof.json", proof)
    vv = [m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
    exact = pins_of(HERE / "runtime-source") == expected
    green = (code == 0 and proof is not None and proof["all_selected_passed_no_skips_errors"]
             and vv == proof["collected_unique_nodeids"] and len(vv) == len(set(vv)) == plan["static_case_forecast"] and exact)
    receipt = {"status": "GREEN_SELECTED_ONLY" if green else "RED_STOP_REMAINING_LEGS",
        "architecture": architecture, "leg": leg, "command": command, "image": image,
        "exit": code, "seconds": round(time.monotonic() - started, 3), "proof": proof,
        "source981_before_after_exact": exact, "source981_pins_sha256": sha(control / "runtime-source981-pins.json"),
        "successful_unique_vv_nodeids": vv, "stdout_sha256": sha(out / "stdout.txt"), "stderr_sha256": sha(out / "stderr.txt"),
        "raw_hash_semantics": "Actual subprocess and JUnit bytes, no text normalization",
        "old37_reader_kernel_frame_or_other_suites_run": False, "actual_files_modified": False}
    write(out / "receipt.json", receipt)
    rows.append({"directory": out.name, "receipt_sha256": sha(out / "receipt.json"),
                 "status": receipt["status"], "exit": code, "seconds": receipt["seconds"],
                 "observed_passed_unique_vv": len(vv)})
    print(json.dumps({"event": "LEG_TERMINAL", **rows[-1]}), flush=True)
    if not green:
        break
complete = len(rows) == 4 and all(row["status"] == "GREEN_SELECTED_ONLY" for row in rows)
write(run / "terminal.json", {"status": "ALL_FOUR_GREEN_SELECTED_ONLY" if complete else "RED_STOPPED",
    "legs": rows, "source981_pins_sha256": sha(control / "runtime-source981-pins.json"),
    "root_release_sha256": sha(args.root_release), "old37_or_other_suites_run": False})
print(json.dumps({"event": "TERMINAL", "directory": str(run), "completed_four_green": complete,
                  "terminal_sha256": sha(run / "terminal.json")}), flush=True)
raise SystemExit(0 if complete else 1)
