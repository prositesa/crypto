"""PREPARED UNEXECUTED: terminal-only scope stage diagnostic evidence audit."""
import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

H = Path(__file__).resolve().parent
ROOT = H.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
inv = lambda p: {q.relative_to(p).as_posix(): sha(q) for q in sorted(p.rglob("*")) if q.is_file()}
HOST = "c722e57c66ec94a455b6678f56966ff3a12c19438d8a10acf0ef11c955eb9ac8"
INNER = "6b2994d1a3fb1c1b2c07afd4d78276a049bfe97fb7fe99b85a90233f051fc051"
PLAN = "6375c5f84a461d52ef9078215eeba0db54d313c7c52613f91bfe412782f07f56"
RELEASE = "23c38fd591414ee101216480b1a26334d5d8b8e6127a9082050518d2c3dd0124"
GUARD = "64750d5c353fa927fff9737686f3430cc3bd7d13dd937c18965b337c37aae53f"
OUT = H / "scope-stage-runtime-completed-independent-execution-peer-r11-v1.json"


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args], cwd=ROOT,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, timeout=30).decode()


def actual(guard):
    assert guard["schema"] == "duration-arm-split.actual-guard.v1"
    assert Path(guard["workspace"]).resolve() == ROOT
    assert git("branch", "--show-current").strip() == guard["branch"] == "main"
    assert git("rev-parse", "HEAD").strip() == guard["head"]
    assert git("rev-parse", "origin/main").strip() == guard["origin_main"] == guard["head"]
    assert git("status", "--porcelain") == guard["git_status_porcelain"]
    names = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")) - {""}
    assert ".claude/settings.json" in names
    names.remove(".claude/settings.json")
    assert names == set(guard["actual_source_pins"]) and len(names) == guard["actual_filtered_file_count"]
    assert all(sha(ROOT / p) == digest for p, digest in guard["actual_source_pins"].items())
    assert git("ls-files", "-s", "--", ".claude/settings.json") == guard["excluded_tracked_Claude_config_git_metadata"]
    assert {Path(p).as_posix() for p in guard["shared_memory_pins"]} == {
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md",
        "C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md"}
    assert all(sha(Path(p)) == digest for p, digest in guard["shared_memory_pins"].items())


parser = argparse.ArgumentParser()
parser.add_argument("--root-announced-terminal", action="store_true", required=True)
parser.add_argument("--epoch", type=Path, required=True)
parser.add_argument("--terminal-sha256", required=True)
args = parser.parse_args()
assert not OUT.exists()
epoch = args.epoch.resolve()
assert epoch.is_relative_to(H / "scope-stage-runtime")
assert sha(epoch / "terminal.json") == args.terminal_sha256
terminal = read(epoch / "terminal.json")
start = read(epoch / "start.json")
assert sha(H / "scope_stage_host_linux_01a16039_v1.py") == sha(epoch / "host_runner.py") == HOST
assert sha(H / "scope_stage_inner_linux_01a16039_v1.py") == sha(epoch / "control/run_inner.py") == INNER
assert sha(H / "scope-stage-plan-linux-v1.json") == sha(epoch / "control/runtime-plan.json") == PLAN
release_path = Path(start["root_release_path"])
assert release_path.resolve().is_relative_to(H) and sha(release_path) == start["root_release_sha256"] == terminal["root_release_sha256"] == RELEASE
release = read(release_path)
assert release["status"] == "ROOT_RELEASE_DURATION_ARM_SCOPE_STAGE_FENCES_TWO_COHORTS"
assert release["host_runner_sha256"] == HOST and release["inner_runner_sha256"] == INNER and release["plan_sha256"] == PLAN
for path, digest in release["root_and_independent_preparation_review_pins"].items():
    assert sha(H / path) == digest
for label in ("prior_single_root_review", "prior_single_independent_execution_review"):
    path = Path(release[label + "_path"])
    assert path.resolve().is_relative_to(H) and sha(path) == release[label + "_sha256"]
assert sha(H / "arm-single-runtime-completed-author-packet-r11-v1.json") == release["prior_single_author_packet_sha256"]
for path, digest in release["running_original_whole_freeze_pin_no_whole_acceptance"].items():
    assert sha(Path(path)) == digest
guard_path = Path(release["actual_guard_path"])
assert guard_path.resolve().is_relative_to(H) and sha(guard_path) == release["actual_guard_sha256"] == start["actual_guard_sha256"] == terminal["actual_guard_sha256"] == GUARD
guard = read(guard_path)
actual(guard)
plan = read(H / "scope-stage-plan-linux-v1.json")
pins = read(H / "runtime-source981-pins.json")
assert len(pins) == 981 and inv(H / "runtime-source") == pins
assert sha(H / "runtime-source981-pins.json") == sha(epoch / "control/runtime-source981-pins.json") == plan["private_source981_pins_sha256"] == "d24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399"
assert all(sha(H / "candidate" / p) == sha(H / "frozen-candidate6" / p) == digest for p, digest in plan["candidate6_pins"].items())
retained = {}
for leg, reuse in plan["retained_complete46_per_leg"].items():
    assert all(sha(H / path) == digest for path, digest in reuse["artifact_pins"].items())
    ids = []
    for contribution in reuse["contributions"]:
        receipt, proof = read(H / contribution["receipt_path"]), read(H / contribution["proof_path"])
        assert receipt["status"] == "GREEN_SELECTED_COHORT_ONLY" and receipt["exit"] == 0 and not receipt["timed_out"]
        assert proof["all_selected_passed_no_skips_errors"]
        assert proof["reports"] == [{"nodeid": node, "when": when, "outcome": "passed", "longrepr": None} for node in proof["collected_unique_nodeids"] for when in ("setup", "call", "teardown")]
        ids.extend(proof["collected_unique_nodeids"])
    assert ids == reuse["complete_ids"] and len(ids) == len(set(ids)) == 46
    retained[leg] = ids
groups = plan["cohorts"]
assert [(g["leg"], g["cohort"], g["expected_cases"]) for g in groups] == [("A", "SCOPE", 1), ("B", "SCOPE", 1)]
assert all(g["hard_timeout_seconds"] == 300 for g in groups)
assert len(plan["stage_order"]) == 13
rows, union, raw_pins = [], {}, {}
for index, row in enumerate(terminal["cohorts"]):
    group = groups[index]
    leg = group["leg"]
    name = "arm64-" + leg + "-SCOPE"
    assert row["directory"] == name
    folder = epoch / name
    assert sha(folder / "receipt.json") == row["receipt_sha256"]
    receipt = read(folder / "receipt.json")
    command = receipt["command"]
    assert command == read(folder / "start.json")["command"]
    assert receipt["image"] == plan["images"]["arm64"] == "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
    assert receipt["private_source981_before_after_exact"] and receipt["actual_guard_before_after_exact"]
    assert receipt["actual_guard_sha256"] == GUARD
    for option, value in (("--platform", "linux/arm64"), ("--network", "none"), ("--user", "1000:1000"), ("--memory", "512m"),
        ("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges")):
        assert command[command.index(option) + 1] == value
    assert "--read-only" in command and "--pull=never" in command
    stdout = (folder / "stdout.txt").read_bytes()
    assert sha(folder / "stdout.txt") == receipt["stdout_sha256"] and sha(folder / "stderr.txt") == receipt["stderr_sha256"]
    fences = [json.loads(line.split(b" ", 1)[1]) for line in stdout.splitlines() if line.startswith(b"DURATION_SCOPE_STAGE_FENCE ")]
    assert fences == receipt["stage_fences"]
    assert [f["stage"] for f in fences] == plan["stage_order"][:len(fences)]
    for i, fence in enumerate(fences):
        assert set(fence) == {"stage", "tool_monotonic_ns", "architecture", "leg", "pytest_exit"}
        assert type(fence["tool_monotonic_ns"]) is int and fence["tool_monotonic_ns"] >= 0
        assert i == 0 or fence["tool_monotonic_ns"] >= fences[i - 1]["tool_monotonic_ns"]
        assert fence["architecture"] == "arm64" and fence["leg"] == leg
        assert type(fence["pytest_exit"]) is int if fence["stage"] == "PYTEST_RETURNED" else fence["pytest_exit"] is None
    assert receipt["last_completed_stage"] == (fences[-1]["stage"] if fences else None)
    vv = [(m.group(1).decode(), m.group(2).decode()) for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) (PASSED|FAILED|ERROR|SKIPPED)(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
    assert [node for node, status in vv if status == "PASSED"] == receipt["successful_unique_vv_nodeids"]
    assert all(node in group["expected_nodeids"] for node, status in vv)
    cleanup = read(folder / "owned-container-cleanup.json")
    assert sha(folder / "owned-container-cleanup.json") == receipt["owned_cleanup_sha256"]
    owned = command[command.index("--name") + 1]
    assert cleanup["owned_name"] == owned
    assert cleanup["query_command"] == ["docker", "ps", "-a", "--filter", "name=^/" + owned + "$", "--format", "{{.ID}} {{.Names}}"]
    for stream in ("stdout", "stderr"):
        assert sha(folder / ("owned-container-query-" + stream + ".txt")) == cleanup["query_" + stream + "_sha256"]
    absent = cleanup["query_exit"] == 0 and not cleanup["query_timeout"] and (folder / "owned-container-query-stdout.txt").read_bytes().strip() == b""
    assert absent == cleanup["owned_absence_confirmed"] == receipt["owned_absence_confirmed"]
    if receipt["timed_out"]:
        assert receipt["exit"] == 124 and cleanup["kill_attempted"] and cleanup["kill_command"] == ["docker", "kill", owned]
    values = [json.loads(line.split(b" ", 1)[1]) for line in stdout.splitlines() if line.startswith(b"DURATION_ARM_COHORT_RESULT ")]
    complete = False
    detail = {"directory": name, "exit": receipt["exit"], "timed_out": receipt["timed_out"],
        "stage_fences": fences, "last_reached_boundary": receipt["last_completed_stage"],
        "vv_statuses": vv, "partial_vv_has_zero_completed_case_or_phase_credit": True,
        "owned_absence_confirmed": absent, "metadata_errors": receipt["metadata_errors"]}
    if values:
        assert len(values) == 1
        proof = values[0]
        xml_raw = base64.b64decode(proof.pop("junit_raw_base64"), validate=True)
        assert proof == read(folder / "proof.json") == receipt["proof"]
        assert xml_raw == (folder / "report.xml").read_bytes() and hashlib.sha256(xml_raw).hexdigest() == proof["junit_raw_sha256"]
        assert proof["collected_unique_nodeids"] == group["expected_nodeids"]
        assert proof["original_conftest_loaded_without_stub"] and proof["original_conftest_sha256"] == pins["tests/conftest.py"]
        assert proof["source981_before_after_exact"] and proof["python"].startswith("3.14.8") and proof["machine"] == "aarch64"
        assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
        assert proof["network_interfaces"] == ["lo"] and proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
        utf8 = 0 if leg == "A" else 1
        assert proof["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8") and proof["PYTHONUTF8"] == str(utf8) and proof["utf8_mode"] == utf8
        assert leg != "B" or (proof["LANG"] == "C.UTF-8" and proof["TZ"] == "UTC")
        assert proof["hypothesis_max_examples"] == 500 and proof["hypothesis_database"] is None and proof["hypothesis_derandomized"]
        requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "-vv", "--tb=short", "--junitxml=/tmp/report.xml", *group["selectors"]]
        addopts = tomllib.loads((H / "runtime-source/pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]["addopts"]
        assert proof["requested_pytest_command_before_pytest"] == requested and proof["pytest_argument_list_after_original_config"] == [*addopts, *requested]
        xml = ET.fromstring(xml_raw)
        xml_ids = [node.attrib["classname"].replace(".", "/") + ".py::" + node.attrib["name"] for node in xml.iter("testcase")]
        assert xml_ids == receipt["xml_nodeids"] == group["expected_nodeids"]
        complete = (receipt["exit"] == 0 and not receipt["timed_out"] and absent and not receipt["metadata_errors"]
            and len(fences) == 13 and fences[1]["pytest_exit"] == 0
            and proof["reports"] == [{"nodeid": node, "when": when, "outcome": "passed", "longrepr": None} for node in group["expected_nodeids"] for when in ("setup", "call", "teardown")]
            and vv == [(group["expected_nodeids"][0], "PASSED")]
            and not any(list(xml.iter(tag)) for tag in ("failure", "error", "skipped")))
        detail.update({"phase_reports": proof["reports"], "pytest_exit": proof["pytest_exit"], "XML_identity_exact": True})
        if complete:
            assert set(group["expected_nodeids"]).isdisjoint(retained[leg])
            assert set(group["expected_nodeids"]) | set(retained[leg]) == set(plan["original47_expected_nodeids"])
            union[leg] = {"retained_complete46": 46, "fresh_complete_SCOPE": 1, "disjoint_cross_epoch_total": 47, "single47_run": False}
    else:
        assert receipt["proof"] is None and not (folder / "proof.json").exists() and not (folder / "report.xml").exists()
    assert complete == (receipt["status"] == "GREEN_SELECTED_COHORT_ONLY")
    detail["complete_SCOPE_case_credit"] = 1 if complete else 0
    detail["partial_vv_has_zero_completed_case_or_phase_credit"] = not complete
    rows.append(detail)
    raw_pins.update({path.relative_to(epoch).as_posix(): sha(path) for path in folder.rglob("*") if path.is_file()})
not_started = ["arm64-" + g["leg"] + "-SCOPE" for g in groups[len(rows):]]
assert all(not (epoch / name).exists() for name in not_started)
all_green = len(rows) == 2 and all(row["complete_SCOPE_case_credit"] == 1 for row in rows)
assert all_green == (terminal["status"] == "BOTH_SCOPE_STAGE_COHORTS_GREEN_RETAINED46_PLUS1_CROSS_EPOCH47_PER_LEG")
actual(guard)
assert inv(H / "runtime-source") == pins
assert terminal["final_source_guard_exact"]
result = {"status": "COMPLETED_SCOPE_STAGE_EXECUTION_PEER_GREEN_BOUNDED_CACHE" if all_green else "COMPLETED_SCOPE_STAGE_EXECUTION_PEER_CLOSED_RED_DIAGNOSTIC_ONLY",
    "terminal_sha256": args.terminal_sha256, "host_sha256": HOST, "inner_sha256": INNER, "plan_sha256": PLAN,
    "private_old981_exact": True, "current_actual_filtered_count_dynamic": guard["actual_filtered_file_count"],
    "current_actual_guard_SAME2_HEAD_origin_status_exact_before_after": True,
    "cohorts": rows, "not_started": not_started, "retained_complete46_perleg": {leg: len(ids) for leg, ids in retained.items()},
    "cross_epoch_unions_only_if_fresh_complete": union, "single47_run_or_partial_SCOPE_donation": False,
    "all_owned_absence_confirmed": all(row["owned_absence_confirmed"] for row in rows), "raw_pins": raw_pins,
    "stage_interpretation": "Flushed control-tool monotonic stamps prove only reached boundaries in this run. They do not establish which operation caused latency, CPU/IO/teardown attribution, physical timing, workload-independent performance, product Clock provenance or a 5s duration claim.",
    "independence_disclosure": "r11_feasibility authored ancestor ARM split/single harnesses; different linux author produced current stage harness and root executed it. This is independent current EXECUTION-artifact review, not a claim of source authorship independence from all ancestors.",
    "actual_duration_policy_or_fullowner_or_R11_acceptance": False,
    "reviewer_runtime_import_collection_actual_HF_SAME2_git_sync_edits": False, "helper_sha256": sha(Path(__file__))}
OUT.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": result["status"]}))
