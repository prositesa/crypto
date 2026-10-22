"""Prepared harness only. Explicit matching root release is mandatory to run."""

import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = HERE / "runtime-plan-linux-01a16039-v1.json"
INNER = HERE / "runtime_inner_linux_01a16039_v1.py"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pins(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))


def root_release(path, plan):
    path = path.resolve()
    assert path.parent == HERE and path.name == "runtime-root-release-four-v1.json"
    release = json.loads(path.read_bytes())
    assert release["status"] == "ROOT_RELEASE_HELD_AUTH_READER98_RUNTIME_FOUR_LEGS"
    required = {"host_runner_sha256": digest(Path(__file__)),
        "inner_runner_sha256": digest(INNER), "runtime_plan_sha256": digest(PLAN),
        "runtime_source22_pins_sha256": digest(HERE / "source22-pins.json"),
        "source_static_packet_sha256": plan["source_static_packet"]["sha256"],
        "root_source_static_review_sha256": plan["root_source_static_review"]["sha256"],
        "independent_source_static_review_sha256": plan["independent_source_static_review"]["sha256"],
        "root_harness_review_sha256": digest(HERE / "runtime-harness-completed-root-review-v1.json")}
    assert all(release[key] == value for key, value in required.items())
    assert release["functional_slot_released"] is True
    return release


def verify(plan):
    expected = json.loads((HERE / "source22-pins.json").read_bytes())
    assert len(expected) == 22
    assert pins(HERE / "source") == pins(HERE / "frozen-source22") == pins(HERE / "runtime-source22") == expected
    for field in ("source_static_packet", "root_source_static_review", "independent_source_static_review"):
        item = plan[field]
        assert digest(HERE / item["path"]) == item["sha256"]
    assert plan["host_sha256"] == digest(Path(__file__)) and plan["inner_sha256"] == digest(INNER)
    assert plan["source22_pins_sha256"] == digest(HERE / "source22-pins.json")
    assert plan["pytest_ini_sha256"] == digest(HERE / "runtime-pytest.ini")
    assert plan["module_selectors"] == ["tests/safebox/vault/test_held_index_auth.py", "tests/safebox/vault/test_file_vault_read.py"]
    assert plan["leg_order"] == ["amd64-A", "amd64-B", "arm64-A", "arm64-B"]
    assert plan["case_forecast_not_executed"] == 98 and plan["family_forecast_not_collected"] == 39
    return expected


parser = argparse.ArgumentParser()
parser.add_argument("--execute", action="store_true")
parser.add_argument("--root-release", type=Path)
args = parser.parse_args()
assert args.execute and args.root_release is not None, "PREPARED_NOT_EXECUTED: explicit reviewed root release required"
plan = json.loads(PLAN.read_bytes())
expected = verify(plan)
release = root_release(args.root_release, plan)
run_root = HERE / "focused-runtime"
run_root.mkdir(exist_ok=True)
run = run_root / ("epoch-" + str(time.time_ns()))
run.mkdir()
snapshot = run / "source22"
shutil.copytree(HERE / "runtime-source22", snapshot)
assert pins(snapshot) == expected
control = run / "control"
control.mkdir()
shutil.copyfile(INNER, control / "run_inner.py")
shutil.copyfile(HERE / "source22-pins.json", control / "source22-pins.json")
shutil.copyfile(HERE / "runtime-pytest.ini", control / "pytest.ini")
write_json(run / "harness-pins.json", {"host": digest(Path(__file__)), "plan": digest(PLAN),
    "root_release": digest(args.root_release), "source22_pins": digest(HERE / "source22-pins.json"),
    "control": pins(control)})
write_json(run / "start.json", {"status": "FOUR_FRESH_SEQUENTIAL_MAX_ONE_CACHE_CONTAINER",
    "root_release_sha256": digest(args.root_release), "plan_sha256": digest(PLAN),
    "source22_pins": expected, "case_forecast_only": 98, "family_forecast_only": 39,
    "module_selectors": plan["module_selectors"], "kernel53_or_other_baseline_authorized": False})
print(json.dumps({"event": "START", "directory": str(run)}), flush=True)
rows = []
for leg_id in plan["leg_order"]:
    architecture, leg = leg_id.split("-")
    assert verify(plan) == expected and pins(snapshot) == expected
    out = run / leg_id
    out.mkdir()
    image = plan["images"][architecture]
    name = "held-auth98-" + architecture + "-" + leg.lower() + "-" + uuid.uuid4().hex[:12]
    command = ["docker", "run", "--rm", "--pull=never", "--name", name,
        "--label", "codex.task=held-auth-private98", "--label", "codex.cache-functional=1",
        "--platform", "linux/" + architecture, "--network", "none", "--read-only",
        "--user", "1000:1000", "--memory", "512m", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
        "--tmpfs", "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "--mount", "type=bind,source=" + str(snapshot) + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(control) + ",target=/control,readonly",
        "--workdir", "/prototype", "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        "--env", "LC_ALL=" + ("C" if leg == "A" else "C.UTF-8"),
        "--env", "PYTHONUTF8=" + ("0" if leg == "A" else "1")]
    if leg == "B":
        command.extend(["--env", "TZ=UTC"])
    command.extend(["--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "-X",
        "utf8=" + ("0" if leg == "A" else "1"), "/control/run_inner.py", leg, architecture])
    write_json(out / "start.json", {"command": command, "source22_pins": expected,
        "image": image, "timeout_seconds": 300})
    started = time.monotonic()
    timed_out = False
    cleanup_ok = True
    try:
        done = subprocess.run(command, capture_output=True, timeout=300, check=False)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as error:
        timed_out = True
        stdout, stderr, code = error.stdout or b"", error.stderr or b"", 124
        try:
            killed = subprocess.run(["docker", "kill", name], capture_output=True, timeout=30, check=False)
            (out / "timeout-kill-stdout.txt").write_bytes(killed.stdout)
            (out / "timeout-kill-stderr.txt").write_bytes(killed.stderr)
            cleanup_ok = killed.returncode == 0
        except subprocess.TimeoutExpired as kill_error:
            (out / "timeout-kill-stdout.txt").write_bytes(kill_error.stdout or b"")
            (out / "timeout-kill-stderr.txt").write_bytes(kill_error.stderr or b"")
            cleanup_ok = False
        try:
            queried = subprocess.run(["docker", "ps", "-a", "--filter", "name=^/" + name + "$",
                "--format", "{{.ID}}"], capture_output=True, timeout=30, check=False)
            (out / "timeout-owned-container-stdout.txt").write_bytes(queried.stdout)
            (out / "timeout-owned-container-stderr.txt").write_bytes(queried.stderr)
            cleanup_ok = cleanup_ok and queried.returncode == 0 and queried.stdout.strip() == b""
        except subprocess.TimeoutExpired as query_error:
            (out / "timeout-owned-container-stdout.txt").write_bytes(query_error.stdout or b"")
            (out / "timeout-owned-container-stderr.txt").write_bytes(query_error.stderr or b"")
            cleanup_ok = False
    (out / "stdout.txt").write_bytes(stdout)
    (out / "stderr.txt").write_bytes(stderr)
    matches = [line.removeprefix(b"HELD_AUTH_RUNTIME_RESULT ") for line in stdout.splitlines()
               if line.startswith(b"HELD_AUTH_RUNTIME_RESULT ")]
    proof = None
    xml_ids = []
    xml_clean = False
    metadata_errors = []
    try:
        assert len(matches) == 1
        proof = json.loads(matches[0])
        raw_report = base64.b64decode(proof["junit_raw_base64"], validate=True)
        (out / "report.xml").write_bytes(raw_report)
        assert digest(out / "report.xml") == proof["junit_raw_sha256"]
        write_json(out / "proof.json", {k: v for k, v in proof.items() if k != "junit_raw_base64"})
        xml = ET.fromstring(raw_report)
        xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
                   for case in xml.iter("testcase")]
        xml_clean = not any(list(xml.iter(tag)) for tag in ("failure", "error", "skipped"))
    except Exception as metadata_error:
        metadata_errors.append(type(metadata_error).__name__)
    vv_ids = [match.group(1).decode("utf-8") for match in re.finditer(
        rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
    try:
        source_exact = verify(plan) == expected and pins(snapshot) == expected
    except Exception as source_error:
        source_exact = False
        metadata_errors.append("source-check-" + type(source_error).__name__)
    green = (code == 0 and not timed_out and cleanup_ok and source_exact and proof is not None
        and not metadata_errors and xml_clean
        and proof["all98_passed_no_skips_errors_deselections"]
        and len(vv_ids) == len(set(vv_ids)) == 98
        and vv_ids == proof["collected_unique_nodeids"] == xml_ids)
    receipt = {"status": "GREEN_98_NEW28_AFFECTED_READER70" if green else "RED_STOP_REMAINING_LEGS",
        "leg": leg_id, "architecture": architecture, "image": image, "command": command,
        "exit": code, "timed_out": timed_out, "seconds": round(time.monotonic() - started, 3),
        "timeout_owned_container_cleanup_confirmed": cleanup_ok if timed_out else None,
        "stdout_sha256": digest(out / "stdout.txt"), "stderr_sha256": digest(out / "stderr.txt"),
        "source22_pins": expected, "host_source22_before_after_exact": source_exact,
        "metadata_errors": metadata_errors, "xml_without_failures_errors_skips": xml_clean,
        "successful_unique_vv_nodeids": vv_ids, "xml_nodeids": xml_ids,
        "proof": None if proof is None else {k: v for k, v in proof.items() if k != "junit_raw_base64"},
        "raw_hash_semantics": "actual subprocess bytes with write_bytes; no text normalization",
        "root_release_sha256": digest(args.root_release), "plan_sha256": digest(PLAN),
        "unchanged_kernel53_other_foundations_or_causal_executed": False,
        "actual_source_docs_memory_git_router_accounts_network_models_modified": False}
    write_json(out / "receipt.json", receipt)
    rows.append({"leg": leg_id, "receipt_sha256": digest(out / "receipt.json"),
        "status": receipt["status"], "exit": code, "seconds": receipt["seconds"],
        "observed_passed_unique_vv_cases": len(vv_ids)})
    print(json.dumps({"event": "LEG_TERMINAL", **rows[-1]}), flush=True)
    if not green:
        break
complete = len(rows) == 4 and all(row["status"] == "GREEN_98_NEW28_AFFECTED_READER70" for row in rows)
write_json(run / "terminal.json", {"status": "FOUR_FRESH_98_GREEN" if complete else "RED_STOPPED",
    "legs": rows, "source22_pins": expected, "root_release_sha256": digest(args.root_release),
    "plan_sha256": digest(PLAN), "actual_adoption_or_fullowner_acceptance": False})
print(json.dumps({"event": "TERMINAL", "directory": str(run), "complete_four_green": complete,
    "terminal_sha256": digest(run / "terminal.json")}), flush=True)
raise SystemExit(0 if complete else 1)
