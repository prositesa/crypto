"""Prepare four unstarted jobs and a finite frozen pytest.raises oracle; no runtime."""

import ast
import difflib
import hashlib
import json
from pathlib import Path


OUT = Path(__file__).resolve().parent
HERE = OUT.parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
STATUS = "ROOT_RELEASE_B8_FINITE_CAUSAL4_CONTINUATION_AMD_A"


def write(path: Path, value: object) -> None:
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("ascii"))


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(HERE).as_posix(), "sha256": sha(raw), "bytes": len(raw)}


old203 = read(HERE / "evidence-pins-v1.json")
old40 = read(HERE / "continuation-v2/evidence-pins-v2.json")
assert len(old203) == 203 and len(old40) == 40
for relative, expected in old203.items():
    assert sha((HERE / relative).read_bytes()) == expected
for relative, expected in old40.items():
    assert sha((HERE / relative).read_bytes()) == expected["sha256"]
closed = {
    "continuation-v2/first-runtime-RED-completed-root-review-v2.json": "20102c34c84318836c039fe7279a8758359990e085cced7ce6e8f6512bee8de5",
    "continuation-v2/completed-execution-independent-peer-linux-01a16039-v2.json": "e441f61b475378b95fdf21443e6f9b40cee691aa6b82a8ef6fbf8c9fb2c96713",
    "continuation-v2/completed-execution-BC02-metadata-diagnosis-independent-peer-linux-01a16039-v2.json": "df469a34b4105f236673303f85f65e57134b558f1ddf0be05a9619e694aa59f2",
    "BC02-first-oracle-diagnosis-worker-v2.json": "ce4a0bde9cc1756a5bd744303c3b9c65b7140e1a708959204be5f2560dabfd13",
    "continuation-v2/preparation-packet-v2.json": "358cba7551abcee67d9baca8e3508d373b1c82362c1d2b7b47f31027e64073bd",
    "continuation-v2/evidence-pins-v2.json": "65f69aa03fa8ee476f9f1fb61886fcaf49fb0145c51168fcff7dab6af181e6f4",
}
for relative, expected in closed.items():
    assert sha((HERE / relative).read_bytes()) == expected
epoch = HERE / "continuation-runtime-v2/epoch-1792663879690590200"
terminal = read(epoch / "terminal.json")
assert sha((epoch / "terminal.json").read_bytes()) == "d302aa4a48af7a8e54f3e7c8666c347c51a8abac538ca3e8f178b9de11a27d0e"
assert len(terminal["cases"]) == 1 and terminal["cases"][0]["case_id"] == "BC02"
assert terminal["observed_first_oracle_kills"] == terminal["prior_BC01_original_credited_kills"] == 0
assert not any((epoch / name).exists() for name in ("BC01", "BC03", "BC04", "BC05", "BC06"))
plan_path_v2 = HERE / "runtime-continuation-plan-v2.json"
assert sha(plan_path_v2.read_bytes()) == "1e223d1fd7b2981416873fc98de7a5e3653089297987851aa69cdbd3b62d8125"
plan = read(plan_path_v2)
plan["cases"] = plan["cases"][1:]
assert [case["id"] for case in plan["cases"]] == ["BC03", "BC04", "BC05", "BC06"]
contracts = []
for case in plan["cases"]:
    if case["id"] not in ("BC04", "BC05"):
        continue
    test_path = case["nodeid"].split("::", 1)[0]
    raw = (HERE / case["source_relative"] / test_path).read_bytes()
    tree = ast.parse(raw)
    helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "refused")
    with_node = helper.body[0]
    assert isinstance(with_node, ast.With) and with_node.lineno == 207
    assert dump(with_node) == dump(ast.parse("with pytest.raises(GroundingContractError) as caught:\n    action()\n").body[0])
    imported = next(n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_grounding")
    assert dump(imported) == dump(ast.parse("from trader_domain.brain_grounding import GroundingContractError").body[0])
    pytest_import = next(n for n in tree.body if isinstance(n, ast.Import) and any(a.name == "pytest" for a in n.names))
    assert dump(pytest_import) == dump(ast.parse("import pytest").body[0])
    selected_name = case["nodeid"].split("::", 1)[1].split("[", 1)[0]
    selected = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == selected_name)
    assert sha(dump(selected).encode()) == case["selected_test_AST_sha256"]
    contract = {
        "path": test_path, "sha256": sha(raw), "line": 207, "helper": "refused",
        "selected_test_AST_sha256": sha(dump(selected).encode()),
        "helper_AST_sha256": sha(dump(helper).encode()), "with_AST_sha256": sha(dump(with_node).encode()),
        "exception_import_AST_sha256": sha(dump(imported).encode()),
        "pytest_import_AST_sha256": sha(dump(pytest_import).encode()),
        "statement": "with pytest.raises(GroundingContractError) as caught:",
        "native_exact_message": "Failed: DID NOT RAISE GroundingContractError",
    }
    assert case["first_oracle_rules"]["required_message_fragment"] == "DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
    case["raises_source_contract"] = contract
    contracts.append({"id": case["id"], **contract})
assert [c["id"] for c in contracts] == ["BC04", "BC05"]
plan["status"] = "PREPARED_ONLY_FOUR_UNSTARTED_CONTINUATION_CASES_NO_BC01_BC02_OR_BASELINE_RERUN"
plan["future_release_required"]["status"] = STATUS
raw_names = ["terminal.json", "root-release.json", "host_runner.py", "BC02/receipt.json", "BC02/proof.json",
    "BC02/stdout.txt", "BC02/stderr.txt", "BC02/junit.xml", "BC02/owned-container-cleanup.json",
    "BC02/owned-query-stdout.txt", "BC02/owned-query-stderr.txt", "BC02/start.json"]
prior_pins = {path.relative_to(HERE).as_posix(): sha(path.read_bytes()) for path in [epoch / n for n in raw_names]}
prior_pins.update(closed)
for relative, value in prior_pins.items():
    plan["immutable_basis"]["finite-causal6-v1/" + relative] = value
plan["prior_BC02"] = {
    "terminal_path": "continuation-runtime-v2/epoch-1792663879690590200/terminal.json",
    "terminal_sha256": "d302aa4a48af7a8e54f3e7c8666c347c51a8abac538ca3e8f178b9de11a27d0e",
    "recorded_classification": "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP", "recorded_credited_kills": 0,
    "observed_statement": "frozen refused helper pytest.raises at test_output_check_owner.py:207",
    "no_automatic_kill_transfer": True, "BC01_BC02_or_baseline_rerun": False,
    "completed_root_and_different_peer_pins": closed,
}
plan["first_oracle_policy"] = (
    "Only four unstarted BC03..BC06. Strict assertion matcher BC03/BC06 is unchanged. BC04/BC05 retain "
    "their old required fully-qualified spelling as historical metadata, and a new exact native raises "
    "matcher requires original test SHA, selected-test/helper/With/import AST anchors, final actual "
    "refused frame207/header and matching XML text with exact native Failed: DID NOT RAISE "
    "GroundingContractError message. Existing selected1/three phases/vv/XML/security/zero-survivor/stop guards "
    "remain. Old BC01 and BC02 official0 stay unchanged; no rerun, credit transfer or baseline."
)
plan_path = HERE / "runtime-continuation-plan-v3.json"
write(plan_path, plan)
write(OUT / "prior-BC02-immutable-pins-v3.json", prior_pins)
write(OUT / "declared-raises-source-contracts-v3.json", contracts)

old_host = (HERE / "run_causal5_continuation_host_worker_v2.py").read_bytes()
old_inner = (HERE / "run_causal5_continuation_inner_worker_v2.py").read_bytes()
assert sha(old_host) == "103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade"
assert sha(old_inner) == "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
host = old_host
changes = []


def replace(label: str, before: str, after: str, count: int) -> None:
    global host
    old, new = before.encode(), after.encode()
    assert host.count(old) == count, (label, host.count(old), count)
    host = host.replace(old, new)
    changes.append({"label": label, "count": count, "before": before, "after": after})


raises_helper = '''def _matches_declared_raises(case, longrepr, failure):
    """Match the frozen original pytest.raises helper and exact native message."""
    assert case["id"] in ("BC04", "BC05")
    expected = case["first_oracle_rules"]
    assert set(expected) == {"class_fragment", "source_location_fragment", "statement_fragment", "required_message_fragment"}
    assert expected["class_fragment"] == "Failed: DID NOT RAISE"
    assert expected["required_message_fragment"] == "DID NOT RAISE <class 'trader_domain.brain_grounding.GroundingContractError'>"
    contract = case["raises_source_contract"]
    assert set(contract) == {"path", "sha256", "line", "helper", "selected_test_AST_sha256", "helper_AST_sha256", "with_AST_sha256", "exception_import_AST_sha256", "pytest_import_AST_sha256", "statement", "native_exact_message"}
    assert contract["path"] == case["nodeid"].split("::", 1)[0]
    assert contract["line"] == 207 and contract["helper"] == "refused"
    raw = (HERE / case["source_relative"] / contract["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
    tree = ast.parse(raw)
    selected_name = case["nodeid"].split("::", 1)[1].split("[", 1)[0]
    selected = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == selected_name)
    helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "refused")
    with_node = helper.body[0]
    imported = next(n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_grounding")
    pytest_import = next(n for n in tree.body if isinstance(n, ast.Import) and any(a.name == "pytest" for a in n.names))
    for node, key in ((selected, "selected_test_AST_sha256"), (helper, "helper_AST_sha256"), (with_node, "with_AST_sha256"), (imported, "exception_import_AST_sha256"), (pytest_import, "pytest_import_AST_sha256")):
        assert hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest() == contract[key]
    assert contract["selected_test_AST_sha256"] == case["selected_test_AST_sha256"]
    assert isinstance(with_node, ast.With) and with_node.lineno == contract["line"]
    assert ast.dump(with_node, include_attributes=False) == ast.dump(ast.parse("with pytest.raises(GroundingContractError) as caught:\\n    action()\\n").body[0], include_attributes=False)
    assert ast.dump(imported, include_attributes=False) == ast.dump(ast.parse("from trader_domain.brain_grounding import GroundingContractError").body[0], include_attributes=False)
    assert ast.dump(pytest_import, include_attributes=False) == ast.dump(ast.parse("import pytest").body[0], include_attributes=False)
    header = ast.get_source_segment(raw.decode("utf-8"), with_node).splitlines()[0].strip()
    assert header == contract["statement"] == expected["statement_fragment"]
    assert expected["source_location_fragment"] == Path(contract["path"]).name + ":207: in refused"
    assert contract["native_exact_message"] == "Failed: DID NOT RAISE GroundingContractError"
    assert type(longrepr) is str
    if failure.text != longrepr or failure.attrib.get("message") != contract["native_exact_message"]:
        return False
    frames = list(re.finditer(r"^([^:\\r\\n]+\\.py):([0-9]+):(?: in ([^\\r\\n]+))?$", longrepr, re.MULTILINE))
    if not frames or frames[-1].groups() != (contract["path"], "207", "refused"):
        return False
    following = longrepr[frames[-1].end():].lstrip("\\r\\n").splitlines()
    return (bool(following) and following[0].strip() == header
        and longrepr.splitlines()[-1] == "E   " + contract["native_exact_message"]
        and expected["class_fragment"] in longrepr)


'''
replace("four-case host description", "five unstarted continuation cases.", "four unstarted continuation cases.", 1)
replace("new finite raises matcher insertion only", "parser = argparse.ArgumentParser()\n", raises_helper + "parser = argparse.ArgumentParser()\n", 1)
replace("FOUR runtime release enum", "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A", STATUS, 1)
replace("inner copy filename only", "run_causal5_continuation_inner_worker_v2.py", "run_causal4_continuation_inner_worker_v3.py", 2)
replace("plan filename", "runtime-continuation-plan-v2.json", "runtime-continuation-plan-v3.json", 3)
replace("packet filename", "continuation-v2/preparation-packet-v2.json", "continuation-v3/preparation-packet-v3.json", 1)
replace("exact remaining four selection", '["BC02", "BC03", "BC04", "BC05", "BC06"]', '["BC03", "BC04", "BC05", "BC06"]', 1)
replace("new output epoch namespace", 'epoch = HERE / "continuation-runtime-v2" /', 'epoch = HERE / "continuation-runtime-v3" /', 1)
replace("four-case start label", "ROOT_RELEASED_FIVE_UNSTARTED_SEQUENTIAL_MAXONE_NO_BC01_OR_BASELINE_RERUN", "ROOT_RELEASED_FOUR_UNSTARTED_SEQUENTIAL_MAXONE_NO_BC01_BC02_OR_BASELINE_RERUN", 1)
replace("owned name prefix", "b8-causal5-continuation-", "b8-causal4-continuation-", 1)
replace("owned label", "codex.task=b8-finite-causal5-continuation", "codex.task=b8-finite-causal4-continuation", 1)
replace("replace only DIDNOTRAISE branch", "else all(fragment in first_oracle for fragment in expected.values())):",
    'else _matches_declared_raises(case, first_oracle, next(xml.iter("failure")))):', 1)
replace("selected-four receipt label", "source30_and_selected_five_before_after_exact", "source30_and_selected_four_before_after_exact", 1)
replace("four expected completions", "completed = len(rows) == 5", "completed = len(rows) == 4", 1)
replace("four completed status", "ALL_FIVE_CONTINUATION_CASES_CLASSIFIED_NO_BC01_OR_BASELINE_RERUN", "ALL_FOUR_CONTINUATION_CASES_CLASSIFIED_NO_BC01_BC02_OR_BASELINE_RERUN", 1)
replace("four incomplete status", "STOPPED_NOT_ALL_FIVE_CONTINUATION_CASES_CLASSIFIED", "STOPPED_NOT_ALL_FOUR_CONTINUATION_CASES_CLASSIFIED", 1)
replace("explicit BC02 original zero no transfer", '"prior_BC01_classification_unchanged_no_transfer": True, "BC01_or_baseline_rerun": False})',
    '"prior_BC01_classification_unchanged_no_transfer": True, "BC01_or_baseline_rerun": False,\n'
    '    "prior_BC02_original_credited_kills": 0, "prior_BC02_classification_unchanged_no_transfer": True, "BC02_or_baseline_rerun": False})', 1)
replace("four event label", '"all_five_continuation_classified": completed', '"all_four_continuation_classified": completed', 1)
tree = ast.parse(host)
old_tree = ast.parse(old_host)
assert_matcher = lambda t: next(n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == "_matches_declared_assertion")
assert ast.dump(assert_matcher(tree), include_attributes=True) == ast.dump(assert_matcher(old_tree), include_attributes=True)
assert {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
        and n.value.startswith("ROOT_RELEASE_B8_FINITE_")} == {STATUS}
assert plan["future_release_required"]["status"] == STATUS
inverse = host
for change in reversed(changes):
    before, after = change["before"].encode(), change["after"].encode()
    assert inverse.count(after) == change["count"], change["label"]
    inverse = inverse.replace(after, before)
assert inverse == old_host
assert ast.dump(ast.parse(inverse), include_attributes=True) == ast.dump(old_tree, include_attributes=True)
host_path = HERE / "run_causal4_continuation_host_worker_v3.py"
inner_path = HERE / "run_causal4_continuation_inner_worker_v3.py"
assert not host_path.exists() and not inner_path.exists()
host_path.write_bytes(host)
inner_path.write_bytes(old_inner)
write(OUT / "host-whole-inverse-proof-v3.json", {
    "status": "FOUR_CONTINUATION_WHOLE_HOST_RAW_AND_LOCATION_AST_INVERSE_EXACT_V2",
    "old_host": pin(HERE / "run_causal5_continuation_host_worker_v2.py"), "new_host": pin(host_path),
    "strict_AssertionError_matcher_whole_AST_including_locations_exact": True,
    "whole_inverse_raw_and_AST_including_locations_exact": True,
    "inner_original629f_raw_exact": True,
    "transforms": changes,
    "only_new_raises_matcher_four_selection_and_labels_prior_zero_metadata_changed": True,
})
(OUT / "host-v2-to-continuation-v3.diff").write_bytes("".join(difflib.unified_diff(
    old_host.decode().splitlines(keepends=True), host.decode().splitlines(keepends=True),
    fromfile="immutable-five-continuation-v2-host", tofile="four-unstarted-continuation-v3-host")).encode())
(OUT / "plan-v2-to-continuation-v3.diff").write_bytes("".join(difflib.unified_diff(
    plan_path_v2.read_text().splitlines(keepends=True), plan_path.read_text().splitlines(keepends=True),
    fromfile="immutable-five-continuation-v2-plan", tofile="four-unstarted-continuation-v3-plan")).encode())
template = {
    "status": "TEMPLATE_NOT_A_RUNTIME_RELEASE_NO_EXECUTION",
    "required_status_on_future_root_release": STATUS,
    "host_sha256": sha(host), "inner_sha256": sha(old_inner), "plan_sha256": sha(plan_path.read_bytes()),
    "preparation_packet_sha256": "ROOT_MUST_PIN_FINAL_PREPARATION_PACKET_AFTER_ROOT_AND_DIFFERENT_PEER_REVIEW",
    "root_review_path": "ROOT_MUST_REVIEW_AND_PIN_FOUR_CONTINUATION_V3",
    "root_review_sha256": "ROOT_MUST_PIN_NEW_REVIEW",
    "actual_guard_path": "ROOT_MUST_CHOOSE_AND_PIN_APPROPRIATE_FRESH_GUARD",
    "actual_guard_sha256": "ROOT_MUST_PIN_FRESH_GUARD",
    "no_BC01_BC02_baseline_rerun_or_old_zero_transfer": True,
    "placeholder_note": "Final packet SHA is explicitly a future root-authored release input. It is not self-referentially inserted here and is not execution authority.",
}
assert template["required_status_on_future_root_release"] == plan["future_release_required"]["status"] == STATUS
write(OUT / "runtime-release-template-v3.json", template)
for relative, value in old203.items():
    assert sha((HERE / relative).read_bytes()) == value
for relative, value in old40.items():
    assert sha((HERE / relative).read_bytes()) == value["sha256"]
for relative, value in prior_pins.items():
    assert sha((HERE / relative).read_bytes()) == value
files = [p for p in sorted(OUT.rglob("*")) if p.is_file()]
files.extend([host_path, inner_path, plan_path])
evidence = {p.relative_to(HERE).as_posix(): {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size} for p in files}
write(OUT / "evidence-pins-v3.json", evidence)
packet = {
    "status": "FOUR_UNSTARTED_CONTINUATION_SOURCE_HARNESS_METADATA_ONLY_PREPARED_NO_RUNTIME_RELEASE",
    "author": "worker_failure_review / SAME R11 /01a16039",
    "host": pin(host_path), "inner": pin(inner_path), "plan": pin(plan_path),
    "cases_only": [case["id"] for case in plan["cases"]],
    "runtime_release_status_enum_consistent_host_plan_template": STATUS,
    "original203_and_v2new40_raw_unchanged": True,
    "original_6_snapshots_tests_config_sources_and_old2_raw_epochs_untouched": True,
    "prior_BC02_completed_root_and_different_peer_bound": closed,
    "prior_raw_manifest": pin(OUT / "prior-BC02-immutable-pins-v3.json"),
    "official_BC01_and_BC02_zero_unchanged_no_rerun_or_transfer": True,
    "new_raises_contract": pin(OUT / "declared-raises-source-contracts-v3.json"),
    "raises_matcher_scope": "Only BC04/BC05. Frozen original selected file, selected test, helper/With207/whole exception import and pytest import AST anchors; final actual helper frame+following exact header; XML failure text identical to hook and exact native message+terminal error line. Old fully-qualified message spelling stays historical in unchanged original case rules.",
    "strict_assert_matcher_BC03_BC06_whole_AST_and_locations_unchanged": True,
    "whole_host_inverse": pin(OUT / "host-whole-inverse-proof-v3.json"),
    "functional_or_classifier_executions_product_imports_collection": 0,
    "attempts_forecast": "Four sequential fresh AMD-A selected1 jobs only if separately released; original300/kill30/query30/MAXONE/security/phases/vv/XML/raw retention/stop unexpected and zero survivor/later-assertion credit unchanged.",
    "future_template": pin(OUT / "runtime-release-template-v3.json"),
    "limits": [
        "No BC01, BC02 or baseline rerun; no official-zero reclassification or donated old kill. This packet observes no new kill or survivor.",
        "Frozen source/traceback classifier metadata is specific to these finite trusted tests, not general exception or arbitrary Python provenance authority.",
        "Existing B8_CAUSAL6_RESULT inner marker is compatibility text from immutable inner629f, not a six-case execution claim.",
        "No source/fixture/algorithm/test/config/policy/actual/HF/SAME2/Git/sync/router/model/network changes or current guard/HEAD assumptions.",
        "Root and different source/harness peer must review final packet; a separate exact root release must supply the final packet digest and appropriate fresh guard. Root schedules MAXONE; no execution is authorized here.",
    ],
    "evidence_manifest": pin(OUT / "evidence-pins-v3.json"), "evidence_count": len(evidence),
    "observed_new_kills_or_survivors": None,
}
write(OUT / "preparation-packet-v3.json", packet)
print(json.dumps({"packet": pin(OUT / "preparation-packet-v3.json"), "host": pin(host_path), "plan": pin(plan_path)}))
