"""Completed BC02 raw/source diagnosis only; no classifier repair or execution."""

import ast
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
B8 = HERE.parent
EPOCH = HERE / "continuation-runtime-v2/epoch-1792663879690590200"
OUT = HERE / "BC02-first-oracle-diagnosis-worker-v2.json"
assert not OUT.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(B8).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


assert pin(EPOCH / "terminal.json")["sha256"] == "d302aa4a48af7a8e54f3e7c8666c347c51a8abac538ca3e8f178b9de11a27d0e"
terminal = read(EPOCH / "terminal.json")
assert terminal["status"] == "STOPPED_NOT_ALL_FIVE_CONTINUATION_CASES_CLASSIFIED"
assert len(terminal["cases"]) == 1 and terminal["cases"][0]["case_id"] == "BC02"
assert terminal["observed_first_oracle_kills"] == terminal["prior_BC01_original_credited_kills"] == 0
assert terminal["prior_BC01_classification_unchanged_no_transfer"] and not terminal["BC01_or_baseline_rerun"]
assert terminal["root_release_sha256"] == "b75d51e9f53164a95518a148af6c8ce5f0059e99cd0b3166893b780ebe90d98a"
assert terminal["actual_guard_sha256"] == "6f8bf5f254010ea0c3840d204ae2a710e6dd23a302e0d2d2407090527a94d47b"
assert not any((EPOCH / name).exists() for name in ("BC01", "BC03", "BC04", "BC05", "BC06"))
receipt = read(EPOCH / "BC02/receipt.json")
assert pin(EPOCH / "BC02/receipt.json")["sha256"] == "59715bd8da391ab3a70e98c4c4775767f4ae7d0e0304b0992fefd17624dc8fb0"
assert receipt["classification"] == "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"
assert receipt["exit"] == 1 and not receipt["timed_out"] and not receipt["metadata_errors"]
assert not receipt["first_oracle_functional_kill"] and not receipt["later_assertions_credit"]
assert receipt["owned_absence_confirmed"]
proof = read(EPOCH / "BC02/proof.json")
assert proof == receipt["proof"]
case = read(HERE / "mutants/BC02/case.json")
assert proof["collected_unique_nodeids"] == [case["nodeid"]]
assert [(r["when"], r["outcome"]) for r in proof["phase_reports"]] == [
    ("setup", "passed"), ("call", "failed"), ("teardown", "passed")]
assert proof["collection_errors"] == proof["deselected"] == []
longrepr = proof["phase_reports"][1]["longrepr"]
assert longrepr == receipt["first_oracle_longrepr"]
matches = {key: value in longrepr for key, value in case["first_oracle_rules"].items()}
assert matches == {"class_fragment": True, "source_location_fragment": True,
    "statement_fragment": True, "required_message_fragment": False}
native_message = "Failed: DID NOT RAISE GroundingContractError"
assert longrepr.splitlines()[-1] == "E   " + native_message
xml_raw = (EPOCH / "BC02/junit.xml").read_bytes()
assert sha(xml_raw) == proof["junit_raw_sha256"]
xml = ET.fromstring(xml_raw)
assert len(list(xml.iter("testcase"))) == len(list(xml.iter("failure"))) == 1
assert not list(xml.iter("error")) and not list(xml.iter("skipped"))
failure = next(xml.iter("failure"))
assert failure.text == longrepr and failure.attrib == {"message": native_message}
frames = list(re.finditer(r"^([^:\r\n]+\.py):([0-9]+):(?: in ([^\r\n]+))?$", longrepr, re.MULTILINE))
assert frames and frames[-1].groups() == ("tests/unit/brain/test_output_check_owner.py", "207", "refused")
for stream in ("stdout", "stderr"):
    assert pin(EPOCH / ("BC02/" + stream + ".txt"))["sha256"] == receipt[stream + "_sha256"]
test_path = "tests/unit/brain/test_output_check_owner.py"
old_test, mutant_test = B8 / "source" / test_path, HERE / "mutants/BC02/source" / test_path
assert old_test.read_bytes() == mutant_test.read_bytes()
assert pin(old_test)["sha256"] == "598a5abf776ef842b316208b296db0f643b5bb800b455e36a5274c42dad45203"
tree = ast.parse(old_test.read_bytes())
refused = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "refused")
with_node = refused.body[0]
assert isinstance(with_node, ast.With) and with_node.lineno == 207
with_statement = old_test.read_text().splitlines()[206].strip()
assert with_statement == case["first_oracle_rules"]["statement_fragment"]
selected_name = case["nodeid"].split("::")[1].split("[")[0]
selected = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == selected_name)
assert sha(ast.dump(selected, include_attributes=False).encode()) == case["selected_test_AST_sha256"]
old_source = B8 / "source" / case["changed_path"]
mutant_source = HERE / "mutants/BC02/source" / case["changed_path"]
assert pin(old_source)["sha256"] == case["old_sha256"]
assert pin(mutant_source)["sha256"] == case["new_sha256"]
host = HERE / "run_causal5_continuation_host_worker_v2.py"
assert pin(host)["sha256"] == "103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade"
assert (EPOCH / "host_runner.py").read_bytes() == host.read_bytes()
assert sha((EPOCH / "BC02/control/run_inner.py").read_bytes()) == "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
bc01_terminal = HERE / "runtime/epoch-1792662809654163700/terminal.json"
assert sha(bc01_terminal.read_bytes()) == "07bd6170755401577819834e974efabd46c788c09aefa99e1ce8929239cdd6d2"
assert read(bc01_terminal)["observed_first_oracle_kills"] == 0
report = {
    "status": "COMPLETED_BC02_PLANNED_RAISES_ORACLE_REACHED_REQUIRED_MESSAGE_STYLE_FALSE_NEGATIVE_RECORDED_RED_ZERO_UNCHANGED",
    "author": "worker_failure_review / SAME R11 /01a16039",
    "disclosure": "I authored the continuation-v2 prepared host/classifier. This source/raw diagnosis is not a different execution-artifact audit; Linux and root close those separately.",
    "terminal": pin(EPOCH / "terminal.json"),
    "recorded_facts": {
        "only_BC02_executed": True, "BC03_to_BC06_not_run": True, "BC01_not_rerun": True,
        "exit": 1, "timed_out": False, "metadata_errors": [],
        "setup": "passed", "call": "failed", "teardown": "passed",
        "recorded_classification": receipt["classification"], "recorded_official_kills": 0,
        "original_BC01_official_kills_unchanged": 0, "owned_absence_confirmed": True,
    },
    "first_observed_failure": {
        "last_actual_frame": {"path": frames[-1].group(1), "line": 207, "function": "refused"},
        "statement": with_statement,
        "last_native_line": longrepr.splitlines()[-1],
        "XML_message_exact": native_message,
        "XML_text_matches_hook_longrepr": True,
        "XML_type_attribute_present": False,
        "original_declared_fragment_matches": matches,
        "absent_original_fragment": case["first_oracle_rules"]["required_message_fragment"],
        "frozen_with_AST_sha256": sha(ast.dump(with_node, include_attributes=False).encode()),
        "frozen_test_sha256": pin(old_test)["sha256"],
    },
    "source_explanation": [
        "The single BC02 edit makes the pending gate unconditional while preserving the seen-ID fence. The selected test uses a genuine distinct second request ID and reenters during first journal.begin.",
        "The actual stack ends inside the nested refused helper at line207 with pytest's DID NOT RAISE message: the nested action returned without the required GroundingContractError. That is the planned first missing-refusal statement, not a type error or a later sent/events/assert-Parsed failure.",
        "The first class/location/statement fragments all match. Only the legacy expected class-repr message style is absent: native output names GroundingContractError directly rather than <class 'trader_domain.brain_grounding.GroundingContractError'>. The unmodified DIDNOTRAISE branch therefore fails closed and records UNEXPECTED/zero.",
        "Do not infer that outer first_facts or the later ordinary second call completed, nor donate their later assertions/events or a six/five-case causal result. No new official kill classification is supplied here.",
    ],
    "bounded_future_four_design_only_not_authorized_or_prepared": {
        "only_if_new_root_scope_after_dual_RED_closure": ["BC03", "BC04", "BC05", "BC06"],
        "no_BC01_BC02_or_baseline_rerun_or_relabel": True,
        "raises_cases_BC04_BC05": "Require original frozen selected test file SHA and pytest.raises With AST207 (including GroundingContractError argument), last actual frame fullpath:207/refused and exact source statement, identical XML failure text, exact native XML message Failed: DID NOT RAISE GroundingContractError and exact terminal traceback error line. Keep existing one-ID vv/hook/XML/exit1/callFAIL/other phasesPASS and all class/location checks. No blanket ignore of a missing message.",
        "assert_cases_BC03_BC06": "Existing frozen-assert-source/lastframe/XML assertion matcher remains unchanged unless a separately approved concrete finding requires more.",
        "limits": "Design only: no new harness/plan/mutant/classifier change, execution grant or automatic credit transfer. Actual raw/first oracle still needs different completed review.",
    },
    "no_classifier_source_fixture_or_actual_edits": True,
    "new_product_imports_collection_or_runtime": 0,
    "no_whole_partial_reads_git_sync_HF_SAME2_router_action": True,
    "pins": [pin(path) for path in (
        EPOCH / "terminal.json", EPOCH / "BC02/receipt.json", EPOCH / "BC02/proof.json",
        EPOCH / "BC02/stdout.txt", EPOCH / "BC02/stderr.txt", EPOCH / "BC02/junit.xml",
        EPOCH / "host_runner.py", EPOCH / "root-release.json", EPOCH / "BC02/control/run_inner.py",
        HERE / "mutants/BC02/case.json", host, HERE / "runtime-continuation-plan-v2.json",
        old_source, mutant_source, old_test, mutant_test, bc01_terminal,
    )],
    "next": "Wait for root and different execution-peer closure and a new explicit preparation grant. Both official0 epochs and four unrun cases remain immutable.",
}
OUT.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
print(json.dumps({"path": str(OUT), "sha256": sha(OUT.read_bytes())}))
