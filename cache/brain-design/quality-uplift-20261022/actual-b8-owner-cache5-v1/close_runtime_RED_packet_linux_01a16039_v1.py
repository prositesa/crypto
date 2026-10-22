"""Close own terminal RED evidence only; no import/collection/test or retry."""

import base64
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RUN = HERE / "fresh-runtime/epoch-1792657970823371700"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
target = HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json"
assert not target.exists()
assert sha(HERE / "runtime-root-release-v1.json") == "371cc9d060a51206b167bae899f1c0ec15ec03c1aa0655bf81bf7013af3124aa"
assert sha(RUN / "terminal.json") == "e3afe25445236a5954769c01c6f89f80a3ffa522cc466452afab4eaa9819b1d5"
terminal = read(RUN / "terminal.json")
assert terminal["status"] == "RED_STOPPED"
assert len(terminal["legs"]) == 1 and terminal["legs"][0]["directory"] == "amd64-A"
assert all(not (RUN / name).exists() for name in ("amd64-B", "arm64-A", "arm64-B"))
directory = RUN / "amd64-A"
receipt = read(directory / "receipt.json")
assert sha(directory / "receipt.json") == terminal["legs"][0]["receipt_sha256"] == "3277cb3538525b0bd3a817fd107b52edccb5ca173628cf2cbbafca898a1b13b0"
assert receipt["status"] == "RED_STOP_REMAINING_LEGS" and receipt["exit"] == 1 and receipt["timed_out"] is False
assert receipt["private_source30_before_after_exact"] and receipt["actual_guard_before_after_exact"]
assert receipt["actual_source_or_memory_modified"] is False
assert receipt["old_52_139_87_rerun_or_partial_donation"] is False
assert receipt["metadata_errors"] == ["AssertionError"]
raw = (directory / "stdout.txt").read_bytes()
assert (directory / "stderr.txt").read_bytes() == b""
assert sha(directory / "stdout.txt") == receipt["stdout_sha256"]
assert sha(directory / "stderr.txt") == receipt["stderr_sha256"]
markers = [json.loads(line.removeprefix(b"B8_OWNER_NEW_MODULE_RESULT ")) for line in raw.splitlines() if line.startswith(b"B8_OWNER_NEW_MODULE_RESULT ")]
assert len(markers) == 1
assert base64.b64decode(markers[0]["junit_raw_base64"], validate=True) == (directory / "report.xml").read_bytes()
proof = {key: value for key, value in markers[0].items() if key != "junit_raw_base64"}
assert proof == receipt["proof"] == read(directory / "proof.json")
assert sha(directory / "report.xml") == proof["junit_raw_sha256"]
assert proof["pytest_exit"] == 1 and proof["all_selected_passed_no_skips_errors"] is False
assert proof["collection_errors"] == proof["deselected"] == []
ids = proof["collected_unique_nodeids"]
assert len(ids) == len(set(ids)) == 65
assert proof["observed_module_case_counts"] == {
    "tests/unit/brain/test_prompt_binding.py": 21,
    "tests/unit/brain/test_output_check_owner.py": 44}
calls = [row for row in proof["phase_reports"] if row["when"] == "call"]
failed = [row for row in calls if row["outcome"] == "failed"]
passed = [row["nodeid"] for row in calls if row["outcome"] == "passed"]
assert len(proof["phase_reports"]) == 195 and len(calls) == 65
assert len(failed) == 2 and len(passed) == 63
assert [(row["nodeid"], row["when"]) for row in proof["phase_reports"]] == [(node, when) for node in ids for when in ("setup", "call", "teardown")]
assert all(row["outcome"] == "passed" for row in proof["phase_reports"] if row["when"] != "call")
assert all("AssertionError: assert 'INPUT' == 'CONTEXT'" in row["longrepr"] for row in failed)
expected_failures = ["tests/unit/brain/test_prompt_binding.py::test_bad_template_context_is_not_silently_repaired_by_rendering[pack_sha256]",
    "tests/unit/brain/test_prompt_binding.py::test_bad_template_context_is_not_silently_repaired_by_rendering[pack_ref]"]
assert [row["nodeid"] for row in failed] == expected_failures
vv = [match.group(1).decode("utf-8") for match in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$", raw, re.MULTILINE)]
assert vv == receipt["successful_unique_vv_nodeids"] == passed
xml = ET.parse(directory / "report.xml").getroot()
xml_ids = [node.attrib["classname"].replace(".", "/") + ".py::" + node.attrib["name"] for node in xml.iter("testcase")]
xml_failed = [node.attrib["classname"].replace(".", "/") + ".py::" + node.attrib["name"] for node in xml.iter("testcase") if list(node.iter("failure"))]
assert xml_ids == receipt["xml_nodeids"] == ids and xml_failed == expected_failures
assert len(list(xml.iter("failure"))) == 2
assert not list(xml.iter("skipped")) and not list(xml.iter("error"))
source = read(HERE / "source-pins-final-v1.json")
runtime_pins = read(HERE / "runtime-input-pins-v1.json")
assert len(source) == 29 and len(runtime_pins) == 30
for relative, expected in source.items():
    assert sha(HERE / "source" / relative) == sha(HERE / "frozen-source-v1" / relative) == runtime_pins[relative] == expected
assert {path.relative_to(HERE / "runtime-source-v1").as_posix(): sha(path) for path in (HERE / "runtime-source-v1").rglob("*") if path.is_file()} == runtime_pins
assert proof["source30_before_after_exact"] and proof["candidate29_raw_exact"]
assert proof["original_full_conftest_without_stub"] and proof["PROJECT_ROOT"] == "/tmp/source"
assert proof["original_conftest_sha256"] == runtime_pins["tests/conftest.py"]
assert proof["python"].startswith("3.14.8 ") and proof["machine"] == "x86_64"
assert proof["uid"] == proof["gid"] == 1000 and proof["HOME"] == "/home/tester"
assert proof["LC_ALL"] == "C" and proof["PYTHONUTF8"] == "0" and proof["utf8_mode"] == 0
assert proof["network_interfaces"] == ["lo"]
assert proof["security_status"] == {"CapEff": "0000000000000000", "NoNewPrivs": "1"}
assert proof["hypothesis_profile"] == "gate" and proof["hypothesis_max_examples"] == 500
assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"]
assert proof["original_52_139_87_suites_rerun"] is False and proof["property_examples_claimed"] is False
cleanup = read(directory / "owned-container-cleanup.json")
assert sha(directory / "owned-container-cleanup.json") == receipt["owned_cleanup_sha256"]
assert cleanup["query_exit"] == 0 and cleanup["query_timeout"] is False and cleanup["owned_absence_confirmed"]
assert cleanup["kill_attempted"] is False
assert cleanup["owned_name"] == receipt["command"][receipt["command"].index("--name") + 1]
for stream in ("stdout", "stderr"):
    path = directory / ("owned-container-query-" + stream + ".txt")
    assert path.read_bytes() == b"" and sha(path) == cleanup["query_" + stream + "_sha256"]
assert terminal["all_owned_names_absent_confirmed"] and terminal["cache_slot_free_claim"]
guard = read(HERE / "actual-guard-root-v1.json")
assert sha(HERE / "actual-guard-root-v1.json") == "2eb66e977aafb7ac038b4fb7ddb725b2f0d58949c10bfd6a16d2eda444214d5c"
assert len(guard["actual_source_pins"]) == 981
for relative, expected in guard["actual_source_pins"].items():
    path = (ROOT / relative).resolve()
    assert path.is_relative_to(ROOT) and ".claude" not in path.parts and not path.name.lower().startswith(".env")
    assert sha(path) == expected
assert len(guard["shared_memory_pins"]) == 2
assert all(sha(Path(path)) == expected for path, expected in guard["shared_memory_pins"].items())
artifacts = {path.relative_to(HERE).as_posix(): sha(path) for path in sorted(RUN.rglob("*")) if path.is_file()}
external_names = ["runtime-root-release-v1.json", "actual-guard-root-v1.json", "runtime-harness-completed-root-review-v1.json",
    "runtime-harness-preparation-v1.json", "run_b8_owner_host_linux_01a16039_v1.py", "run_b8_owner_inner_linux_01a16039_v1.py",
    "runtime-plan-v1.json", "runtime-input-pins-v1.json", "source-pins-final-v1.json",
    "source-static-preparation-packet-linux-01a16039-v1.json", "source-static-completed-root-review-v1.json", "source-static-independent-peer-r11-v1.json"]
external = {name: sha(HERE / name) for name in external_names}
assert sha(RUN / "host_runner.py") == external["run_b8_owner_host_linux_01a16039_v1.py"]
assert sha(RUN / "control/run_inner.py") == external["run_b8_owner_inner_linux_01a16039_v1.py"]
assert sha(RUN / "root-release.json") == external["runtime-root-release-v1.json"]
diagnosis = {"status": "TERMINAL_FIRST_LEG_RED_NO_FIX_OR_RETRY",
    "failure_ids": expected_failures, "observed": "Both fixtures independently alter one of pack_sha256/pack_ref via unchecked model_copy. Original BrainCallRequest._consistent requires the pair to match, so strict snapshot INPUT precedes context grounding. Expected CONTEXT in this fixture is unsupported.",
    "source_anchors": ["src/trader_domain/brain_wire.py:574-585 BrainCallRequest._consistent", "src/trader_domain/brain_ids.py pack_ref_of", "src/trader/agent/brain/prompts.py _make_plan strict request snapshot before stage CONTEXT"],
    "original_wire_sha256": source["src/trader_domain/brain_wire.py"],
    "production_failure_proven": False, "fixture_precondition_gap_proven": True,
    "correction_proposal_only": "Preserve this RED/source29. Separate root scope may keep invalid-pair INPUT negative controls and establish wire-valid wrong paired hash/reference with original pack_ref_of before testing CONTEXT, retaining all other assertions. No production relaxation or parser change warranted by this evidence.",
    "no_changes_or_rerun": True}
write(HERE / "runtime-first-RED-diagnosis-linux-01a16039-v1.json", diagnosis)
packet = {"status": "B8_NEW_MODULES_FIRST_AMD_A_TERMINAL_RED_COMPLETED_AUTHOR_PACKET",
    "epoch": RUN.relative_to(HERE).as_posix(), "terminal_sha256": sha(RUN / "terminal.json"),
    "artifacts": artifacts, "external_basis": external, "source29_pins": source, "runtime30_pins": runtime_pins,
    "observed": {"collected_unique": 65, "module_counts": proof["observed_module_case_counts"],
        "passed_call_cases": 63, "failed_call_cases": 2, "phase_reports": 195,
        "setup_passed": 65, "teardown_passed": 65, "no_collection_error_skip_deselect": True,
        "all_collected_vv_hook_XML_bound": True, "actual_exit": 1,
        "failure_ids": expected_failures, "metadata_AssertionError": "Host conservatively rejects XML failure elements; raw proves functional call-phase failures, not missing infrastructure proof."},
    "not_run": ["amd64-B", "arm64-A", "arm64-B"], "owned_name": cleanup["owned_name"],
    "owned_absence_confirmed": True, "slot_free_confirmed_by_owned_query_receipt": True,
    "source29_frozen29_runtime30_after_exact": True, "actual_guard981_SAME2_hash_after_exact": True,
    "actual_HEAD_origin_status_guards": "Exact approved host checked before/after; closure makes no additional Git invocations.",
    "diagnosis_file": "runtime-first-RED-diagnosis-linux-01a16039-v1.json",
    "diagnosis_sha256": sha(HERE / "runtime-first-RED-diagnosis-linux-01a16039-v1.json"),
    "old_suite_reruns_actual_edits_automatic_fix_retry": False,
    "no_full65_or_fourleg_or_actual_package_phase_acceptance": True,
    "source_author_and_runtime_author_same_disclosed": True,
    "next": "Root plus different execution-artifact peer audit before any correction/retry/new runtime release. Preserve all raw and source epochs.",
    "helper_sha256": sha(Path(__file__))}
write(target, packet)
print(json.dumps({"packet_sha256": sha(target), "diagnosis_sha256": sha(HERE / "runtime-first-RED-diagnosis-linux-01a16039-v1.json"),
    "artifact_pins": len(artifacts), "external_pins": len(external), "observed65": "63PASS+2FAIL", "remaining": "NOTRUN"}))
