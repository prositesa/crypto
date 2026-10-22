"""Read completed BC01 raw and source only; preserve its recorded RED/zero-kill state."""

import ast
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
B8 = HERE.parent
EPOCH = HERE / "runtime/epoch-1792662809654163700"
OUT = HERE / "BC01-first-oracle-diagnosis-worker-v1.json"
assert not OUT.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(B8).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


assert pin(EPOCH / "terminal.json")["sha256"] == "07bd6170755401577819834e974efabd46c788c09aefa99e1ce8929239cdd6d2"
terminal = read(EPOCH / "terminal.json")
assert terminal["status"] == "STOPPED_NOT_ALL_SIX_CLASSIFIED"
assert len(terminal["cases"]) == 1 and terminal["cases"][0]["case_id"] == "BC01"
assert terminal["observed_first_oracle_kills"] == 0
assert not terminal["cases"][0]["kill"] and not terminal["cases"][0]["continue_next"]
assert terminal["root_release_sha256"] == "c5c9dd9e40d82dac51da3ac35c55288b72d6184ffd2e26d64a5d10f0c9b6d0ce"
assert terminal["actual_guard_sha256"] == "1ec60ba03822848c88767b0e7f2fe21945fb4cb10f5ed7a790480a51f72f6d75"
receipt = read(EPOCH / "BC01/receipt.json")
assert pin(EPOCH / "BC01/receipt.json")["sha256"] == terminal["cases"][0]["receipt_sha256"]
assert receipt["classification"] == "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"
assert receipt["exit"] == 1 and not receipt["timed_out"] and not receipt["metadata_errors"]
assert not receipt["first_oracle_functional_kill"] and not receipt["later_assertions_credit"]
assert receipt["owned_absence_confirmed"] and receipt["source30_and_all_six_before_after_exact"]
proof = read(EPOCH / "BC01/proof.json")
assert proof == receipt["proof"]
case = read(HERE / "mutants/BC01/case.json")
assert proof["collected_unique_nodeids"] == [case["nodeid"]]
assert [(r["when"], r["outcome"]) for r in proof["phase_reports"]] == [
    ("setup", "passed"), ("call", "failed"), ("teardown", "passed")]
assert proof["collection_errors"] == proof["deselected"] == []
longrepr = proof["phase_reports"][1]["longrepr"]
assert longrepr == receipt["first_oracle_longrepr"]
matches = {key: value in longrepr for key, value in case["first_oracle_rules"].items()}
assert matches == {"source_location_fragment": True, "statement_fragment": True, "class_fragment": False}
xml_raw = (EPOCH / "BC01/junit.xml").read_bytes()
assert sha(xml_raw) == proof["junit_raw_sha256"]
xml = ET.fromstring(xml_raw)
assert len(list(xml.iter("testcase"))) == len(list(xml.iter("failure"))) == 1
assert not list(xml.iter("error")) and not list(xml.iter("skipped"))
failure = next(xml.iter("failure"))
assert failure.text == longrepr and "type" not in failure.attrib
assert "AssertionError" not in longrepr
for stream in ("stdout", "stderr"):
    assert pin(EPOCH / ("BC01/" + stream + ".txt"))["sha256"] == receipt[stream + "_sha256"]
test_path = "tests/unit/brain/test_prompt_binding.py"
old_test = B8 / "source" / test_path
mutant_test = HERE / "mutants/BC01/source" / test_path
assert old_test.read_bytes() == mutant_test.read_bytes()
assert pin(old_test)["sha256"] == "dc08bb1161511a8e219edabc2b350c2bb968991232e35c2ea4872d284361e3a4"
test_tree = ast.parse(old_test.read_bytes())
function_name = case["nodeid"].split("::")[1]
test_fn = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name == function_name)
assert sha(ast.dump(test_fn, include_attributes=False).encode()) == case["selected_test_AST_sha256"]
assert old_test.read_text().splitlines()[153].strip() == case["first_oracle_rules"]["statement_fragment"]
old_source = B8 / "source" / case["changed_path"]
mutant_source = HERE / "mutants/BC01/source" / case["changed_path"]
assert pin(old_source)["sha256"] == case["old_sha256"]
assert pin(mutant_source)["sha256"] == case["new_sha256"]
host = HERE / "run_causal6_host_r11_v1.py"
assert pin(host)["sha256"] == "765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088"
assert (EPOCH / "host_runner.py").read_bytes() == host.read_bytes()
assert sha((EPOCH / "BC01/control/run_inner.py").read_bytes()) == "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
prior_peer = HERE / "preparation-independent-source-harness-review-worker-v1.json"
assert pin(prior_peer)["sha256"] == "fd367824e18eb72bed433e00be2f65741c2e4d537dca3ef07d72f1f613f400d1"
assert not any((EPOCH / name).exists() for name in ("BC02", "BC03", "BC04", "BC05", "BC06"))
report = {
    "status": "COMPLETED_BC01_FIRST_ORACLE_DIAGNOSED_CLASS_FRAGMENT_FORMAT_ASSUMPTION_RECORDED_RED_ZERO_KILL_UNCHANGED",
    "author": "worker_failure_review / SAME R11 /01a16039",
    "disclosure": "I was the source/harness preparation peer fd367. This is a completed-raw diagnosis, not a different execution-artifact audit or independent source-author claim. Linux and root own their separate terminal audits.",
    "terminal": pin(EPOCH / "terminal.json"),
    "recorded_facts": {
        "only_BC01_executed": True, "BC02_to_BC06_not_run": True,
        "case_id": "BC01", "pytest_exit": 1, "timed_out": False,
        "setup": "passed", "call": "failed", "teardown": "passed",
        "metadata_errors": [], "recorded_classification": receipt["classification"],
        "recorded_kills": 0, "recorded_continue_next": False,
        "owned_absence_confirmed": True,
    },
    "actual_first_failure": {
        "location": "tests/unit/brain/test_prompt_binding.py:154",
        "statement": case["first_oracle_rules"]["statement_fragment"],
        "bounded_first_three_lines": longrepr.splitlines()[:3],
        "planned_rule_matches": matches,
        "hook_XML_failure_text_exact": True,
        "XML_failure_type_attribute_present": False,
        "literal_AssertionError_in_short_longrepr": False,
        "semantic_exception_type_note": "The source assertion is the failing statement; AssertionError is the language/source inference, not a separately captured runtime exception-class field. The current classifier searched for an absent literal in the short traceback text.",
    },
    "source_causal_explanation": [
        "The sole BC01 edit renders a fresh EvidencePack.seal(as_of_exch_ms=held_pack.as_of_exch_ms,symbols=held_pack.symbols), omitting SelfReview in both request texts while retaining the actual original held pack for context/binding.",
        "The unchanged test reaches line154 after asserting both held plans exist, equal market hashes, and unequal original full-pack hashes. The actual line154 fails because the two core-text-pair hashes are equal, precisely the planned first statement; no constructor/early context refusal or later frame assertion is the observed failure.",
        "Host code requires all first_oracle_rules.values() as literal substrings. Location and full statement match, but --tb=short assertion rewriting emitted E assert rather than the literal AssertionError. That single absent class literal explains recorded UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP.",
        "The machine classifier and terminal correctly fail closed under their prepared contract; this report preserves their RED/zero-kill and five-unrun facts. It does not retroactively alter class rules, count a kill, claim all six causal results, or credit any later user-text/frame inequality assertions.",
    ],
    "prior_preparation_review_limit_exposed": "fd367 checked the declared class/location/statement matcher and source reachability without executing the mutant. It did not establish that pytest's future short assertion longrepr would contain its class name. This completed raw disproves that format assumption for BC01; the observed source oracle and the stricter machine-classification result are kept separate.",
    "no_execution_or_repair": True,
    "no_actual_HF_SAME2_Git_sync_router_or_whole_partial_reads": True,
    "pins": [pin(path) for path in (
        EPOCH / "terminal.json", EPOCH / "BC01/receipt.json", EPOCH / "BC01/proof.json",
        EPOCH / "BC01/stdout.txt", EPOCH / "BC01/stderr.txt", EPOCH / "BC01/junit.xml",
        EPOCH / "host_runner.py", EPOCH / "root-release.json", EPOCH / "BC01/control/run_inner.py",
        HERE / "mutants/BC01/case.json", HERE / "runtime-plan-v1.json", host,
        old_source, mutant_source, old_test, mutant_test, prior_peer,
    )],
    "next": "Root and different execution peer close the completed RED epoch; any classifier change, continuation or new execution requires its own explicit scope/epoch/release. No such action is authorized here.",
}
OUT.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
print(json.dumps({"path": str(OUT), "sha256": sha(OUT.read_bytes())}))
