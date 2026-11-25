"""Static DATA proof of retained known-red inputs and the unchanged official scope rule."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
O = C / ".cache/integration/p6-completion-driver-01a20b61/known-architecture-seven-v2"
HEAD = "17bf27b677050d2cad122af024bd452a0dfe43f0"
OLD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
BASE = "10c663588a10c8424535e22e306e227dd985e49e"


def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git("rev-parse", "HEAD").decode().strip() == HEAD and not git("status", "--porcelain")
O.mkdir(parents=True, exist_ok=False)
archive = C / ".cache/integration/run-logs/P6-DEFAULT-H3-4C23-B-20261124.zip"
archive_sha = "a7d711a687e0c3972baac3bd4501970ad434ef4b0ac96d96a460850546dea8b1"
assert sha(archive.read_bytes()) == archive_sha
subject = "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src"
with zipfile.ZipFile(archive) as zipped:
    summary = json.loads(zipped.read("linux-gate/run-0001/summary.json"))
failure = next(row for row in summary["steps"]["pytest-B"]["report"]["failures"] if row["id"] == subject)
assert "Left contains 7 more items" in "\n".join(failure["lines"])
old_context = C / ".cache/integration/p6-risk-config-cycle-context-01a20b61/tracked-adoption-v1/HYG-UNTOUCHED-SUBJECT-CONTEXT.json"
assert sha(old_context.read_bytes()) == "3a3194a7e4c888801101796305723758b2bbf78ca613d4220ce08a06a1184fa6"
context = json.loads(old_context.read_bytes())
paths = context["subjects"]
current_pins = {}
trees = {}
for path, row in paths.items():
    raw = git("show", HEAD + ":" + path)
    assert sha(raw) == row["Root_sha256"]
    current_pins[path] = sha(raw)
    trees[path] = (ast.parse(git("show", OLD + ":" + path)), ast.parse(raw))

selectors = [
    ("src/trader/admin/ctl/paper_clock_binding.py", "HYG-3", "global _clock_kind, _clock_values, _clock_reader", "global", {"_clock_kind", "_clock_values", "_clock_reader"}),
    ("src/trader/risk/native_paper.py", "HYG-2", "mutable global _SYSTEM_ACTOR_OPERATIONS", "assignment", "_SYSTEM_ACTOR_OPERATIONS"),
    ("src/trader/risk/native_paper.py", "HYG-1", "Delete at module level", "delete", "_make_system_execution_originals"),
    ("src/trader/risk/paper_protection.py", "HYG-3", "global _ACTOR", "global", {"_ACTOR"}),
    ("src/trader/sys/service/paper_clock.py", "HYG-1", "statement runs at import", "call", "register_native_paper_clock"),
    ("src/trader/sys/service/paper_financial_source.py", "HYG-2", "mutable global _FUNDING", "assignment", "_FUNDING"),
    ("src/trader/sys/service/paper_protection_source.py", "HYG-2", "mutable global _RECEIVER_QUERIES", "assignment", "_RECEIVER_QUERIES"),
]


def cause(tree, kind, name):
    if kind == "global":
        rows = [node for node in ast.walk(tree) if isinstance(node, ast.Global) and set(node.names) == name]
    elif kind == "assignment":
        rows = [node for node in tree.body if isinstance(node, (ast.Assign, ast.AnnAssign))
                and any(isinstance(target, ast.Name) and target.id == name
                        for target in (node.targets if isinstance(node, ast.Assign) else [node.target]))]
    elif kind == "delete":
        rows = [node for node in tree.body if isinstance(node, ast.Delete)
                and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)]
    else:
        rows = [node for node in tree.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name) and node.value.func.id == name]
    assert len(rows) == 1
    return ast.dump(rows[0])


known = []
for path, rule, detail, kind, name in selectors:
    before, after = (cause(tree, kind, name) for tree in trees[path])
    assert before == after
    known.append({"path": path, "rule": rule, "detail": detail, "cause_AST_equal_old_actual_RED": True,
                  "cause_AST_sha256": sha(after.encode())})
rule_path = "tests/architecture/rules/hygiene.py"
rule_raw = git("show", HEAD + ":" + rule_path)
assert rule_raw == git("show", OLD + ":" + rule_path)
test_path, function = subject.split("::")
test_trees = [ast.parse(git("show", revision + ":" + test_path)) for revision in (OLD, HEAD)]
test_nodes = [next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == function) for tree in test_trees]
assert ast.dump(test_nodes[0]) == ast.dump(test_nodes[1])
src_code = [next(node for node in tree.body if isinstance(node, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == "SRC_CODE" for target in node.targets)) for tree in test_trees]
assert ast.dump(src_code[0]) == ast.dump(src_code[1])
tool = C / "_wf/claude-85437152/pregate.py"
tool_raw = tool.read_bytes()
assert sha(tool_raw) == "15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc"
tool_tree = ast.parse(tool_raw)
scope_rules = [node for node in ast.walk(tool_tree) if isinstance(node, ast.If)
               and any(isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
                       and isinstance(child.func.value, ast.Name) and child.func.value.id == "affected"
                       and child.func.attr == "add" and len(child.args) == 1
                       and isinstance(child.args[0], ast.Constant) and child.args[0].value == "tests/architecture"
                       for child in [statement.value for statement in node.body if isinstance(statement, ast.Expr)])]
assert len(scope_rules) == 1
trigger_paths = [path for path in git("diff", "--name-only", BASE, HEAD).decode().splitlines()
                 if path.startswith(("src/", "scripts/", "deploy/")) and path.endswith(".py")]
assert trigger_paths
record = {
    "status": "KNOWN_SEVEN_CAUSES_RETAINED_AND_OFFICIAL_ARCHITECTURE_SCOPE_MANDATORY",
    "head": HEAD, "proposed_bounded_base": BASE, "old_actual_failure_head": OLD,
    "old_actual_archive_sha256": archive_sha, "old_actual_failure": failure,
    "known_seven_names": known, "current_six_subject_pins_equal_existing_Root_context": current_pins,
    "unchanged_hygiene_rule_sha256": sha(rule_raw), "unchanged_test_function_AST_sha256": sha(ast.dump(test_nodes[1]).encode()),
    "unchanged_SRC_CODE_assignment_AST": ast.dump(src_code[1]),
    "official_scope_rule": ast.unparse(scope_rules[0]), "actual_scope_trigger_paths": trigger_paths,
    "tool_sha256": sha(tool_raw), "runtime_or_scanner_or_product_import_executed": False,
    "new_bounded_pregate_or_B_or_native_run": False, "manual_scope_exclusion_or_waiver": False,
    "next": "Actual protected-owner eleven-path adoption/release; then official full affected B/requiredA on actual reviewed source.",
}
raw = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
destination = O / "SOURCE-CONTRACT-PROOF.json"
destination.write_bytes(raw)
print(json.dumps({"path": str(destination), "sha256": sha(raw), "known_causes": len(known), "subjects": len(paths)}))
