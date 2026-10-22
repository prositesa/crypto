"""Prepare a terminal-only auditor without reading current runtime artifacts."""
import ast
import hashlib
import json
from pathlib import Path

V = Path(__file__).resolve().parent
F = V.parent
old = F / "audit_causal5_continuation_completed_independent_linux_01a16039_v2.py"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(old) == "069c78c2a4d8dc2547d24ad06b1c0efa51df8cc250dbf80d73d625847b26948c"
source = old.read_text()
edits = []


def replace(before, after, count=1):
    global source
    assert source.count(before) == count, (before, source.count(before))
    source = source.replace(before, after)
    edits.append({"before_sha256": hashlib.sha256(before.encode()).hexdigest(),
                  "after_sha256": hashlib.sha256(after.encode()).hexdigest(), "count": count})


for before, after in [
    ("finite5 continuation terminal artifact auditor", "finite4 continuation terminal artifact auditor"),
    ("103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade", "15e742852a21399c4a8978900a97c945bc67bfe93149786027c6cdb047df546e"),
    ("1e223d1fd7b2981416873fc98de7a5e3653089297987851aa69cdbd3b62d8125", "036a2c6685b302b0ef2f7a084bfb463425e5820bd90526ba91da5160c30c8c5f"),
    ("358cba7551abcee67d9baca8e3508d373b1c82362c1d2b7b47f31027e64073bd", "c3cc99337bab41a4dc88d435c2eb2ffcc8c1f4e715ef82368799619fd71e62a2"),
    ("6b3abbe25221c6fb8e8a420794a14863fd2e16d9bbd913f736b4f703934e36aa", "3a67faed65e3c13433b724df1a5f2fd95877ef867bafe74c8f233ffde056643b"),
    ("a216913c1e6c33fd19cf78e63ef52674a326585014329aa5f783866e2d27e512", "93f02eae307037eb578ca8faf111eba14feea4d647bcc09d9810352ed03f9e97"),
    ("b75d51e9f53164a95518a148af6c8ce5f0059e99cd0b3166893b780ebe90d98a", "9ebdf47ce28b8bdde850677146269039799e1bcec7b34f2a193307caa3ac7977"),
    ("6f8bf5f254010ea0c3840d204ae2a710e6dd23a302e0d2d2407090527a94d47b", "7b06ad74879b0be7337a08574b71530489adc91079a4e0247efb0fd583589f1d"),
]:
    replace(before, after)

tree = ast.parse(source)
fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "first_oracle")
branch = fn.body[7]
assert isinstance(branch, ast.If) and ast.unparse(branch.test) == "rules['class_fragment'] != 'AssertionError'"
old_branch = ast.get_source_segment(source, branch)
new_branch = '''if rules["class_fragment"] != "AssertionError":
        assert case["id"] in {"BC04", "BC05"}
        contract = case["raises_source_contract"]
        assert contract["path"] == case["nodeid"].split("::", 1)[0]
        raw = contained(HERE / case["source_relative"], contract["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
        test_tree = ast.parse(raw)
        selected_name = case["nodeid"].split("::", 1)[1].split("[", 1)[0]
        selected = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name == selected_name)
        helper = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name == "refused")
        with_node = helper.body[0]
        imported = next(n for n in test_tree.body if isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_grounding")
        pytest_import = next(n for n in test_tree.body if isinstance(n, ast.Import) and any(a.name == "pytest" for a in n.names))
        for node, key in ((selected, "selected_test_AST_sha256"), (helper, "helper_AST_sha256"), (with_node, "with_AST_sha256"), (imported, "exception_import_AST_sha256"), (pytest_import, "pytest_import_AST_sha256")):
            assert hashlib.sha256(dump(node).encode()).hexdigest() == contract[key]
        assert contract["selected_test_AST_sha256"] == case["selected_test_AST_sha256"]
        assert isinstance(with_node, ast.With) and with_node.lineno == contract["line"] == 207
        assert dump(with_node) == dump(ast.parse("with pytest.raises(GroundingContractError) as caught:\\n    action()\\n").body[0])
        assert dump(imported) == dump(ast.parse("from trader_domain.brain_grounding import GroundingContractError").body[0])
        assert dump(pytest_import) == dump(ast.parse("import pytest").body[0])
        header = ast.get_source_segment(raw.decode(), with_node).splitlines()[0].strip()
        assert header == contract["statement"] == rules["statement_fragment"]
        assert rules["source_location_fragment"] == Path(contract["path"]).name + ":207: in refused"
        message = contract["native_exact_message"]
        assert message == "Failed: DID NOT RAISE GroundingContractError"
        exact = (final_frame == contract["path"] + ":207: in refused"
            and bool(lines[index + 1:]) and lines[index + 1].strip() == header
            and xml_failure.text == longrepr and xml_message == message
            and lines[-1] == "E   " + message and rules["class_fragment"] in longrepr)
        return exact, {"last_frame": final_frame, "frozen_raises_contract": contract,
            "XML_text_equals_hook": xml_failure.text == longrepr,
            "XML_exact_native_message": xml_message, "terminal_error_line": lines[-1]}
'''.rstrip()
replace(old_branch, new_branch)
replace('"continuation-v2/completed-execution-independent-peer-linux-01a16039-v2.json"', '"continuation-v3/completed-execution-independent-peer-linux-01a16039-v3.json"')
replace('HERE / "continuation-runtime-v2"', 'HERE / "continuation-runtime-v3"')
replace('"run_causal5_continuation_host_worker_v2.py"', '"run_causal4_continuation_host_worker_v3.py"')
replace('"run_causal5_continuation_inner_worker_v2.py"', '"run_causal4_continuation_inner_worker_v3.py"')
replace('"runtime-continuation-plan-v2.json"', '"runtime-continuation-plan-v3.json"', 2)
replace('"continuation-v2/preparation-packet-v2.json"', '"continuation-v3/preparation-packet-v3.json"', 2)
replace('"continuation-v2/preparation-completed-root-source-harness-review-v2.json"', '"continuation-v3/preparation-completed-root-source-harness-review-v3.json"')
replace('"continuation-v2/source-harness-metadata-independent-peer-linux-01a16039-v1.json"', '"continuation-v3/source-harness-metadata-independent-peer-linux-01a16039-v3.json"')
replace('continuation_packet["evidence_count"] == 40', 'continuation_packet["evidence_count"] == 10')
replace('plan = read(HERE / "runtime-continuation-plan-v3.json")', '''old40_path = HERE / "continuation-v2/evidence-pins-v2.json"
assert sha(old40_path) == "65f69aa03fa8ee476f9f1fb61886fcaf49fb0145c51168fcff7dab6af181e6f4"
old40 = read(old40_path)
assert len(old40) == 40
for relative, pin in old40.items():
    assert sha(contained(HERE, relative)) == pin["sha256"]
plan = read(HERE / "runtime-continuation-plan-v3.json")''')
replace('["BC02", "BC03", "BC04", "BC05", "BC06"]', '["BC03", "BC04", "BC05", "BC06"]')
replace('ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A', 'ROOT_RELEASE_B8_FINITE_CAUSAL4_CONTINUATION_AMD_A')
replace('assert 0 < len(terminal_rows) <= 5', 'assert 0 < len(terminal_rows) <= 4')
replace('source30_and_selected_five_before_after_exact', 'source30_and_selected_four_before_after_exact')
replace('ALL_FIVE_CONTINUATION_CASES_CLASSIFIED_NO_BC01_OR_BASELINE_RERUN', 'ALL_FOUR_CONTINUATION_CASES_CLASSIFIED_NO_BC01_BC02_OR_BASELINE_RERUN')
replace('assert len(rows) == 5 and all', 'assert len(rows) == 4 and all')
replace('STOPPED_NOT_ALL_FIVE_CONTINUATION_CASES_CLASSIFIED', 'STOPPED_NOT_ALL_FOUR_CONTINUATION_CASES_CLASSIFIED')
replace('assert terminal["BC01_or_baseline_rerun"] is False',
        'assert terminal["BC01_or_baseline_rerun"] is False\nassert terminal["prior_BC02_original_credited_kills"] == 0\nassert terminal["prior_BC02_classification_unchanged_no_transfer"] is True\nassert terminal["BC02_or_baseline_rerun"] is False')
replace('COMPLETED_INDEPENDENT_FINITE_CAUSAL5_CONTINUATION_EXECUTION_ARTIFACT_REVIEW', 'COMPLETED_INDEPENDENT_FINITE_CAUSAL4_CONTINUATION_EXECUTION_ARTIFACT_REVIEW')
replace('"continuation40_raw_evidence_exact": True, "prior_BC01_official_credit_zero_no_transfer": True,',
        '"continuation10_and_previous40_raw_evidence_exact": True, "prior_BC01_BC02_official_credit_zero_no_transfer": True,')
replace('all_selected_five_mutants_reconstructed_one_AST_edit_inverse_and_other29_exact', 'all_selected_four_mutants_reconstructed_one_AST_edit_inverse_and_other29_exact')
replace('selected5 and genuine roundtrip2 actualPASS reused', 'selected4 and genuine roundtrip2 actualPASS reused')

ast.parse(source)
out = F / "audit_causal4_continuation_completed_independent_linux_01a16039_v3.py"
assert not out.exists()
out.write_text(source, encoding="utf-8", newline="\n")
prepared = {
    "status": "PREPARED_TERMINAL_ONLY_AUDITOR_NOT_EXECUTED_CURRENT_RUNTIME_NOT_READ",
    "basis_auditor_sha256": sha(old), "auditor_path": out.name, "auditor_sha256": sha(out),
    "selected": ["BC03", "BC04", "BC05", "BC06"],
    "host_sha256": "15e742852a21399c4a8978900a97c945bc67bfe93149786027c6cdb047df546e",
    "root_announced_release_sha256": "9ebdf47ce28b8bdde850677146269039799e1bcec7b34f2a193307caa3ac7977",
    "root_announced_guard_sha256": "7b06ad74879b0be7337a08574b71530489adc91079a4e0247efb0fd583589f1d",
    "actual_guard_new_runtime_release_or_running_epoch_read": False,
    "product_import_collection_test_container_git_sync_or_auditor_execution": 0,
    "classifier": "Independent source AST/hash/import/native With207 validation and exact final frame/header/XML/native message/Eline for04/05; strict frozen Assert03/06 retained.",
    "official_BC01_BC02_credit": [0, 0], "old_baseline_rerun_or_credit_transfer": False,
    "future_cli": "python -I " + str(out) + " --root-announced-terminal --epoch <root-announced absolute path> --announced-terminal-sha256 <root SHA> --announced-host-sha256 15e742852a21399c4a8978900a97c945bc67bfe93149786027c6cdb047df546e",
    "edits": edits, "helper_sha256": sha(Path(__file__)),
}
metadata = V / "completed-execution-auditor-prepared-independent-linux-01a16039-v3.json"
assert not metadata.exists()
metadata.write_text(json.dumps(prepared, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"auditor_sha256": sha(out), "preparation_sha256": sha(metadata), "auditor_executions": 0}))
