"""Close only a completed split-ARM epoch; no tests, Docker or product imports."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
pins = lambda b: {p.relative_to(b).as_posix(): sha(p) for p in sorted(b.rglob("*")) if p.is_file()}


def main():
    relative_epoch, terminal_sha = sys.argv[1:]
    epoch = (HERE / relative_epoch).resolve()
    assert epoch.is_relative_to(HERE / "arm-single-runtime")
    terminal_path = epoch / "terminal.json"
    assert sha(terminal_path) == terminal_sha
    terminal = read(terminal_path)
    release_path = HERE / "arm-single-root-release-v1.json"
    assert sha(release_path) == terminal["root_release_sha256"] == "f64acd1f1d9189e5e71fcfb2a0a32d11e325c2942c7b96fe00c473ea23ea865b"
    release = read(release_path)
    plan_path = HERE / "arm-single-plan-r11-v1.json"
    plan = read(plan_path)
    assert sha(plan_path) == release["plan_sha256"] == "d9c601ede6e2cc4cd950e591f16969e2a41b23e3d75740b6d5ef8c291478f4ec"
    assert sha(HERE / "arm_single_host_r11_v1.py") == release["host_runner_sha256"] == "d43f5e62aa30d2f4e0269054a80d9befa13aaff96f1b5629dc2ed3c76c99cc8e"
    assert sha(epoch / "host_runner.py") == release["host_runner_sha256"]
    assert sha(HERE / "arm_single_inner_r11_v1.py") == sha(epoch / "control/run_inner.py") == release["inner_runner_sha256"]
    assert sha(epoch / "control/runtime-plan.json") == sha(plan_path)
    source_pins_path = HERE / "runtime-source981-pins.json"
    source_pins = read(source_pins_path)
    assert sha(source_pins_path) == sha(epoch / "control/runtime-source981-pins.json") == release["runtime_source981_pins_sha256"] == terminal["private_source981_pins_sha256"]
    assert len(source_pins) == 981 and pins(HERE / "runtime-source") == source_pins
    for path, value in plan["candidate6_pins"].items():
        assert sha(HERE / "candidate" / path) == sha(HERE / "frozen-candidate6" / path) == source_pins[path] == value
    guard_path = Path(release["actual_guard_path"])
    assert sha(guard_path) == release["actual_guard_sha256"] == terminal["actual_guard_sha256"]
    guard = read(guard_path)
    git = lambda *a: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *a], cwd=ROOT).decode()
    assert guard["schema"] == "duration-arm-split.actual-guard.v1" and Path(guard["workspace"]).resolve() == ROOT
    assert git("branch", "--show-current").strip() == guard["branch"] == "main"
    assert git("rev-parse", "HEAD").strip() == git("rev-parse", "origin/main").strip() == guard["head"] == guard["origin_main"]
    assert git("status", "--porcelain") == guard["git_status_porcelain"]
    actual = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")) - {""}
    assert ".claude/settings.json" in actual
    actual.remove(".claude/settings.json")
    assert actual == set(guard["actual_source_pins"]) and len(actual) == guard["actual_filtered_file_count"]
    assert all(sha(ROOT / p) == value for p, value in guard["actual_source_pins"].items())
    assert git("ls-files", "-s", "--", ".claude/settings.json") == guard["excluded_tracked_Claude_config_git_metadata"]
    assert all(sha(Path(p)) == value for p, value in guard["shared_memory_pins"].items())
    reuse = plan["reused_complete_A_NEW43"]
    assert all(sha(HERE / p) == value for p, value in reuse["artifact_pins"].items())
    reused_receipt = read(HERE / reuse["receipt_path"])
    assert reused_receipt["status"] == "GREEN_SELECTED_COHORT_ONLY" and reused_receipt["exit"] == 0
    reused_A43 = reused_receipt["proof"]["collected_unique_nodeids"]
    assert reused_A43 == reuse["expected_nodeids"] and len(set(reused_A43)) == 43
    assert sha(Path(release["prior_split_root_review_path"])) == release["prior_split_root_review_sha256"] == "93587714ac69b55c8e384c86f87c7cb9a7b01989360c9c678bb86b0000c2eb2b"
    assert sha(Path(release["prior_split_independent_execution_review_path"])) == release["prior_split_independent_execution_review_sha256"] == "02d4782194ef165e2839db3733d25a8ec9d0d41b22ed60e1bdd8e2b4d1cad62a"
    assert sha(HERE / "arm-split-runtime-completed-author-packet-r11-v1.json") == release["prior_split_author_packet_sha256"] == "74a0b7ebc885d7e928b2b15c45fbee3b0930813566fed12b276ea2c1d12f8217"
    cohorts = plan["cohorts"]
    assert [(row["leg"], row["cohort"], row["expected_cases"]) for row in cohorts] == [("B", "NEW43", 43), ("A", "CLOCK", 1), ("B", "CLOCK", 1), ("A", "HYG", 1), ("B", "HYG", 1), ("A", "SUPPRESS", 1), ("B", "SUPPRESS", 1), ("A", "SCOPE", 1), ("B", "SCOPE", 1)]
    assert 1 <= len(terminal["cohorts"]) <= 9
    completed = []
    for index, row in enumerate(terminal["cohorts"]):
        group = cohorts[index]
        directory = epoch / row["directory"]
        assert row["directory"] == "arm64-" + group["leg"] + "-" + group["cohort"]
        rp = directory / "receipt.json"
        assert sha(rp) == row["receipt_sha256"]
        receipt = read(rp)
        assert receipt["status"] == row["status"] and receipt["exit"] == row["exit"]
        assert receipt["architecture"] == "arm64" and receipt["leg"] == group["leg"] and receipt["cohort"] == group["cohort"]
        command = receipt["command"]
        assert read(directory / "start.json")["command"] == command
        assert command[command.index("--platform") + 1] == "linux/arm64"
        assert command[command.index("--memory") + 1] == "512m"
        assert command[command.index("--user") + 1] == "1000:1000"
        assert "--read-only" in command and command[command.index("--network") + 1] == "none"
        assert command[command.index("--cap-drop") + 1] == "ALL" and command[command.index("--security-opt") + 1] == "no-new-privileges"
        assert command[-9:] == [plan["images"]["arm64"], "-I", "-B", "-X", "utf8=" + ("0" if group["leg"] == "A" else "1"), "/control/run_inner.py", group["leg"], "arm64", group["cohort"]]
        assert receipt["image"] == plan["images"]["arm64"]
        assert receipt["actual_guard_sha256"] == sha(guard_path) and receipt["private_source981_pins_sha256"] == sha(source_pins_path)
        assert sha(directory / "stdout.txt") == receipt["stdout_sha256"] and sha(directory / "stderr.txt") == receipt["stderr_sha256"]
        cleanup_path = directory / "owned-container-cleanup.json"
        assert sha(cleanup_path) == receipt["owned_cleanup_sha256"]
        cleanup = read(cleanup_path)
        name = command[command.index("--name") + 1]
        assert name.startswith("duration-arm-single-") and cleanup["owned_name"] == name
        assert cleanup["query_command"] == ["docker", "ps", "-a", "--filter", "name=^/" + name + "$", "--format", "{{.ID}} {{.Names}}"]
        assert sha(directory / "owned-container-query-stdout.txt") == cleanup["query_stdout_sha256"]
        assert sha(directory / "owned-container-query-stderr.txt") == cleanup["query_stderr_sha256"]
        assert receipt["owned_absence_confirmed"] == cleanup["owned_absence_confirmed"]
        if cleanup["owned_absence_confirmed"]:
            assert cleanup["query_exit"] == 0 and not cleanup["query_timeout"] and (directory / "owned-container-query-stdout.txt").read_bytes().strip() == b""
        stdout = (directory / "stdout.txt").read_bytes()
        vv = [m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", stdout, re.MULTILINE)]
        assert vv == receipt["successful_unique_vv_nodeids"] and len(vv) == len(set(vv)) == row["observed_unique_vv"]
        if row["status"] == "GREEN_SELECTED_COHORT_ONLY":
            assert receipt["exit"] == 0 and not receipt["timed_out"] and receipt["metadata_errors"] == []
            assert receipt["private_source981_before_after_exact"] and receipt["actual_guard_before_after_exact"] and cleanup["owned_absence_confirmed"]
            raw_payloads = [json.loads(line.split(b" ", 1)[1]) for line in stdout.splitlines() if line.startswith(b"DURATION_ARM_COHORT_RESULT ")]
            assert len(raw_payloads) == 1
            proof = raw_payloads[0]
            xml_raw = base64.b64decode(proof.pop("junit_raw_base64"), validate=True)
            assert xml_raw == (directory / "report.xml").read_bytes() and hashlib.sha256(xml_raw).hexdigest() == proof["junit_raw_sha256"]
            assert read(directory / "proof.json") == receipt["proof"] == proof
            xml = ET.fromstring(xml_raw)
            cases = list(xml.iter("testcase"))
            xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
            assert xml_ids == receipt["xml_nodeids"] == vv == proof["collected_unique_nodeids"]
            assert set(vv) == set(group["expected_nodeids"]) and len(vv) == group["expected_cases"]
            assert not any(list(xml.iter(kind)) for kind in ("failure", "error", "skipped"))
            assert proof["all_selected_passed_no_skips_errors"] is True
            assert proof["pytest_exit"] == 0 and proof["collection_errors"] == [] and proof["deselected"] == []
            expected_phases = Counter((node, when, "passed") for node in vv for when in ("setup", "call", "teardown"))
            assert Counter((item["nodeid"], item["when"], item["outcome"]) for item in proof["reports"]) == expected_phases
            assert len(proof["reports"]) == 3 * group["expected_cases"] and all(item["longrepr"] is None for item in proof["reports"])
            assert proof["machine"] == "aarch64" and proof["python"].startswith("3.14.8")
            assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
            assert proof["LC_ALL"] == ("C" if group["leg"] == "A" else "C.UTF-8")
            assert proof["PYTHONUTF8"] == str(proof["utf8_mode"]) == ("0" if group["leg"] == "A" else "1")
            assert group["leg"] != "B" or proof["TZ"] == "UTC"
            assert proof["network_interfaces"] == ["lo"] and proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
            mount_flags = {line.split()[4]: line.split()[5].split(",") for line in proof["mountinfo_relevant"]}
            assert set(mount_flags) == {"/", "/tmp", "/prototype", "/control"}
            assert all("ro" in mount_flags[path] for path in ("/", "/prototype", "/control")) and "rw" in mount_flags["/tmp"]
            requested = ["--rootdir=/tmp/source", "-c", "/tmp/source/pyproject.toml", "-vv", "--tb=short", "--junitxml=/tmp/report.xml", *group["selectors"]]
            assert proof["requested_pytest_command_before_pytest"] == requested
            assert proof["pytest_argument_list_after_original_config"][-len(requested):] == requested
            assert proof["pytest_config"]["rootpath"] == "/tmp/source" and proof["pytest_config"]["inipath"] == "/tmp/source/pyproject.toml"
            assert proof["source981_before_after_exact"] is True and proof["original_conftest_loaded_without_stub"] is True
            assert proof["original_conftest_sha256"] == source_pins["tests/conftest.py"] and proof["PROJECT_ROOT"] == "/tmp/source"
            assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
            assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"] is True and proof["property_examples_claimed"] is False
            assert proof["old37_clock_cases_executed"] is False
            assert set(proof["observed_families"]) == set(group["expected_families"])
            completed.append({"leg": group["leg"], "cohort": group["cohort"], "actual_unique_passed": len(vv), "source_receipt_sha256": sha(rp), "ids": vv, "proof_keys": sorted(proof)})
        else:
            assert index == len(terminal["cohorts"]) - 1
            completed.append({"leg": group["leg"], "cohort": group["cohort"], "status": row["status"], "exit": receipt["exit"], "observed_vv_only": len(vv), "no_full_phase_or47_credit": True, "source_receipt_sha256": sha(rp)})
    green = len(completed) == 9 and all("actual_unique_passed" in row for row in completed)
    unions = {}
    if green:
        for leg in ("A", "B"):
            one = reused_A43 if leg == "A" else next(row["ids"] for row in completed if row["leg"] == "B" and row["cohort"] == "NEW43")
            two = [node for row in completed if row["leg"] == leg and row["cohort"] != "NEW43" for node in row["ids"]]
            assert not set(one) & set(two) and set(one) | set(two) == set(plan["original47_expected_nodeids"])
            unions[leg] = {"NEW": len(one), "GLOBAL": len(two), "disjoint_original47": len(set(one) | set(two))}
    assert green == (terminal["status"] == "ALL_NINE_FRESH_ARM_COHORTS_GREEN_WITH_REUSED_COMPLETE_A43_DISJOINT_UNION47_PER_LEG")
    assert terminal["final_source_guard_exact"] and terminal["all_started_owned_names_absent_confirmed"] == terminal["cache_slot_free_claim"]
    artifacts = {p.relative_to(HERE).as_posix(): sha(p) for p in sorted(epoch.rglob("*")) if p.is_file()}
    external = {name: sha(HERE / name) for name in ("arm_single_host_r11_v1.py", "arm_single_inner_r11_v1.py", "arm-single-plan-r11-v1.json", "arm-single-root-release-v1.json", "arm-split-actual-guard-root-v3.json", "arm-single-harness-completed-root-review-v1.json", "runtime-source981-pins.json", "packet.json", "runtime-red-completed-packet-linux-01a16039.json", "runtime-stopped-RED-independent-peer-r11-v2.json", "runtime-stopped-RED-manifest-independent-addendum-r11-v1.json")}
    out = {"status": "ARM_SINGLE_COMPLETED_AUTHOR_CLOSURE_GREEN" if green else "ARM_SINGLE_COMPLETED_AUTHOR_CLOSURE_RED", "terminal_sha256": sha(terminal_path), "epoch": epoch.relative_to(HERE).as_posix(), "cohorts": completed, "reused_complete_A_NEW43_artifact_pins": reuse["artifact_pins"], "disjoint_unions": unions, "tested_private_source981_rawexact": True, "current_actual_filtered_guard_count": len(actual), "current_actual_guard_exact": True, "actual_and_private_inventories_are_distinct_epochs": True, "all_started_owned_names_absent_confirmed": terminal["all_started_owned_names_absent_confirmed"], "original_AMD47x2_retained_not_repeated": True, "old_partial_ARM45_credit": False, "a_single_new47_run_per_ARMleg_claim": False, "product5s_source_config_images_and_hard300_unchanged": True, "artifacts": artifacts, "external_basis": external, "source_static_peer_and_root_still_required_for_actual_adoption": True, "no_actual_source_policy_HF_memory_git_sync_edits": True, "whole_or_full_R11_or_fullowner_acceptance": False, "source_helper_sha256": sha(Path(__file__))}
    target = HERE / "arm-single-runtime-completed-author-packet-r11-v1.json"
    assert not target.exists()
    target.write_bytes((json.dumps(out, indent=2) + "\n").encode())
    print(json.dumps({"packet": str(target), "sha256": sha(target), "green": green, "cohorts": [{k: v for k, v in row.items() if k not in ("ids", "proof_keys")} for row in completed]}))


if __name__ == "__main__":
    main()
