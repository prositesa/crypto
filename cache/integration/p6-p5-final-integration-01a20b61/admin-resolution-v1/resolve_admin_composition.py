"""Resolve only the two ordinary merge hunks against actual committed producer contracts."""

import ast
from collections import Counter
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
B = C / ".cache/integration/p6-p5-final-integration-01a20b61/v1"
O = C / ".cache/integration/p6-p5-final-integration-01a20b61/admin-resolution-v1"
PATH = "tests/unit/service/test_admin_composition.py"
ROOT = "dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2"
P5 = "a8363197b0413a85308f29fd3a2d3c550752affa"
ROOT_CASE = "test_schema_metadata_keeps_financial_integrity_at_the_actual_order_read"
OLD_CASE = "test_release_schema_audit_failure_withdraws_the_actual_native_admin_lifetime"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def oid(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def save(name, raw):
    path = O / name
    if path.exists():
        raise RuntimeError("Preserve existing resolution artifact: " + name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def save_json(name, value):
    save(name, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


metadata = json.loads((B / "INITIAL-MERGE.json").read_bytes())
assert metadata["root_head"] == ROOT and metadata["p5_head"] == P5
inputs = {side: (B / side / PATH).read_bytes() for side in ("root", "p5", "stage1", "raw-merge")}
assert inputs["root"] == subprocess.check_output(["git", "-C", str(C), "show", ROOT + ":" + PATH])
assert inputs["p5"] == subprocess.check_output(["git", "-C", str(C), "show", P5 + ":" + PATH])
for side, stage in (("stage1", "1"), ("root", "2"), ("p5", "3")):
    assert oid(inputs[side]) == metadata["conflict_stages"][PATH][stage]["oid"]
assert sha(inputs["root"]) == "b909e2f2aadbbc3726a22118e0fb0a809bf7dcb346ad0e386c21efc874703607"

raw_lines = inputs["raw-merge"].splitlines(keepends=True)
resolved = []
choices = []
index = 0
while index < len(raw_lines):
    if not raw_lines[index].startswith(b"<<<<<<< "):
        resolved.append(raw_lines[index])
        index += 1
        continue
    first = index
    assert raw_lines[index].strip() == b"<<<<<<< " + ROOT.encode()
    ours = []
    index += 1
    while not raw_lines[index].startswith(b"======="):
        ours.append(raw_lines[index])
        index += 1
    theirs = []
    index += 1
    while not raw_lines[index].startswith(b">>>>>>> "):
        theirs.append(raw_lines[index])
        index += 1
    assert raw_lines[index].strip() == b">>>>>>> " + P5.encode()
    index += 1
    resolved.extend(ours)
    choices.append({"raw_first_line": first + 1, "raw_last_line": index,
                    "root": b"".join(ours).decode(), "p5": b"".join(theirs).decode(),
                    "choice": "Current Root metadata/order-read semantics after actual producer contract read",
                    "raw_hunk_sha256": sha(b"".join(raw_lines[first:index]))})
assert len(choices) == 2
candidate = b"".join(resolved)
assert candidate == inputs["root"]
assert not any(line.startswith((b"<<<<<<< ", b"=======", b">>>>>>> ")) for line in candidate.splitlines())
tree = ast.parse(candidate)
root_tree = ast.parse(inputs["root"])
p5_tree = ast.parse(inputs["p5"])
stage_tree = ast.parse(inputs["stage1"])


def top_definitions(module):
    return {node.name: node for node in module.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


root_defs, p5_defs, stage_defs = (top_definitions(module) for module in (root_tree, p5_tree, stage_tree))
assert set(root_defs) - set(p5_defs) == {ROOT_CASE}
assert set(p5_defs) - set(root_defs) == {OLD_CASE}
common = {}
for name in sorted(set(root_defs) & set(p5_defs)):
    root_node, p5_node = root_defs[name], p5_defs[name]
    assert ast.dump(root_node) == ast.dump(p5_node)
    root_text = ast.get_source_segment(inputs["root"].decode(), root_node)
    p5_text = ast.get_source_segment(inputs["p5"].decode(), p5_node)
    assert root_text is not None and root_text == p5_text
    common[name] = {"AST_sha256": sha(ast.dump(root_node).encode()), "source_sha256": sha(root_text.encode())}
old_case = p5_defs[OLD_CASE]
new_case = root_defs[ROOT_CASE]
root_prefix = b"".join(inputs["root"].splitlines(keepends=True)[:new_case.lineno - 1])
p5_prefix = b"".join(inputs["p5"].splitlines(keepends=True)[:old_case.lineno - 1])
assert root_prefix == p5_prefix
root_asserts = Counter(ast.dump(node) for node in ast.walk(root_tree) if isinstance(node, ast.Assert))
p5_asserts = Counter(ast.dump(node) for node in ast.walk(p5_tree) if isinstance(node, ast.Assert))
candidate_asserts = Counter(ast.dump(node) for node in ast.walk(tree) if isinstance(node, ast.Assert))
assert candidate_asserts == root_asserts
assert not p5_asserts - candidate_asserts
old_assignments = [node for node in ast.walk(old_case) if isinstance(node, ast.Assign) and ast.unparse(node) == "reply = await lifetime.handle(0, _release_command())"]
new_assignments = [node for node in ast.walk(new_case) if isinstance(node, ast.Assign) and ast.unparse(node) == "reply = await lifetime.handle(1002, orders())"]
assert len(old_assignments) == len(new_assignments) == 1
assert ast.dump(old_assignments[0]) not in {ast.dump(node) for node in ast.walk(new_case)}
contracts = {}
for path in ("src/trader/sys/service/admin_reads.py", "src/trader/sys/service/admin_composition.py",
             "src/trader/admin/api/api.py", "src/trader_domain/admin_wire.py",
             "src/trader/store/runtime.py", "src/trader/store/repos/admin.py"):
    root_contract = (O / "contracts/root" / path).read_bytes()
    p5_contract = (O / "contracts/p5" / path).read_bytes()
    assert root_contract == p5_contract
    assert root_contract == subprocess.check_output(["git", "-C", str(C), "show", ROOT + ":" + path])
    assert p5_contract == subprocess.check_output(["git", "-C", str(C), "show", P5 + ":" + path])
    contracts[path] = {"Root_and_P5_sha256": sha(root_contract), "byte_equal": True}

save("source/" + PATH, candidate)
save_json("CONFLICT-CHOICES.json", {"ordinary_merge_bases": metadata["merge_bases"],
                                    "virtual_base_not_replaced_by_manual_single_base": True, "hunks": choices})
for label, before in (("ROOT", inputs["root"]), ("P5", inputs["p5"]), ("RAW-MERGE", inputs["raw-merge"]), ("STAGE1", inputs["stage1"])):
    diff = "".join(difflib.unified_diff(before.decode().splitlines(keepends=True), candidate.decode().splitlines(keepends=True),
                                      fromfile=label + "/" + PATH, tofile="resolved/" + PATH))
    save("FROM-" + label + ".diff", diff.encode())
financial = [ast.unparse(node) for node in ast.walk(old_case) if isinstance(node, ast.Assert)]
proof = {
    "status": "CACHE_CONTEXTUAL_TEST_CONFLICT_RESOLVED_ROOT_METADATA_ORDER_CONTRACT",
    "Root_head": ROOT, "P5_head": P5, "candidate_sha256": sha(candidate), "candidate_git_blob": oid(candidate),
    "input_sha256": {name: sha(raw) for name, raw in inputs.items()},
    "construction": "Keep all non-conflict raw ordinary merge bytes; select Root text in exactly two conflict hunks. Not a whole-file old-source copy.",
    "candidate_whole_file_equal_current_Root": True, "current_Root_actual_file_binding": "b909e2f2... at dae78, Git blob804817c51b. Earlier task d721 referred to separate test_admin.py R10 update, not this file.",
    "common_Root_P5_definition_bytes_and_AST_held": common,
    "all_bytes_outside_single_conflicting_final_case_Root_P5_equal": {"bytes": len(root_prefix), "sha256": sha(root_prefix)},
    "new_P5_definitions_relative_virtual_stage1_preserved": sorted((set(p5_defs) - set(stage_defs)) - {OLD_CASE}),
    "root_assertion_AST_count": sum(root_asserts.values()), "p5_assertion_AST_count": sum(p5_asserts.values()),
    "root_assertion_AST_missing": [], "p5_assertion_AST_syntactically_missing": [],
    "assertion_AST_limit": "Syntactic P5 coverage is not preservation of the obsolete metadata-audit behavior: the reply variable now comes from orders.list. Legitimate financial refusal/withdrawal/retirement assertions remain after that actual financial read.",
    "obsolete_P5_subject_AST_not_preserved": ast.dump(old_assignments[0]),
    "current_actual_order_read_AST": ast.dump(new_assignments[0]),
    "obsolete_P5_test_name_replaced_with_current_Root_name": {OLD_CASE: ROOT_CASE},
    "financial_assertions_retained_under_actual_order_read": financial,
    "Root_added_metadata_availability_assertions": [ast.unparse(node) for node in ast.walk(new_case)
                                                    if isinstance(node, ast.Assert) and root_asserts[ast.dump(node)] > p5_asserts[ast.dump(node)]],
    "producer_contracts_both_actual_committed_heads": contracts,
    "contract_reason": ["SchemaReads uses read_core_schema/observe_schema and market metadata; no materialized order audit is added.",
                        "AdminReadRepository.orders verifies AuditLog and calls load_row with default verify_effect=True.",
                        "load_row mismatched effect raises AuditIntegrityError; StoreAdminReads reports integrity_failed and returns None; AdminApi refuses UNAVAILABLE and _AdminLifetime withdraws/halts/retires."],
    "server_required_API": "Current unchanged AdminServerFactory calls CoreServer(hub, health, path=..., socket_gid=..., allowed_uids=..., admin=...). Safety branch may call own_shutdown(close,before=...). Constructor/test DATA shape is retained.",
    "HYG11_keys_projection_proposals": "UNADOPTED/UNTOUCHED", "runtime_Mypy_tests_source0_or_native": False,
    "actual_source_WT_parent_server_v1_docs_or_ownership_writes": False,
}
save_json("SOURCE-GUARD.json", proof)
print(json.dumps({"candidate_sha256": sha(candidate), "source_guard_sha256": sha((O / "SOURCE-GUARD.json").read_bytes()),
                  "conflict_hunks": len(choices), "Root_assertions": sum(root_asserts.values()), "P5_assertions": sum(p5_asserts.values()),
                  "common_defs": len(common), "Root_whole_file_equal": True}))
