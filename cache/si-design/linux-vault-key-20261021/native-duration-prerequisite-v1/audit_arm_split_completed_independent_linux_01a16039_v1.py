"""Independent terminal artifact audit only; no product import or test/container run."""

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
RUN = BASE / "arm-split-runtime/epoch-1792653792425973900"
OUT = BASE / "arm-split-runtime-completed-independent-peer-linux-01a16039-v1.json"
assert not OUT.exists()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def inventory(base):
    return {path.relative_to(base).as_posix(): sha(path) for path in sorted(base.rglob("*")) if path.is_file()}


packet_path = BASE / "arm-split-runtime-completed-author-packet-r11-v1.json"
diagnosis_path = BASE / "arm-split-runtime-RED-diagnosis-author-r11-v1.json"
assert sha(packet_path) == "74a0b7ebc885d7e928b2b15c45fbee3b0930813566fed12b276ea2c1d12f8217"
assert sha(diagnosis_path) == "fc51f90103748dadaa2e6f5de87b520b346a0acd68159f0041bd70f78de8cd71"
packet = read(packet_path)
diagnosis = read(diagnosis_path)
for relative, expected_hash in packet["artifacts"].items():
    path = (BASE / relative).resolve()
    assert path.is_relative_to(BASE) and sha(path) == expected_hash, relative
for relative, expected_hash in packet["external_basis"].items():
    assert sha(BASE / relative) == expected_hash, relative
assert sha(BASE / "close_arm_split_runtime_r11_v1.py") == packet["source_helper_sha256"]
assert sha(RUN / "terminal.json") == packet["terminal_sha256"] == diagnosis["terminal_sha256"] == "0c9a16dfdadd1a4f3ff96ae4f87bdcf2bd5968f90632850192dc284e4b5004ad"
terminal = read(RUN / "terminal.json")
assert terminal["status"] == "RED_STOPPED" and terminal["unions"] == {}
assert [row["directory"] for row in terminal["cohorts"]] == ["arm64-A-NEW43", "arm64-A-GLOBAL4"]
assert not (RUN / "arm64-B-NEW43").exists() and not (RUN / "arm64-B-GLOBAL4").exists()
assert terminal["final_source_guard_exact"] is True
assert terminal["all_started_owned_names_absent_confirmed"] is True
assert terminal["AMD_rerun_or_old_ARM45_donation"] is False
release = read(BASE / "arm-split-root-release-v3.json")
assert sha(BASE / "arm-split-root-release-v3.json") == terminal["root_release_sha256"] == "73b98f5b2b2ff5d967b8c171fd161e3c9d2a1a57cd13cdff4df5f37c6ddffa21"
assert sha(RUN / "host_runner.py") == sha(BASE / "arm_split_host_r11_v3.py") == release["host_runner_sha256"]
assert sha(RUN / "control/run_inner.py") == sha(BASE / "arm_split_inner_r11_v1.py") == release["inner_runner_sha256"]
assert sha(RUN / "control/runtime-plan.json") == sha(BASE / "arm-split-plan-r11-v3.json") == release["plan_sha256"]
plan = read(BASE / "arm-split-plan-r11-v3.json")
source_pins = read(BASE / "runtime-source981-pins.json")
assert len(source_pins) == 981 and inventory(BASE / "runtime-source") == source_pins
assert sha(RUN / "control/runtime-source981-pins.json") == sha(BASE / "runtime-source981-pins.json") == release["runtime_source981_pins_sha256"]
assert read(RUN / "control/runtime-source981-pins.json") == source_pins
assert ".claude/settings.json" not in source_pins and ".claude/settings.local.json" not in source_pins
assert all(not Path(relative).name.lower().startswith(".env") for relative in source_pins)
assert len(plan["candidate6_pins"]) == 6
for relative, expected_hash in plan["candidate6_pins"].items():
    assert sha(BASE / "candidate" / relative) == sha(BASE / "frozen-candidate6" / relative) == source_pins[relative] == expected_hash
for leg in ("A", "B"):
    groups = [group for group in plan["cohorts"] if group["leg"] == leg]
    assert len(groups) == 2
    assert [group["expected_cases"] for group in groups] == [43, 4]
    assert all(group["hard_timeout_seconds"] == 300 and group["architecture"] == "arm64" for group in groups)
    sets = [set(group["expected_nodeids"]) for group in groups]
    assert not sets[0] & sets[1] and sets[0] | sets[1] == set(plan["original47_expected_nodeids"])

guard_path = BASE / "arm-split-actual-guard-root-v3.json"
assert sha(guard_path) == release["actual_guard_sha256"] == terminal["actual_guard_sha256"] == "6bee2839669a4fe486d7de205c5e3f6cb095a8a839fa71f392fd0ab81138902b"
guard = read(guard_path)
actual_pins = guard["actual_source_pins"]
assert guard["schema"] == "duration-arm-split.actual-guard.v1"
assert Path(guard["workspace"]).resolve() == ROOT
assert len(actual_pins) == guard["actual_filtered_file_count"] == 981
for relative, expected_hash in actual_pins.items():
    path = (ROOT / relative).resolve()
    assert path.is_relative_to(ROOT) and ".claude" not in path.parts and not path.name.lower().startswith(".env")
    assert sha(path) == expected_hash, relative
assert len(guard["shared_memory_pins"]) == 2
for path, expected_hash in guard["shared_memory_pins"].items():
    assert sha(Path(path)) == expected_hash
assert actual_pins != source_pins
git_checks = []


def git(*arguments):
    command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *arguments]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30, check=False,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    assert done.returncode == 0 and done.stderr == b""
    git_checks.append({"command": command, "exit": 0, "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(), "optional_locks_disabled": True})
    return done.stdout


assert git("branch", "--show-current").decode().strip() == guard["branch"] == "main"
assert git("rev-parse", "HEAD").decode().strip() == guard["head"]
assert git("rev-parse", "origin/main").decode().strip() == guard["origin_main"] == guard["head"]
assert git("status", "--porcelain").decode() == guard["git_status_porcelain"] == ""
current_inventory = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
assert ".claude/settings.json" in current_inventory
current_inventory.remove(".claude/settings.json")
assert current_inventory == set(actual_pins)
assert git("ls-files", "-s", "--", ".claude/settings.json").decode() == guard["excluded_tracked_Claude_config_git_metadata"]

receipts = {}
for terminal_row in terminal["cohorts"]:
    directory = RUN / terminal_row["directory"]
    receipt = read(directory / "receipt.json")
    assert sha(directory / "receipt.json") == terminal_row["receipt_sha256"]
    assert receipt["architecture"] == "arm64" and receipt["leg"] == "A"
    assert receipt["private_source981_before_after_exact"] is True and receipt["actual_guard_before_after_exact"] is True
    assert receipt["actual_guard_sha256"] == sha(guard_path)
    assert receipt["private_source981_pins_sha256"] == sha(BASE / "runtime-source981-pins.json")
    assert receipt["old_AMD_or_ARM45_partial_credit_donated"] is False
    assert receipt["old37_or_unrelated_suites_run"] is False
    command = receipt["command"]
    assert command == read(directory / "start.json")["command"]
    assert "--pull=never" in command and "--read-only" in command and "no-new-privileges" in command
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--user") + 1] == "1000:1000"
    assert command[command.index("--memory") + 1] == "512m"
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert receipt["image"] == plan["images"]["arm64"] == "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
    mounts = [command[i+1] for i, word in enumerate(command) if word == "--mount"]
    assert len(mounts) == 2 and all(m.endswith(",readonly") for m in mounts)
    assert any("runtime-source,target=/prototype,readonly" in m for m in mounts)
    assert "LC_ALL=C" in command and "PYTHONUTF8=0" in command and "HYPOTHESIS_PROFILE=gate" in command
    for stream in ("stdout", "stderr"):
        assert sha(directory / (stream + ".txt")) == receipt[stream + "_sha256"]
    assert (directory / "stderr.txt").read_bytes() == b""
    cleanup = read(directory / "owned-container-cleanup.json")
    assert sha(directory / "owned-container-cleanup.json") == receipt["owned_cleanup_sha256"]
    assert cleanup["owned_name"] == command[command.index("--name") + 1]
    assert cleanup["query_exit"] == 0 and cleanup["query_timeout"] is False and cleanup["owned_absence_confirmed"] is True
    assert cleanup["query_command"] == ["docker", "ps", "-a", "--filter", "name=^/" + cleanup["owned_name"] + "$", "--format", "{{.ID}} {{.Names}}"]
    for stream in ("stdout", "stderr"):
        assert (directory / ("owned-container-query-" + stream + ".txt")).read_bytes() == b""
        assert sha(directory / ("owned-container-query-" + stream + ".txt")) == cleanup["query_" + stream + "_sha256"]
    receipts[receipt["cohort"]] = (directory, receipt, cleanup)

directory, good, cleanup = receipts["NEW43"]
assert good["status"] == "GREEN_SELECTED_COHORT_ONLY" and good["exit"] == 0 and good["timed_out"] is False
assert good["metadata_errors"] == [] and cleanup["kill_attempted"] is False
raw = (directory / "stdout.txt").read_bytes()
marker = [json.loads(line.removeprefix(b"DURATION_ARM_COHORT_RESULT ")) for line in raw.splitlines()
          if line.startswith(b"DURATION_ARM_COHORT_RESULT ")]
assert len(marker) == 1
assert base64.b64decode(marker[0]["junit_raw_base64"], validate=True) == (directory / "report.xml").read_bytes()
proof = {key: value for key, value in marker[0].items() if key != "junit_raw_base64"}
assert proof == good["proof"] == read(directory / "proof.json")
assert sha(directory / "report.xml") == proof["junit_raw_sha256"]
vv = [m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", raw, re.MULTILINE)]
xml = ET.parse(directory / "report.xml").getroot()
xml_ids = [node.attrib["classname"].replace(".", "/") + ".py::" + node.attrib["name"] for node in xml.iter("testcase")]
assert len(vv) == len(set(vv)) == 43
assert vv == proof["collected_unique_nodeids"] == good["successful_unique_vv_nodeids"] == good["xml_nodeids"] == xml_ids
assert set(vv) == set(plan["cohorts"][0]["expected_nodeids"])
assert not any(list(xml.iter(tag)) for tag in ("failure", "error", "skipped"))
assert proof["reports"] == [{"nodeid": node, "when": phase, "outcome": "passed", "longrepr": None}
    for node in vv for phase in ("setup", "call", "teardown")]
assert len(proof["reports"]) == 129
assert proof["observed_cases_by_module"] == {"tests/safebox/test_duration.py": 16,
    "tests/unit/boundary/test_clock_rule.py": 26, "tests/architecture/test_tripwires.py": 1}
assert proof["pytest_exit"] == 0 and proof["all_selected_passed_no_skips_errors"] is True
assert proof["collection_errors"] == proof["deselected"] == []
assert proof["old37_clock_cases_executed"] is False and proof["property_examples_claimed"] is False
assert proof["original_conftest_loaded_without_stub"] is True and proof["PROJECT_ROOT"] == "/tmp/source"
assert proof["original_conftest_sha256"] == source_pins["tests/conftest.py"]
assert proof["source981_before_after_exact"] is True and proof["python"].startswith("3.14.8 ")
assert proof["machine"] == "aarch64" and proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
assert proof["LC_ALL"] == "C" and proof["PYTHONUTF8"] == "0" and proof["utf8_mode"] == 0
assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"] is True
assert proof["network_interfaces"] == ["lo"] and proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
configured = tomllib.loads((BASE / "runtime-source/pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]["addopts"]
assert proof["pytest_config"]["configured_addopts"] == configured
assert "--strict-markers" in configured and "--strict-config" in configured
assert proof["requested_pytest_command_before_pytest"][-6:] == plan["cohorts"][0]["selectors"]

directory, failed, cleanup = receipts["GLOBAL4"]
assert failed["status"] == "RED_STOP_REMAINING_COHORTS" and failed["exit"] == 124 and failed["timed_out"] is True
assert failed["proof"] is None and failed["xml_nodeids"] == []
assert not (directory / "proof.json").exists() and not (directory / "report.xml").exists()
assert cleanup["kill_attempted"] is True and cleanup["kill_exit"] == 0 and cleanup["kill_timeout"] is False
assert cleanup["kill_command"] == ["docker", "kill", cleanup["owned_name"]]
assert (directory / "timeout-kill-stdout.txt").read_bytes().strip().decode() == cleanup["owned_name"]
assert (directory / "timeout-kill-stderr.txt").read_bytes() == b""
partial = (directory / "stdout.txt").read_bytes()
assert b"collected 4 items" in partial and b"DURATION_ARM_COHORT_RESULT " not in partial
partial_vv = [m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", partial, re.MULTILINE)]
assert partial_vv == failed["successful_unique_vv_nodeids"] == diagnosis["ARM_A_GLOBAL4_observed_vv_passed_only"]
assert partial_vv == plan["cohorts"][1]["expected_nodeids"][:2]
assert len(partial_vv) == len(set(partial_vv)) == 2
assert partial.rstrip().decode().endswith(diagnosis["last_started_without_terminal_result"])
assert plan["cohorts"][1]["expected_nodeids"][3].encode() not in partial
assert not re.search(rb"\b(FAILED|ERROR)\b", partial)
assert failed["metadata_errors"] == ["AssertionError"]
assert diagnosis["latency_cause_proven"] is False and diagnosis["retry_capraise_product5s_or_source_change"] is False

report = {"status": "CLOSED_INDEPENDENT_TERMINAL_ARM_SPLIT_RED_ARTIFACT_REVIEW_NO_RETRY_GRANT",
    "reviewer": "linux_mail_review / 01a16039",
    "independence_disclosure": "Reviewer authored original duration source/candidate; this audit is independent of r11's ARM-split harness/execution/author packet, not a second independent review of own source. Existing root3845/r11source2c55 remain the source-review basis.",
    "author_packet": {"path": packet_path.name, "sha256": sha(packet_path)},
    "author_diagnosis": {"path": diagnosis_path.name, "sha256": sha(diagnosis_path)},
    "terminal_sha256": sha(RUN / "terminal.json"),
    "all_artifact_pins_verified": len(packet["artifacts"]), "all_external_pins_verified": len(packet["external_basis"]),
    "runtime_harness_read": "Full exact hostv3 and inner read; only planned ARM43+4 sequential/MAXONE/hard300/original config/conftest and immutable source used; metadata/control failures retain RED.",
    "private_source": {"files": 981, "manifest_sha256": sha(BASE / "runtime-source981-pins.json"),
        "candidate6_frozen_rawexact": True, "Claude_configs_env_excluded": True,
        "same_historical_private_epoch_not_refreshed": True},
    "current_actual_guard": {"sha256": sha(guard_path), "actual_filtered_files": 981,
        "HEAD_origin_main": guard["head"], "branch": "main", "status_clean": True, "SAME2_exact": True,
        "read_only_git_checks_no_optional_locks": git_checks,
        "distinct_from_private981": True,
        "ignored_local_and_whole983_not_independently_read": True},
    "ARM_A_NEW43": {"complete_cases": 43, "successful_phase_reports": 129, "vv_hook_XML_exact": True,
        "module_counts": proof["observed_cases_by_module"], "failures_errors_skips_deselections": 0,
        "original_full_conftest_profile_and_strict_config": True, "source_private_after_RO_after_proof": True,
        "old37_run": False, "receipt_sha256": sha(receipts["NEW43"][0] / "receipt.json")},
    "ARM_A_GLOBAL4": {"timeout_exit": 124, "hard_timeout_seconds": 300, "host_seconds_including_cleanup": failed["seconds"],
        "collected": 4, "successful_vv_only": partial_vv, "last_started_without_result": diagnosis["last_started_without_terminal_result"],
        "completed_hook_XML_private_after_proof": False, "completed_GLOBAL4_or47_credit": 0,
        "no_per_phase_or_teardown_credit_for_partial2": True, "latency_cause": "UNPROVEN",
        "no_product_assertion_failure_observed_in_partial_output": True,
        "owned_timeout_kill_and_query_exit0": True, "receipt_sha256": sha(receipts["GLOBAL4"][0] / "receipt.json")},
    "ARM_B_NEW43_and_GLOBAL4": "NOT STARTED; directory absence verified",
    "all_started_owned_absence_records_verified": True,
    "original_AMD47x2_and_old_RED92_45partial_epochs": "Retained unchanged; no rerun or partial donation by this audit",
    "findings": [],
    "limits": ["No actual owner/currentCLK policy/SI3/fullR11 acceptance from this RED packet",
        "Next9cohort split is a separate source-only proposal, not authorized runtime from this review",
        "No product import/test collection/function/container execution or source/docs/HF/SAME2/Git/sync write",
        "Current actual tracked-filtered guard verified, but no partial whole logs or ignored config contents inspected"],
    "audit_helper": {"path": Path(__file__).name, "sha256": sha(Path(__file__))}}
OUT.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode())
print(json.dumps({"report": OUT.name, "sha256": sha(OUT), "status": report["status"]}))
