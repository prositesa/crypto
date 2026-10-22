"""Terminal-only ARM9 execution-artifact review; no product import/collection/run."""

import base64
import hashlib
import json
import os
import re
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[3]
RUN = BASE / "arm-single-runtime/epoch-1792654839615281300"
OUT = BASE / "arm-single-runtime-completed-independent-peer-linux-01a16039-v1.json"
assert not OUT.exists()
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
inventory = lambda base: {p.relative_to(base).as_posix(): sha(p) for p in sorted(base.rglob("*")) if p.is_file()}
vv_ids = lambda raw: [m.group(1).decode("utf-8") for m in re.finditer(
    rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", raw, re.MULTILINE)]
packet_path = BASE / "arm-single-runtime-completed-author-packet-r11-v1.json"
diagnosis_path = BASE / "arm-single-runtime-RED-diagnosis-author-r11-v1.json"
assert sha(packet_path) == "04cca835caee230da830f97dcc318c30a8dcef8c6e324c442c681fe9b88f70cc"
assert sha(diagnosis_path) == "a06666bbe34c127c3eb6b8fbb9acf89b27cc631b75818873381990b633c159dc"
packet, diagnosis = read(packet_path), read(diagnosis_path)
for group in ("artifacts", "external_basis", "reused_complete_A_NEW43_artifact_pins"):
    for relative, expected in packet[group].items():
        path = (BASE / relative).resolve()
        assert path.is_relative_to(BASE) and sha(path) == expected, relative
assert sha(BASE / "close_arm_single_runtime_r11_v1.py") == packet["source_helper_sha256"]
assert sha(RUN / "terminal.json") == packet["terminal_sha256"] == diagnosis["terminal_sha256"] == "ab55644bd8ea1f63a46adcda245031220b471af61bba8ec8bfa8584b641a4139"
terminal = read(RUN / "terminal.json")
assert terminal["status"] == "RED_STOPPED" and terminal["unions"] == {}
assert terminal["final_source_guard_exact"] and terminal["all_started_owned_names_absent_confirmed"]
assert terminal["cache_slot_free_claim"] and terminal["AMD_rerun_or_old_ARM45_donation"] is False
release = read(BASE / "arm-single-root-release-v1.json")
assert sha(BASE / "arm-single-root-release-v1.json") == terminal["root_release_sha256"] == "f64acd1f1d9189e5e71fcfb2a0a32d11e325c2942c7b96fe00c473ea23ea865b"
assert sha(RUN / "host_runner.py") == sha(BASE / "arm_single_host_r11_v1.py") == release["host_runner_sha256"]
assert sha(RUN / "control/run_inner.py") == sha(BASE / "arm_single_inner_r11_v1.py") == release["inner_runner_sha256"]
assert sha(RUN / "control/runtime-plan.json") == sha(BASE / "arm-single-plan-r11-v1.json") == release["plan_sha256"]
for label in ("prior_split_root_review", "prior_split_independent_execution_review"):
    path = Path(release[label + "_path"]).resolve()
    assert path.is_relative_to(BASE) and sha(path) == release[label + "_sha256"]
plan = read(BASE / "arm-single-plan-r11-v1.json")
source = read(BASE / "runtime-source981-pins.json")
assert len(source) == 981 and inventory(BASE / "runtime-source") == source
assert sha(RUN / "control/runtime-source981-pins.json") == sha(BASE / "runtime-source981-pins.json") == release["runtime_source981_pins_sha256"]
assert all(".claude" not in Path(relative).parts and not Path(relative).name.lower().startswith(".env") for relative in source)
assert len(plan["candidate6_pins"]) == 6
for relative, expected in plan["candidate6_pins"].items():
    assert sha(BASE / "candidate" / relative) == sha(BASE / "frozen-candidate6" / relative) == source[relative] == expected
expected_groups = [("B", "NEW43", 43), ("A", "CLOCK", 1), ("B", "CLOCK", 1),
    ("A", "HYG", 1), ("B", "HYG", 1), ("A", "SUPPRESS", 1), ("B", "SUPPRESS", 1),
    ("A", "SCOPE", 1), ("B", "SCOPE", 1)]
assert [(g["leg"], g["cohort"], g["expected_cases"]) for g in plan["cohorts"]] == expected_groups
assert all(g["architecture"] == "arm64" and g["hard_timeout_seconds"] == 300 for g in plan["cohorts"])
assert [row["directory"] for row in terminal["cohorts"]] == ["arm64-" + leg + "-" + label for leg, label, _ in expected_groups[:8]]
assert not (RUN / "arm64-B-SCOPE").exists()
reused = plan["reused_complete_A_NEW43"]
assert reused["artifact_pins"] == packet["reused_complete_A_NEW43_artifact_pins"]
for relative, expected in reused["artifact_pins"].items():
    assert sha(BASE / relative) == expected
reuse_dir = (BASE / reused["receipt_path"]).parent
reuse_receipt = read(reuse_dir / "receipt.json")
assert reuse_receipt["proof"]["collected_unique_nodeids"] == reused["expected_nodeids"]
assert len(set(reused["expected_nodeids"])) == 43
for leg in ("A", "B"):
    new = set(reused["expected_nodeids"])
    globals_ = {node for g in plan["cohorts"] if g["leg"] == leg and g["cohort"] != "NEW43" for node in g["expected_nodeids"]}
    assert len(globals_) == 4 and not new & globals_ and new | globals_ == set(plan["original47_expected_nodeids"])

guard_path = BASE / "arm-split-actual-guard-root-v3.json"
assert sha(guard_path) == terminal["actual_guard_sha256"] == release["actual_guard_sha256"] == "6bee2839669a4fe486d7de205c5e3f6cb095a8a839fa71f392fd0ab81138902b"
guard = read(guard_path)
assert guard["schema"] == "duration-arm-split.actual-guard.v1" and Path(guard["workspace"]).resolve() == ROOT
actual = guard["actual_source_pins"]
assert len(actual) == guard["actual_filtered_file_count"] == 981 and actual != source
for relative, expected in actual.items():
    path = (ROOT / relative).resolve()
    assert path.is_relative_to(ROOT) and ".claude" not in path.parts and not path.name.lower().startswith(".env")
    assert sha(path) == expected, relative
assert len(guard["shared_memory_pins"]) == 2
for path, expected in guard["shared_memory_pins"].items():
    assert sha(Path(path)) == expected
git_checks = []
def git(*args):
    command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30, check=False,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    assert done.returncode == 0 and done.stderr == b""
    git_checks.append({"command": command, "exit": 0,
        "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(done.stderr).hexdigest()})
    return done.stdout
assert git("branch", "--show-current").decode().strip() == guard["branch"] == "main"
assert git("rev-parse", "HEAD").decode().strip() == guard["head"]
assert git("rev-parse", "origin/main").decode().strip() == guard["origin_main"] == guard["head"]
assert git("status", "--porcelain").decode() == guard["git_status_porcelain"] == ""
actual_inventory = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
actual_inventory.remove(".claude/settings.json")
assert actual_inventory == set(actual)
assert git("ls-files", "-s", "--", ".claude/settings.json").decode() == guard["excluded_tracked_Claude_config_git_metadata"]

configured = tomllib.loads((BASE / "runtime-source/pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]
assert configured["faulthandler_timeout"] == 120
completed_rows = []
stderr_nonempty = []
all_receipts = []

def verify_complete(directory, receipt, group):
    assert receipt["status"] == "GREEN_SELECTED_COHORT_ONLY" and receipt["exit"] == 0 and receipt["timed_out"] is False
    assert receipt["metadata_errors"] == []
    raw = (directory / "stdout.txt").read_bytes()
    markers = [json.loads(line.removeprefix(b"DURATION_ARM_COHORT_RESULT ")) for line in raw.splitlines() if line.startswith(b"DURATION_ARM_COHORT_RESULT ")]
    assert len(markers) == 1
    assert base64.b64decode(markers[0]["junit_raw_base64"], validate=True) == (directory / "report.xml").read_bytes()
    proof = {key: value for key, value in markers[0].items() if key != "junit_raw_base64"}
    assert proof == receipt["proof"] == read(directory / "proof.json")
    assert sha(directory / "report.xml") == proof["junit_raw_sha256"]
    xml = ET.parse(directory / "report.xml").getroot()
    xml_ids = [node.attrib["classname"].replace(".", "/") + ".py::" + node.attrib["name"] for node in xml.iter("testcase")]
    vv = vv_ids(raw)
    amount = group["expected_cases"]
    assert len(vv) == len(set(vv)) == amount
    assert vv == proof["collected_unique_nodeids"] == receipt["successful_unique_vv_nodeids"] == receipt["xml_nodeids"] == xml_ids
    assert set(vv) == set(group["expected_nodeids"])
    assert not any(list(xml.iter(tag)) for tag in ("failure", "error", "skipped"))
    assert proof["reports"] == [{"nodeid": node, "when": phase, "outcome": "passed", "longrepr": None} for node in vv for phase in ("setup", "call", "teardown")]
    assert proof["pytest_exit"] == 0 and proof["all_selected_passed_no_skips_errors"]
    assert proof["collection_errors"] == proof["deselected"] == []
    assert proof["old37_clock_cases_executed"] is False and proof["property_examples_claimed"] is False
    assert proof["original_conftest_loaded_without_stub"] and proof["PROJECT_ROOT"] == "/tmp/source"
    assert proof["original_conftest_sha256"] == source["tests/conftest.py"]
    assert proof["source981_before_after_exact"] and proof["python"].startswith("3.14.8 ")
    assert proof["machine"] == "aarch64" and proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
    leg = group["leg"]
    assert proof["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
    assert proof["PYTHONUTF8"] == ("0" if leg == "A" else "1") and proof["utf8_mode"] == (0 if leg == "A" else 1)
    assert leg != "B" or proof["TZ"] == "UTC"
    assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
    assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"]
    assert proof["network_interfaces"] == ["lo"] and proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
    assert proof["pytest_config"]["configured_addopts"] == configured["addopts"]
    assert "--strict-markers" in configured["addopts"] and "--strict-config" in configured["addopts"]
    assert proof["requested_pytest_command_before_pytest"] == ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "-vv", "--tb=short", "--junitxml=/tmp/report.xml", *group["selectors"]]
    return vv

for row, group in zip(terminal["cohorts"], plan["cohorts"], strict=False):
    directory = RUN / row["directory"]
    receipt = read(directory / "receipt.json")
    assert sha(directory / "receipt.json") == row["receipt_sha256"]
    assert receipt["architecture"] == "arm64" and receipt["leg"] == group["leg"] and receipt["cohort"] == group["cohort"]
    assert receipt["private_source981_before_after_exact"] and receipt["actual_guard_before_after_exact"]
    assert receipt["actual_guard_sha256"] == sha(guard_path) and receipt["private_source981_pins_sha256"] == sha(BASE / "runtime-source981-pins.json")
    assert receipt["old_AMD_or_ARM45_partial_credit_donated"] is False and receipt["old37_or_unrelated_suites_run"] is False
    command = receipt["command"]
    assert command == read(directory / "start.json")["command"]
    assert all(value in command for value in ("--pull=never", "--read-only", "no-new-privileges"))
    for flag, value in (("--network", "none"), ("--user", "1000:1000"), ("--memory", "512m"), ("--cap-drop", "ALL")):
        assert command[command.index(flag) + 1] == value
    assert receipt["image"] == plan["images"]["arm64"] == "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
    mounts = [command[i + 1] for i, item in enumerate(command) if item == "--mount"]
    assert len(mounts) == 2 and all(item.endswith(",readonly") for item in mounts)
    assert any("runtime-source,target=/prototype,readonly" in item for item in mounts)
    assert "LC_ALL=" + ("C" if group["leg"] == "A" else "C.UTF-8") in command
    assert "PYTHONUTF8=" + ("0" if group["leg"] == "A" else "1") in command
    for stream in ("stdout", "stderr"):
        assert sha(directory / (stream + ".txt")) == receipt[stream + "_sha256"]
    stderr = (directory / "stderr.txt").read_bytes()
    if stderr:
        assert stderr.startswith(b"Timeout (0:02:00)!\nThread ")
        stderr_nonempty.append({"directory": row["directory"], "sha256": sha(directory / "stderr.txt"), "kind": "original configured120s faulthandler diagnostic; no assertion/latency-cause inference"})
    cleanup = read(directory / "owned-container-cleanup.json")
    assert sha(directory / "owned-container-cleanup.json") == receipt["owned_cleanup_sha256"]
    assert cleanup["owned_name"] == command[command.index("--name") + 1]
    assert cleanup["query_exit"] == 0 and cleanup["query_timeout"] is False and cleanup["owned_absence_confirmed"]
    assert cleanup["query_command"] == ["docker", "ps", "-a", "--filter", "name=^/" + cleanup["owned_name"] + "$", "--format", "{{.ID}} {{.Names}}"]
    for stream in ("stdout", "stderr"):
        query_path = directory / ("owned-container-query-" + stream + ".txt")
        assert query_path.read_bytes() == b"" and sha(query_path) == cleanup["query_" + stream + "_sha256"]
    if group["cohort"] != "SCOPE":
        assert cleanup["kill_attempted"] is False
        vv = verify_complete(directory, receipt, group)
        completed_rows.append({"directory": row["directory"], "completed_cases": len(vv), "phase_reports": 3 * len(vv), "receipt_sha256": row["receipt_sha256"], "ids": vv})
    else:
        assert receipt["status"] == "RED_STOP_REMAINING_COHORTS" and receipt["exit"] == 124 and receipt["timed_out"]
        assert receipt["proof"] is None and receipt["xml_nodeids"] == []
        assert not (directory / "proof.json").exists() and not (directory / "report.xml").exists()
        assert cleanup["kill_attempted"] and cleanup["kill_exit"] == 0 and cleanup["kill_timeout"] is False
        assert cleanup["kill_command"] == ["docker", "kill", cleanup["owned_name"]]
        assert (directory / "timeout-kill-stdout.txt").read_bytes().strip().decode() == cleanup["owned_name"]
        assert (directory / "timeout-kill-stderr.txt").read_bytes() == b""
        raw = (directory / "stdout.txt").read_bytes()
        assert b"collected 1 item" in raw and b"DURATION_ARM_COHORT_RESULT " not in raw
        assert vv_ids(raw) == group["expected_nodeids"] == receipt["successful_unique_vv_nodeids"] == diagnosis["A_SCOPE"]["observed_vv_PASS_IDs_only"]
        assert not re.search(rb"\b(FAILED|ERROR)\b", raw)
        assert receipt["metadata_errors"] == ["AssertionError"]
    all_receipts.append({"directory": row["directory"], "cleanup_sha256": sha(directory / "owned-container-cleanup.json"), "owned_name": cleanup["owned_name"], "absence_confirmed": True})

reused_ids = verify_complete(reuse_dir, reuse_receipt, {"expected_cases": 43, "expected_nodeids": reused["expected_nodeids"], "leg": "A", "selectors": read(BASE / "arm-split-plan-r11-v3.json")["cohorts"][0]["selectors"]})
assert len(completed_rows) == 7 and sum(row["completed_cases"] for row in completed_rows) == 49
assert sum(row["phase_reports"] for row in completed_rows) == 147
per_leg = {}
for leg in ("A", "B"):
    all_ids = list(reused_ids) if leg == "A" else []
    for row in completed_rows:
        if row["directory"].startswith("arm64-" + leg + "-"):
            all_ids.extend(row["ids"])
    assert len(all_ids) == len(set(all_ids)) == 46
    assert set(plan["original47_expected_nodeids"]) - set(all_ids) == set(plan["cohorts"][7]["expected_nodeids"])
    per_leg[leg] = {"complete_disjoint_ids": 46, "missing_SCOPE": plan["cohorts"][7]["expected_nodeids"]}
assert diagnosis["latency_or_CPU_interference_cause_proven"] is False
assert diagnosis["A_SCOPE"]["complete_cohort_or_phase_credit"] == 0
report = {"status": "CLOSED_INDEPENDENT_TERMINAL_ARM_SINGLE_RED_EXECUTION_ARTIFACT_REVIEW_ONLY",
    "reviewer": "linux_mail_review / 01a16039",
    "independence_disclosure": "Reviewer authored original duration candidate/source. This is execution-artifact review independent of r11's host/inner/execution/author packet; not independent review of own source. Prior root3845/r11source2c55 remain source-review basis.",
    "author_packet_sha256": sha(packet_path), "author_diagnosis_sha256": sha(diagnosis_path),
    "terminal_sha256": sha(RUN / "terminal.json"), "artifact_pins_checked": len(packet["artifacts"]),
    "external_pins_checked": len(packet["external_basis"]), "reused_complete_A43_artifact_pins_checked": len(packet["reused_complete_A_NEW43_artifact_pins"]),
    "host_inner_plan_release_pins_exact": True, "sequential_MAXONE_hard300_original_config_and_conftest": True,
    "private_historical981": {"manifest_sha256": sha(BASE / "runtime-source981-pins.json"), "raw_inventory_exact": True, "candidate6_frozen_exact": True, "Claude_config_env_excluded": True},
    "current_actual_guard": {"sha256": sha(guard_path), "filtered_files": 981, "SAME2_exact": True,
        "distinct_from_private981": True, "HEAD_origin_main": guard["head"], "clean_main": True,
        "read_only_git_optional_locks_disabled": git_checks, "ignored_local_and_partial_whole_not_read": True},
    "fresh_completed": {"cohorts": 7, "cases": 49, "phase_reports": 147, "vv_hook_XML_exact": True, "rows": completed_rows},
    "reuse_A43": {"completed_cases": 43, "phase_reports": 129, "vv_hook_XML_exact": True, "not_rerun_or_fresh_credit": True},
    "per_leg_complete_IDs": per_leg,
    "A_SCOPE": {"exit": 124, "hard_timeout": 300, "host_seconds": diagnosis["A_SCOPE"]["host_seconds_including_cleanup"],
        "collected": 1, "vv_only_PASS": diagnosis["A_SCOPE"]["observed_vv_PASS_IDs_only"],
        "no_hook_XML_private_after_proof": True, "completed_cohort_or_phase_credit": 0,
        "latency_or_teardown_or_interference_cause": "UNPROVEN; partial PASS does not prove final teardown/post-check completion"},
    "B_SCOPE": "NOT STARTED; absent directory verified", "all8_owned_absence_records": all_receipts,
    "nonempty_stderr_retained": stderr_nonempty, "findings": [],
    "limits": ["RED remains RED; no new47/four-leg/fullowner/actualCLKpolicy/phase acceptance", "No AMD/old37/kernel/reader/frame rerun or partial45/global2/SCOPE1 donation", "No source/test/config/product5s/budget changes or runtime retry grant", "No product import/collection/function/container/router/model/account/network invocation or actual/docs/HF/SAME2/Git/sync writes"],
    "audit_helper_sha256": sha(Path(__file__))}
OUT.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": OUT.name, "sha256": sha(OUT), "status": report["status"]}))
