"""Prepared guarded host; no execution without a separate exact root release."""

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
inventory = lambda root: {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, timeout=30)


def check_actual(guard):
    assert guard["schema"] == "b8-owner.actual-guard.v1"
    assert Path(guard["workspace"]).resolve() == ROOT
    assert git("branch", "--show-current").decode().strip() == guard["branch"] == "main"
    assert git("rev-parse", "HEAD").decode().strip() == guard["head"]
    assert git("rev-parse", "origin/main").decode().strip() == guard["origin_main"] == guard["head"]
    assert git("status", "--porcelain").decode() == guard["git_status_porcelain"] == ""
    discovered = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    assert ".claude/settings.json" in discovered
    discovered.remove(".claude/settings.json")
    assert discovered == set(guard["actual_source_pins"])
    assert len(discovered) == guard["actual_filtered_file_count"]
    for relative, expected in guard["actual_source_pins"].items():
        path = (ROOT / relative).resolve()
        assert path.is_relative_to(ROOT) and ".claude" not in path.parts and not path.name.lower().startswith(".env")
        assert sha(path) == expected
    assert git("ls-files", "-s", "--", ".claude/settings.json").decode() == guard["excluded_tracked_Claude_config_git_metadata"]
    expected_memory = {"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md",
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md"}
    assert {Path(path).as_posix() for path in guard["shared_memory_pins"]} == expected_memory
    assert all(sha(Path(path)) == expected for path, expected in guard["shared_memory_pins"].items())


def check_reused63(plan):
    reuse = plan["reused_AMD_A63"]
    for relative, expected in reuse["artifact_pins"].items():
        assert sha(HERE / relative) == expected
    for label in ("old_source29_pins", "source_projection_proof", "closed_RED_packet", "closed_RED_root", "closed_RED_execution_peer"):
        assert sha(HERE / reuse[label + "_path"]) == reuse[label + "_sha256"]
    for relative, expected in read(HERE / reuse["old_source29_pins_path"]).items():
        assert sha(HERE / "source" / relative) == sha(HERE / "frozen-source-v1" / relative) == expected
    original = read(HERE / reuse["proof_path"])
    passed = [row["nodeid"] for row in original["phase_reports"] if row["when"] == "call" and row["outcome"] == "passed"]
    assert passed == reuse["ids"] and len(passed) == len(set(passed)) == 63
    assert original["pytest_exit"] == 1 and len(original["collected_unique_nodeids"]) == 65
    assert all(row["outcome"] == "passed" for row in original["phase_reports"] if row["when"] != "call")
    projection = read(HERE / reuse["source_projection_proof_path"])
    assert projection["original63_passed_IDs_source_projection"] == passed
    assert projection["old_passed_purpose_case_effective_INPUT_exact"] is True
    return passed


parser = argparse.ArgumentParser()
parser.add_argument("--execute", action="store_true", required=True)
parser.add_argument("--root-release", type=Path, required=True)
args = parser.parse_args()
release_path = args.root_release.resolve()
assert release_path.is_relative_to(HERE)
release = read(release_path)
assert release["status"] == "ROOT_RELEASE_B8_OWNER_V2_CONTINUATION_THREE_PLUS_THREE_FULL"
for field, relative in {"host_sha256": Path(__file__).name,
    "inner_sha256": "run_b8_owner_continuation_inner_linux_01a16039_v2.py", "plan_sha256": "runtime-plan-v2.json",
    "runtime_input_pins_sha256": "runtime-input-pins-v2.json",
    "source_static_packet_sha256": "test-expectation-repair-source-static-packet-linux-01a16039-v1.json"}.items():
    assert sha(HERE / relative) == release[field]
for label in ("root_source_static_review", "independent_source_static_review"):
    path = Path(release[label + "_path"]).resolve()
    assert path.is_relative_to(HERE) and sha(path) == release[label + "_sha256"]
guard_path = Path(release["actual_guard_path"]).resolve()
assert guard_path.is_relative_to(HERE) and sha(guard_path) == release["actual_guard_sha256"]
guard = read(guard_path)
check_actual(guard)
plan = read(HERE / "runtime-plan-v2.json")
reused63 = check_reused63(plan)
pins = read(HERE / "runtime-input-pins-v2.json")
assert len(pins) == 30 and inventory(HERE / "runtime-source-v2") == pins
assert all(sha(HERE / "source-v2" / relative) == sha(HERE / "frozen-source-v2" / relative) == expected
    for relative, expected in read(HERE / "source-pins-final-v2.json").items())
assert [item["architecture"] + "-" + item["leg"] for item in plan["legs"]] == ["amd64-A", "amd64-B", "arm64-A", "arm64-B"]
outbase = HERE / "continuation-runtime-v2" / ("epoch-" + str(time.time_ns()))
control = outbase / "control"
control.mkdir(parents=True)
for source, destination in (("run_b8_owner_continuation_inner_linux_01a16039_v2.py", "run_inner.py"),
        ("runtime-plan-v2.json", "runtime-plan.json"), ("runtime-input-pins-v2.json", "runtime-input-pins.json")):
    shutil.copyfile(HERE / source, control / destination)
shutil.copyfile(Path(__file__), outbase / "host_runner.py")
shutil.copyfile(release_path, outbase / "root-release.json")
write(outbase / "start.json", {"status": "ROOT_RELEASED_SEQUENTIAL_MAXONE_NEW_MODULES_ONLY",
    "root_release_sha256": sha(release_path), "actual_guard_sha256": sha(guard_path),
    "runtime_input_pins_sha256": sha(HERE / "runtime-input-pins-v2.json"), "plan_sha256": sha(HERE / "runtime-plan-v2.json")})
print(json.dumps({"event": "START", "directory": str(outbase)}), flush=True)
rows = []
for group in plan["legs"]:
    check_actual(guard)
    assert check_reused63(plan) == reused63
    assert inventory(HERE / "runtime-source-v2") == pins
    architecture, leg = group["architecture"], group["leg"]
    out = outbase / (architecture + "-" + leg)
    out.mkdir()
    image = plan["images"][architecture]
    owned_name = "b8-owner-private-" + uuid.uuid4().hex[:12]
    command = ["docker", "run", "--rm", "--pull=never", "--name", owned_name,
        "--label", "codex.task=b8-owner-private-new-modules", "--platform", "linux/" + architecture,
        "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--mount", "type=bind,source=" + str(HERE / "runtime-source-v2") + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(control) + ",target=/control,readonly",
        "--workdir", "/prototype", "--env", "HYPOTHESIS_PROFILE=gate",
        "--env", "LC_ALL=" + ("C" if leg == "A" else "C.UTF-8"),
        "--env", "PYTHONUTF8=" + ("0" if leg == "A" else "1")]
    if leg == "B":
        command.extend(["--env", "LANG=C.UTF-8", "--env", "TZ=UTC"])
    command.extend(["--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "-X",
        "utf8=" + ("0" if leg == "A" else "1"), "/control/run_inner.py", leg, architecture])
    write(out / "start.json", {"command": command, "image": image,
        "root_release_sha256": sha(release_path), "actual_guard_sha256": sha(guard_path),
        "runtime_input_pins_sha256": sha(HERE / "runtime-input-pins-v2.json")})
    started = time.monotonic()
    timed_out = False
    cleanup = {"owned_name": owned_name, "kill_attempted": False, "kill_exit": None,
        "kill_timeout": False, "query_exit": None, "query_timeout": False, "owned_absence_confirmed": False}
    try:
        done = subprocess.run(command, capture_output=True, timeout=300, check=False)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, code = error.stdout or b"", error.stderr or b"", 124
        timed_out = cleanup["kill_attempted"] = True
        cleanup["kill_command"] = ["docker", "kill", owned_name]
        try:
            killed = subprocess.run(cleanup["kill_command"], capture_output=True, timeout=30, check=False)
            kill_stdout, kill_stderr, cleanup["kill_exit"] = killed.stdout, killed.stderr, killed.returncode
        except subprocess.TimeoutExpired as error:
            kill_stdout, kill_stderr = error.stdout or b"", error.stderr or b""
            cleanup["kill_timeout"] = True
        except Exception as error:
            kill_stdout, kill_stderr = b"", b""
            cleanup["kill_error_type"] = type(error).__name__
        (out / "timeout-kill-stdout.txt").write_bytes(kill_stdout)
        (out / "timeout-kill-stderr.txt").write_bytes(kill_stderr)
    except Exception as error:
        stdout, stderr, code = b"", ("HOST_INFRASTRUCTURE:" + type(error).__name__).encode(), 125
    (out / "stdout.txt").write_bytes(stdout)
    (out / "stderr.txt").write_bytes(stderr)
    cleanup["query_command"] = ["docker", "ps", "-a", "--filter", "name=^/" + owned_name + "$", "--format", "{{.ID}} {{.Names}}"]
    try:
        queried = subprocess.run(cleanup["query_command"], capture_output=True, timeout=30, check=False)
        query_stdout, query_stderr = queried.stdout, queried.stderr
        cleanup["query_exit"] = queried.returncode
        cleanup["owned_absence_confirmed"] = queried.returncode == 0 and query_stdout.strip() == b""
    except subprocess.TimeoutExpired as error:
        query_stdout, query_stderr = error.stdout or b"", error.stderr or b""
        cleanup["query_timeout"] = True
    except Exception as error:
        query_stdout, query_stderr = b"", b""
        cleanup["query_error_type"] = type(error).__name__
    for stream, data in (("stdout", query_stdout), ("stderr", query_stderr)):
        path = out / ("owned-container-query-" + stream + ".txt")
        path.write_bytes(data)
        cleanup["query_" + stream + "_sha256"] = sha(path)
    write(out / "owned-container-cleanup.json", cleanup)
    proof, xml_ids, metadata_errors = None, [], []
    try:
        values = [line.split(b" ", 1)[1] for line in stdout.splitlines() if line.startswith(b"B8_OWNER_NEW_MODULE_RESULT ")]
        assert len(values) == 1
        proof = json.loads(values[0])
        (out / "report.xml").write_bytes(base64.b64decode(proof.pop("junit_raw_base64"), validate=True))
        assert sha(out / "report.xml") == proof["junit_raw_sha256"]
        write(out / "proof.json", proof)
        xml = ET.parse(out / "report.xml").getroot()
        xml_ids = [node.attrib["classname"].replace(".", "/") + ".py::" + node.attrib["name"] for node in xml.iter("testcase")]
        assert not any(list(xml.iter(tag)) for tag in ("failure", "error", "skipped"))
    except Exception as error:
        metadata_errors.append(type(error).__name__)
    vv = []
    try:
        vv = [m.group(1).decode("utf-8") for m in re.finditer(
            rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
    except Exception as error:
        metadata_errors.append("vv-" + type(error).__name__)
    source_exact = actual_exact = False
    try:
        assert inventory(HERE / "runtime-source-v2") == pins
        source_exact = True
        check_actual(guard)
        actual_exact = True
    except Exception as error:
        metadata_errors.append("source-guard-" + type(error).__name__)
    try:
        green = (code == 0 and not timed_out and cleanup["owned_absence_confirmed"] and not metadata_errors
            and proof is not None and proof["all_selected_passed_no_skips_errors"]
            and proof["architecture"] == architecture and proof["leg"] == leg
            and vv == proof["collected_unique_nodeids"] == xml_ids == group["expected_nodeids"]
            and proof["cohort"] == group["cohort"]
            and len(vv) == len(set(vv)) == group["expected_cases"]
            and proof["collection_errors"] == proof["deselected"] == []
            and proof["observed_family_case_counts"] == group["expected_family_case_counts_from_AST_and_prior_actual_IDs"]
            and proof["observed_module_case_counts"] == group["expected_module_case_counts_from_AST_and_prior_actual_IDs"]
            and proof["phase_reports"] == [{"nodeid": node, "when": phase, "outcome": "passed", "longrepr": None}
                for node in vv for phase in ("setup", "call", "teardown")]
            and source_exact and actual_exact)
    except Exception as error:
        metadata_errors.append("result-" + type(error).__name__)
        green = False
    receipt = {"status": "GREEN_NEW_MODULES_ONLY" if green else "RED_STOP_REMAINING_LEGS",
        "architecture": architecture, "leg": leg, "command": command, "image": image,
        "exit": code, "timed_out": timed_out, "seconds": round(time.monotonic() - started, 3),
        "proof": proof, "metadata_errors": metadata_errors, "successful_unique_vv_nodeids": vv,
        "xml_nodeids": xml_ids, "owned_absence_confirmed": cleanup["owned_absence_confirmed"],
        "owned_cleanup_sha256": sha(out / "owned-container-cleanup.json"),
        "private_source30_before_after_exact": source_exact, "actual_guard_before_after_exact": actual_exact,
        "actual_guard_sha256": sha(guard_path), "runtime_input_pins_sha256": sha(HERE / "runtime-input-pins-v2.json"),
        "stdout_sha256": sha(out / "stdout.txt"), "stderr_sha256": sha(out / "stderr.txt"),
        "old_52_139_87_rerun_or_partial_donation": False, "actual_source_or_memory_modified": False}
    write(out / "receipt.json", receipt)
    rows.append({"directory": out.name, "receipt_sha256": sha(out / "receipt.json"),
        "status": receipt["status"], "exit": code, "observed_unique_vv": len(vv)})
    print(json.dumps({"event": "LEG_TERMINAL", **rows[-1]}), flush=True)
    if not green:
        break
complete = len(rows) == 4 and all(row["status"] == "GREEN_NEW_MODULES_ONLY" for row in rows)
union = None
if complete:
    assert check_reused63(plan) == reused63
    fresh3_ids = read(outbase / "amd64-A/proof.json")["collected_unique_nodeids"]
    assert len(fresh3_ids) == 3 and not set(fresh3_ids) & set(reused63)
    assert set(fresh3_ids) | set(reused63) == set(plan["full66_expected_nodeids_prospective"])
    union = {"old_completed_passing_cases_from_RED": 63, "fresh_repaired_cases": 3,
        "disjoint_total": 66, "single66_run": False,
        "reuse_projection_proof_sha256": plan["reused_AMD_A63"]["source_projection_proof_sha256"]}
all_absent = bool(rows) and all(read(outbase / row["directory"] / "owned-container-cleanup.json")["owned_absence_confirmed"] for row in rows)
write(outbase / "terminal.json", {"status": "ALL_FOUR_CONTINUATION_COHORTS_GREEN_AMD_A_CROSS_EPOCH_UNION66" if complete else "RED_STOPPED",
    "legs": rows, "root_release_sha256": sha(release_path), "actual_guard_sha256": sha(guard_path),
    "runtime_input_pins_sha256": sha(HERE / "runtime-input-pins-v2.json"), "all_owned_names_absent_confirmed": all_absent,
    "cache_slot_free_claim": all_absent, "actual_adoption_or_phase_acceptance": False, "AMD_A_cross_epoch_union": union, "no_single66_AMD_A_claim": True})
print(json.dumps({"event": "TERMINAL", "directory": str(outbase), "complete": complete,
    "terminal_sha256": sha(outbase / "terminal.json")}), flush=True)
raise SystemExit(0 if complete else 1)
