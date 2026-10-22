"""Prepare only five unstarted causal cases and a closed assertion classifier."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


OUT = Path(__file__).resolve().parent
HERE = OUT.parent
B8 = HERE.parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)


def write(path: Path, value: object) -> None:
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("ascii"))


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(HERE).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


old203 = read(HERE / "evidence-pins-v1.json")
assert len(old203) == 203
for relative, value in old203.items():
    assert sha((HERE / relative).read_bytes()) == value
old_plan = read(HERE / "runtime-plan-v1.json")
assert sha((HERE / "runtime-plan-v1.json").read_bytes()) == "3aedc01d0bf0f58d2cc1dbad38c04f07aee79c73155579405eebe3c315216351"
epoch = HERE / "runtime/epoch-1792662809654163700"
terminal = read(epoch / "terminal.json")
assert sha((epoch / "terminal.json").read_bytes()) == "07bd6170755401577819834e974efabd46c788c09aefa99e1ce8929239cdd6d2"
assert len(terminal["cases"]) == 1 and terminal["cases"][0]["case_id"] == "BC01"
assert terminal["observed_first_oracle_kills"] == 0 and terminal["cases"][0]["kill"] is False
closed = {
    "first-runtime-RED-completed-root-review-v1.json": "54840d7b95f85f0c8c563d0d7c9d9858febbb2c78de69de5e99509dc5b558159",
    "completed-execution-independent-peer-linux-01a16039-v1.json": "829a425cb3a1df8b031a696ddf41fca1d661332f27aebc4ef5210108c603880c",
    "completed-execution-metadata-diagnosis-independent-peer-linux-01a16039-v1.json": "448ea09a169ea384196529967da5e263d8507b1d48f23e38f8db487b69113151",
    "BC01-first-oracle-diagnosis-worker-v1.json": "0491f85ec23427fb3b4bd0ac1dac3a05b0f02ed04e8049de597c3728cd782394",
}
for relative, value in closed.items():
    assert sha((HERE / relative).read_bytes()) == value
assert not any((epoch / name).exists() for name in ("BC02", "BC03", "BC04", "BC05", "BC06"))
plan = read(HERE / "runtime-plan-v1.json")
plan["cases"] = plan["cases"][1:]
assert [case["id"] for case in plan["cases"]] == ["BC02", "BC03", "BC04", "BC05", "BC06"]
assertion_contracts = []
for case in plan["cases"]:
    if case["first_oracle_rules"]["class_fragment"] != "AssertionError":
        continue
    test_path = case["nodeid"].split("::", 1)[0]
    raw = (HERE / case["source_relative"] / test_path).read_bytes()
    line = int(case["first_oracle_rules"]["source_location_fragment"].split(":")[1])
    tree = ast.parse(raw)
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Assert) and n.lineno == line]
    assert len(nodes) == 1
    node = nodes[0]
    statement = ast.get_source_segment(raw.decode("utf-8"), node)
    assert statement == case["first_oracle_rules"]["statement_fragment"]
    contract = {"path": test_path, "sha256": sha(raw), "line": line,
        "assert_AST_sha256": sha(dump(node).encode()), "statement": statement}
    case["assertion_source_contract"] = contract
    assertion_contracts.append({"id": case["id"], **contract})
assert [row["id"] for row in assertion_contracts] == ["BC03", "BC06"]
plan["status"] = "PREPARED_ONLY_FIVE_UNSTARTED_CONTINUATION_CASES_NO_BC01_OR_BASELINE_RERUN"
raw_names = ["terminal.json", "root-release.json", "host_runner.py", "BC01/receipt.json", "BC01/proof.json",
    "BC01/stdout.txt", "BC01/stderr.txt", "BC01/junit.xml", "BC01/owned-container-cleanup.json",
    "BC01/owned-query-stdout.txt", "BC01/owned-query-stderr.txt", "BC01/start.json"]
prior_pins = {path.relative_to(HERE).as_posix(): sha(path.read_bytes())
              for path in [epoch / name for name in raw_names]}
prior_pins.update(closed)
prior_pins["evidence-pins-v1.json"] = sha((HERE / "evidence-pins-v1.json").read_bytes())
prior_pins["preparation-packet-v1.json"] = sha((HERE / "preparation-packet-v1.json").read_bytes())
for relative, value in prior_pins.items():
    plan["immutable_basis"]["finite-causal6-v1/" + relative] = value
plan["prior_BC01"] = {
    "terminal_path": "runtime/epoch-1792662809654163700/terminal.json",
    "terminal_sha256": prior_pins["runtime/epoch-1792662809654163700/terminal.json"],
    "recorded_classification": "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP",
    "recorded_credited_kills": 0, "observed_statement": "test_prompt_binding.py:154 text-pair inequality",
    "no_automatic_kill_transfer": True, "BC01_or_baseline_rerun": False,
    "completed_root_and_different_peer_pins": closed,
}
plan["first_oracle_policy"] = (
    "Only BC02..BC06, one original selected actual-PASS case each. AssertionError controls BC03/BC06 require "
    "the frozen selected ast.Assert hash/line/source, last actual short-traceback frame+statement, identical "
    "XML failure text, and XML message starting 'assert '. Exit1/callFAIL/setup+teardownPASS/one vv-hook-XML ID "
    "are still mandatory. Failed:DIDNOTRAISE cases retain every original literal check. Survivor zero; "
    "unexpected/infra/source/absence failure stops. Old BC01 remains recorded0/no rerun/no transfer."
)
write(HERE / "runtime-continuation-plan-v2.json", plan)
write(OUT / "prior-BC01-immutable-pins-v2.json", prior_pins)
write(OUT / "declared-assertion-source-contracts-v2.json", assertion_contracts)

old_host = (HERE / "run_causal6_host_r11_v1.py").read_bytes()
old_inner = (HERE / "run_causal6_inner_r11_v1.py").read_bytes()
assert sha(old_host) == "765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088"
assert sha(old_inner) == "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
host = old_host
changes = []


def replace(label: str, before: str, after: str, count: int) -> None:
    global host
    old, new = before.encode(), after.encode()
    assert host.count(old) == count, (label, host.count(old), count)
    host = host.replace(old, new)
    changes.append({"label": label, "count": count, "before": before, "after": after})


classifier_helper = '''def _matches_declared_assertion(case, longrepr, failure):
    """Match only a frozen selected assert at the final actual traceback frame."""
    expected = case["first_oracle_rules"]
    assert set(expected) == {"source_location_fragment", "statement_fragment", "class_fragment"}
    assert expected["class_fragment"] == "AssertionError"
    contract = case["assertion_source_contract"]
    assert set(contract) == {"path", "sha256", "line", "assert_AST_sha256", "statement"}
    test_path = contract["path"]
    assert test_path == case["nodeid"].split("::", 1)[0]
    assert type(contract["line"]) is int and contract["line"] > 0
    raw = (HERE / case["source_relative"] / test_path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
    tree = ast.parse(raw)
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Assert) and n.lineno == contract["line"]]
    assert len(nodes) == 1
    assert hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest() == contract["assert_AST_sha256"]
    assert ast.get_source_segment(raw.decode("utf-8"), nodes[0]) == contract["statement"] == expected["statement_fragment"]
    assert expected["source_location_fragment"] == Path(test_path).name + ":" + str(contract["line"]) + ":"
    assert type(longrepr) is str
    if failure.text != longrepr or type(failure.attrib.get("message")) is not str:
        return False
    if not failure.attrib["message"].startswith("assert "):
        return False
    frames = list(re.finditer(r"^([^:\\r\\n]+\\.py):([0-9]+):(?: in [^\\r\\n]+)?$", longrepr, re.MULTILINE))
    if not frames:
        return False
    last = frames[-1]
    if (last.group(1), int(last.group(2))) != (test_path, contract["line"]):
        return False
    following = longrepr[last.end():].lstrip("\\r\\n").splitlines()
    return bool(following) and following[0].strip() == contract["statement"]


'''
replace("metadata-only host docstring", "Prepared only; fresh root guard/review/release required to execute six cases.",
    "Prepared only; fresh root guard/review/release required for five unstarted continuation cases.", 1)
replace("stdlib AST for frozen assertion metadata only", "import argparse\n", "import argparse\nimport ast\n", 1)
replace("finite trusted assertion matcher insertion", "parser = argparse.ArgumentParser()\n",
    classifier_helper + "parser = argparse.ArgumentParser()\n", 1)
replace("separate root release namespace", "ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A", "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A", 1)
replace("copied immutable inner filename", "run_causal6_inner_r11_v1.py", "run_causal5_continuation_inner_worker_v2.py", 2)
replace("new plan filename", "runtime-plan-v1.json", "runtime-continuation-plan-v2.json", 3)
replace("new preparation carrier", '"preparation-packet-v1.json"', '"continuation-v2/preparation-packet-v2.json"', 1)
replace("exact unstarted five selection", '["BC01", "BC02", "BC03", "BC04", "BC05", "BC06"]',
    '["BC02", "BC03", "BC04", "BC05", "BC06"]', 1)
replace("separate output epoch namespace", 'epoch = HERE / "runtime" /', 'epoch = HERE / "continuation-runtime-v2" /', 1)
replace("clear five-case start status", "ROOT_RELEASED_SIX_SEQUENTIAL_MAXONE_NO_BASELINE_RERUN", "ROOT_RELEASED_FIVE_UNSTARTED_SEQUENTIAL_MAXONE_NO_BC01_OR_BASELINE_RERUN", 1)
replace("distinct owned name prefix", 'owned = "b8-causal6-"', 'owned = "b8-causal5-continuation-"', 1)
replace("distinct owned label", "codex.task=b8-finite-causal6", "codex.task=b8-finite-causal5-continuation", 1)
replace("only declared assert branch changes class matching", 'if all(fragment in first_oracle for fragment in expected.values()):',
    'if (_matches_declared_assertion(case, first_oracle, next(xml.iter("failure")))\n'
    '                    if expected["class_fragment"] == "AssertionError"\n'
    '                    else all(fragment in first_oracle for fragment in expected.values())):', 1)
replace("five expected completions only", "completed = len(rows) == 6", "completed = len(rows) == 5", 1)
replace("five complete terminal status", "ALL_SIX_CLASSIFIED_NO_BASELINE_RERUN", "ALL_FIVE_CONTINUATION_CASES_CLASSIFIED_NO_BC01_OR_BASELINE_RERUN", 1)
replace("five incomplete terminal status", "STOPPED_NOT_ALL_SIX_CLASSIFIED", "STOPPED_NOT_ALL_FIVE_CONTINUATION_CASES_CLASSIFIED", 1)
replace("explicit preserved original zero without transfer", '"actual_or_full_B8_phase_acceptance": False})',
    '"actual_or_full_B8_phase_acceptance": False, "prior_BC01_original_credited_kills": 0,\n'
    '    "prior_BC01_classification_unchanged_no_transfer": True, "BC01_or_baseline_rerun": False})', 1)
replace("five label only", '"all_six_classified": completed', '"all_five_continuation_classified": completed', 1)
ast.parse(host)
inverse = host
for change in reversed(changes):
    new, old = change["after"].encode(), change["before"].encode()
    assert inverse.count(new) == change["count"], change["label"]
    inverse = inverse.replace(new, old)
assert inverse == old_host
assert ast.dump(ast.parse(inverse), include_attributes=True) == ast.dump(ast.parse(old_host), include_attributes=True)
host_path = HERE / "run_causal5_continuation_host_worker_v2.py"
inner_path = HERE / "run_causal5_continuation_inner_worker_v2.py"
assert not host_path.exists() and not inner_path.exists()
host_path.write_bytes(host)
inner_path.write_bytes(old_inner)
write(OUT / "host-whole-inverse-proof-v2.json", {
    "status": "PREPARED_FIVE_CONTINUATION_HOST_WHOLE_ORIGINAL_RAW_AND_AST_INVERSE_EXACT",
    "original_host": pin(HERE / "run_causal6_host_r11_v1.py"), "new_host": pin(host_path),
    "whole_inverse_raw_exact": True, "whole_inverse_AST_including_locations_exact": True,
    "inner_new_raw_exact_original": True, "new_inner": pin(inner_path),
    "only_classifier_selection_namespaces_and_prior_zero_metadata_changed": True,
    "transforms": changes,
    "assertion_contracts": assertion_contracts,
    "DID_NOT_RAISE_original_all_fragment_branch_preserved": True,
    "all_original_kill_survivor_infra_cleanup_and_phase_ID_XML_checks_retained": True,
    "new_product_imports_collection_or_execution": 0,
})
(OUT / "host-v1-to-continuation-v2.diff").write_bytes("".join(difflib.unified_diff(
    old_host.decode().splitlines(keepends=True), host.decode().splitlines(keepends=True),
    fromfile="original-causal6-host", tofile="five-unstarted-continuation-v2-host")).encode())
(OUT / "plan-v1-to-continuation-v2.diff").write_bytes("".join(difflib.unified_diff(
    (HERE / "runtime-plan-v1.json").read_text().splitlines(keepends=True),
    (HERE / "runtime-continuation-plan-v2.json").read_text().splitlines(keepends=True),
    fromfile="original-causal6-plan", tofile="five-unstarted-continuation-v2-plan")).encode())
template = {
    "status": "TEMPLATE_NOT_A_RUNTIME_RELEASE_NO_EXECUTION",
    "required_status_on_future_root_release": "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A",
    "host_sha256": sha(host), "inner_sha256": sha(old_inner),
    "plan_sha256": sha((HERE / "runtime-continuation-plan-v2.json").read_bytes()),
    "preparation_packet_sha256": "ROOT_MUST_PIN_FINAL_PREPARATION_PACKET",
    "root_review_path": "ROOT_MUST_REVIEW_AND_PIN_FINAL_CONTINUATION_V2",
    "root_review_sha256": "ROOT_MUST_PIN_NEW_REVIEW",
    "actual_guard_path": "ROOT_MUST_CHOOSE_FRESH_GUARD",
    "actual_guard_sha256": "ROOT_MUST_PIN_FRESH_GUARD",
    "no_BC01_baseline_rerun_or_old_kill_transfer": True,
}
write(OUT / "runtime-release-template-v2.json", template)
for relative, value in old203.items():
    assert sha((HERE / relative).read_bytes()) == value
for relative, value in prior_pins.items():
    assert sha((HERE / relative).read_bytes()) == value
files = [p for p in sorted(OUT.rglob("*")) if p.is_file()]
files.extend([host_path, inner_path, HERE / "runtime-continuation-plan-v2.json"])
evidence = {p.relative_to(HERE).as_posix(): {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size} for p in files}
write(OUT / "evidence-pins-v2.json", evidence)
packet = {
    "status": "FIVE_UNSTARTED_CONTINUATION_CLASSIFIER_METADATA_ONLY_PREPARED_PENDING_ROOT_AND_DIFFERENT_PEER_REVIEW_NO_EXECUTION",
    "author": "worker_failure_review / SAME R11 /01a16039",
    "authorization": "Root parent task authorized this metadata-only preparation after dual completed RED closure. It is not a runtime release.",
    "host": pin(host_path), "inner": pin(inner_path), "plan": pin(HERE / "runtime-continuation-plan-v2.json"),
    "cases_only": [case["id"] for case in plan["cases"]],
    "original6_snapshots_tests_config_and_all203_raw_unchanged": True,
    "original203_manifest": pin(HERE / "evidence-pins-v1.json"),
    "original203_count": len(old203),
    "prior_BC01_pins": pin(OUT / "prior-BC01-immutable-pins-v2.json"),
    "original_BC01_recorded_zero_and_five_unrun_preserved": True,
    "no_automatic_BC01_kill_transfer_or_BC01_baseline_rerun": True,
    "classifier_delta": "Only declared AssertionError controls BC03/BC06 use frozen original selected ast.Assert line/source/hash plus actual last traceback frame/statement and identical XML.failure.text/message.startswith('assert '). Existing Failed:DIDNOTRAISE BC02/BC04/BC05 retain every original fragment check.",
    "assertion_contracts": pin(OUT / "declared-assertion-source-contracts-v2.json"),
    "whole_inverse_proof": pin(OUT / "host-whole-inverse-proof-v2.json"),
    "attempts_forecast": "Only5 sequential fresh AMD-A selected1 each/MAXONE/hard300/ownedkill30/query30. No run has occurred. All existing exact phases/vv/hook/XML/security/stop/zero-latercredit survive the inverse.",
    "limits": [
        "Frozen test AST is a trusted finite classifier anchor, not general untrusted traceback authentication or an observed exception-class field.",
        "Original BC01 planned assertion was observed under class-literal false-negative, while its official raw classification remains RED/0. This continuation counts only new BC02..BC06 outcomes if later released.",
        "No source/fixture/algorithm/assertion/policy/config repair, runtime/import/collection, actual/HF/SAME2/Git/sync/router/model/network action.",
        "Fresh root review, different peer and exact runtime release with appropriate actual guard required. No current HEAD/SAME2 freeze assumed here.",
    ],
    "evidence_manifest": pin(OUT / "evidence-pins-v2.json"), "evidence_count": len(evidence),
    "executions": 0, "observed_new_kills_or_survivors": None,
}
write(OUT / "preparation-packet-v2.json", packet)
print(json.dumps({"packet": pin(OUT / "preparation-packet-v2.json"), "host": pin(host_path), "plan": pin(HERE / "runtime-continuation-plan-v2.json")}))
