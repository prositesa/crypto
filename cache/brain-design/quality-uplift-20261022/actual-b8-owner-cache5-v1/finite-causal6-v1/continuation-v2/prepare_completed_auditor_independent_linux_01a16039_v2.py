"""Build an unexecuted continuation auditor from the immutable original auditor."""
import ast
import hashlib
import json
from pathlib import Path

V = Path(__file__).resolve().parent
F = V.parent
old_path = F / "audit_completed_execution_linux_01a16039_v1.py"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(old_path) == "ca8c10c5ff558ad3161e381c1a8606ce3a510440eea0f008a104156b2983f015"
source = old_path.read_text()
edits = []


def replace(before, after, count=1):
    global source
    assert source.count(before) == count, before
    source = source.replace(before, after)
    edits.append({"before_sha256": hashlib.sha256(before.encode()).hexdigest(),
                  "after_sha256": hashlib.sha256(after.encode()).hexdigest(), "count": count})


replace("finite6 terminal artifact auditor", "finite5 continuation terminal artifact auditor")
replace("independent of r11's finite mutation/harness/execution author", "independent of worker's continuation harness and root's execution")
replace('HOST = "765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088"',
        'HOST = "103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade"')
replace('PLAN = "3aedc01d0bf0f58d2cc1dbad38c04f07aee79c73155579405eebe3c315216351"',
        'PLAN = "1e223d1fd7b2981416873fc98de7a5e3653089297987851aa69cdbd3b62d8125"')
replace('WORKER = "fd367824e18eb72bed433e00be2f65741c2e4d537dca3ef07d72f1f613f400d1"',
        'WORKER = "fd367824e18eb72bed433e00be2f65741c2e4d537dca3ef07d72f1f613f400d1"\n'
        'CONTINUATION = "358cba7551abcee67d9baca8e3508d373b1c82362c1d2b7b47f31027e64073bd"\n'
        'ROOT_REVIEW = "6b3abbe25221c6fb8e8a420794a14863fd2e16d9bbd913f736b4f703934e36aa"\n'
        'PEER = "a216913c1e6c33fd19cf78e63ef52674a326585014329aa5f783866e2d27e512"\n'
        'ANNOUNCED_RELEASE = "b75d51e9f53164a95518a148af6c8ce5f0059e99cd0b3166893b780ebe90d98a"\n'
        'ANNOUNCED_GUARD = "6f8bf5f254010ea0c3840d204ae2a710e6dd23a302e0d2d2407090527a94d47b"')

tree = ast.parse(source)
old_fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "first_oracle")
old_function = ast.get_source_segment(source, old_fn)
new_function = '''def first_oracle(case, longrepr, xml_failure):
    rules = case["first_oracle_rules"]
    lines = longrepr.splitlines()
    frames = [(index, line) for index, line in enumerate(lines)
        if re.match(r"^(?:/tmp/source/)?tests/[^\\r\\n]+\\.py:\\d+:", line)]
    if not frames:
        return False, "No final source frame; zero credit pending manual review"
    index, final_frame = frames[-1]
    tail = "\\n".join(lines[index + 1:])
    xml_message = xml_failure.attrib.get("message", "")
    if rules["class_fragment"] != "AssertionError":
        # Original strict DIDNOTRAISE branch: every old literal check retained.
        exact = (rules["source_location_fragment"] in final_frame
            and rules["statement_fragment"] in tail and rules["class_fragment"] in tail
            and all(fragment in longrepr for fragment in rules.values())
            and "DID NOT RAISE" in xml_message)
        return exact, {"last_frame": final_frame, "expected_exception_type": "Failed",
            "XML_message_prefix": xml_message.splitlines()[0] if xml_message else "",
            "declared_rules": rules}
    assert case["id"] in {"BC03", "BC06"}
    contract = case["assertion_source_contract"]
    assert set(contract) == {"path", "sha256", "line", "assert_AST_sha256", "statement"}
    assert contract["path"] == case["nodeid"].split("::", 1)[0]
    assert type(contract["line"]) is int and contract["line"] > 0
    raw = contained(HERE / case["source_relative"], contract["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
    nodes = [node for node in ast.walk(ast.parse(raw))
        if isinstance(node, ast.Assert) and node.lineno == contract["line"]]
    assert len(nodes) == 1
    assert hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest() == contract["assert_AST_sha256"]
    assert ast.get_source_segment(raw.decode("utf-8"), nodes[0]) == contract["statement"] == rules["statement_fragment"]
    assert rules["source_location_fragment"] == Path(contract["path"]).name + ":" + str(contract["line"]) + ":"
    actual = re.fullmatch(r"([^:\\r\\n]+\\.py):([0-9]+):(?: in [^\\r\\n]+)?", final_frame)
    following = lines[index + 1:]
    exact = (actual is not None and actual.group(1) == contract["path"]
        and int(actual.group(2)) == contract["line"] and bool(following)
        and following[0].strip() == contract["statement"]
        and xml_failure.text == longrepr and type(xml_message) is str
        and xml_message.startswith("assert "))
    return exact, {"last_frame": final_frame, "frozen_assertion_contract": contract,
        "XML_text_equals_hook": xml_failure.text == longrepr,
        "XML_message_prefix": xml_message.splitlines()[0] if xml_message else "",
        "exception_class_inferred_from_pinned_native_Assert_not_serialized": True}'''
replace(old_function, new_function)
replace('default=HERE / "completed-execution-independent-peer-linux-01a16039-v1.json"',
        'default=HERE / "continuation-v2/completed-execution-independent-peer-linux-01a16039-v2.json"')
replace('epoch = contained(HERE / "runtime", args.epoch)',
        'epoch = contained(HERE / "continuation-runtime-v2", args.epoch)')
replace('"run_causal6_host_r11_v1.py") == sha(epoch / "host_runner.py")',
        '"run_causal5_continuation_host_worker_v2.py") == sha(epoch / "host_runner.py")')
replace('"run_causal6_inner_r11_v1.py") == INNER', '"run_causal5_continuation_inner_worker_v2.py") == INNER')
replace('sha(HERE / "runtime-plan-v1.json") == sha(epoch / "runtime-plan.json")',
        'sha(HERE / "runtime-continuation-plan-v2.json") == sha(epoch / "runtime-plan.json")')
replace('plan = read(HERE / "runtime-plan-v1.json")', '''assert sha(HERE / "continuation-v2/preparation-packet-v2.json") == CONTINUATION
assert sha(HERE / "continuation-v2/preparation-completed-root-source-harness-review-v2.json") == ROOT_REVIEW
assert sha(HERE / "continuation-v2/source-harness-metadata-independent-peer-linux-01a16039-v1.json") == PEER
continuation_packet = read(HERE / "continuation-v2/preparation-packet-v2.json")
continuation_evidence_path = HERE / continuation_packet["evidence_manifest"]["path"]
assert sha(continuation_evidence_path) == continuation_packet["evidence_manifest"]["sha256"]
continuation_evidence = read(continuation_evidence_path)
assert len(continuation_evidence) == continuation_packet["evidence_count"] == 40
for relative, pin in continuation_evidence.items():
    path = contained(HERE, relative)
    assert sha(path) == pin["sha256"] and path.stat().st_size == pin["bytes"]
plan = read(HERE / "runtime-continuation-plan-v2.json")''')
replace('["BC01", "BC02", "BC03", "BC04", "BC05", "BC06"]', '["BC02", "BC03", "BC04", "BC05", "BC06"]')
replace('== terminal["root_release_sha256"]', '== terminal["root_release_sha256"] == ANNOUNCED_RELEASE')
replace('ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A', 'ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A')
replace('release["preparation_packet_sha256"] == PREPARATION', 'release["preparation_packet_sha256"] == CONTINUATION')
replace('== terminal["actual_guard_sha256"]', '== terminal["actual_guard_sha256"] == ANNOUNCED_GUARD')
replace('assert 0 < len(terminal_rows) <= 6', 'assert 0 < len(terminal_rows) <= 5')
replace('receipt["source30_and_all_six_before_after_exact"]', 'receipt["source30_and_selected_five_before_after_exact"]')
replace('ALL_SIX_CLASSIFIED_NO_BASELINE_RERUN', 'ALL_FIVE_CONTINUATION_CASES_CLASSIFIED_NO_BC01_OR_BASELINE_RERUN')
replace('assert len(rows) == 6 and all', 'assert len(rows) == 5 and all')
replace('STOPPED_NOT_ALL_SIX_CLASSIFIED', 'STOPPED_NOT_ALL_FIVE_CONTINUATION_CASES_CLASSIFIED')
replace('assert terminal["observed_first_oracle_kills"] == sum(row["kill"] for row in terminal_rows)',
        'assert terminal["observed_first_oracle_kills"] == sum(row["kill"] for row in terminal_rows)\n'
        'assert terminal["prior_BC01_original_credited_kills"] == 0\n'
        'assert terminal["prior_BC01_classification_unchanged_no_transfer"] is True\n'
        'assert terminal["BC01_or_baseline_rerun"] is False')
replace('COMPLETED_INDEPENDENT_FINITE_CAUSAL6_EXECUTION_ARTIFACT_REVIEW', 'COMPLETED_INDEPENDENT_FINITE_CAUSAL5_CONTINUATION_EXECUTION_ARTIFACT_REVIEW')
replace('Original B8 author; independent of r11 finite mutations/harness/execution author.',
        'Original B8 author; independent of worker continuation harness and root execution. Original finite mutations were authored by r11.')
replace('"plan_sha256": PLAN, "preparation_sha256": PREPARATION,',
        '"plan_sha256": PLAN, "preparation_sha256": CONTINUATION,\n'
        '    "continuation_root_review_sha256": ROOT_REVIEW, "continuation_peer_review_sha256": PEER,\n'
        '    "continuation40_raw_evidence_exact": True, "prior_BC01_official_credit_zero_no_transfer": True,')
replace('"all_mutants_reconstructed_one_AST_edit_inverse_and_other29_exact"', '"all_selected_five_mutants_reconstructed_one_AST_edit_inverse_and_other29_exact"')
replace('selected6 and genuine roundtrip2 actualPASS reused', 'selected5 and genuine roundtrip2 actualPASS reused')

out = F / "audit_causal5_continuation_completed_independent_linux_01a16039_v2.py"
assert not out.exists()
ast.parse(source)
out.write_text(source, encoding="utf-8", newline="\n")
tree = ast.parse(source)
imports = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
imports += [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
assert not any(name.startswith(("trader", "pytest", "subprocess", "socket", "requests")) for name in imports)
prepared = {
    "status": "PREPARED_UNEXECUTED_COMPLETED_ARTIFACT_AUDITOR_REQUIRES_ROOT_TERMINAL_ANNOUNCEMENT",
    "auditor_path": out.name, "auditor_sha256": sha(out),
    "basis_original_auditor_sha256": sha(old_path),
    "host_sha256": "103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade",
    "plan_sha256": "1e223d1fd7b2981416873fc98de7a5e3653089297987851aa69cdbd3b62d8125",
    "announced_release_sha256": "b75d51e9f53164a95518a148af6c8ce5f0059e99cd0b3166893b780ebe90d98a",
    "announced_guard_sha256": "6f8bf5f254010ea0c3840d204ae2a710e6dd23a302e0d2d2407090527a94d47b",
    "selected": ["BC02", "BC03", "BC04", "BC05", "BC06"],
    "no_new_epoch_release_or_actualguard_files_read_during_preparation": True,
    "auditor_execution_or_product_import_collection_tests_containers_git_sync": 0,
    "classifier": "BC03/06 frozen native Assert source/line/node hash plus actual last frame/statement and identical XML text/message assert prefix; old strict DIDNOTRAISE branch preserved for02/04/05.",
    "old_BC01_credit": 0, "baseline_rerun_or_old_kill_transfer": False,
    "future_cli": "python -I " + str(out) + " --root-announced-terminal --epoch <root-announced absolute epoch> --announced-terminal-sha256 <root SHA> --announced-host-sha256 103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade",
    "edit_receipts": edits,
    "helper_sha256": sha(Path(__file__)),
}
metadata = V / "completed-execution-auditor-prepared-independent-linux-01a16039-v2.json"
assert not metadata.exists()
metadata.write_text(json.dumps(prepared, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"auditor_sha256": sha(out), "preparation_sha256": sha(metadata), "auditor_executions": 0}))
