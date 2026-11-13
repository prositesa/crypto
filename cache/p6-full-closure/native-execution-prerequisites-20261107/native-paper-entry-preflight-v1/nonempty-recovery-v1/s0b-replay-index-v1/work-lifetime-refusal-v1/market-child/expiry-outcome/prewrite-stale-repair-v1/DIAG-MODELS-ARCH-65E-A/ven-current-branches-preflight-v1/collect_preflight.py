"""Bounded original-failure/current-source VEN1 preflight; AST/read only."""

import ast
import hashlib
import json
import re
from pathlib import Path


ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
HERE = Path(__file__).parent
DIAG = HERE.parent
ORIGINAL_WORK = ROOT / ".claude/worktrees/run-primary-models-65e-a"
RULE = "tests/architecture/test_venue_static.py"
SELECTOR = RULE + "::test_every_binary_branch_over_the_segments_is_listed_and_guarded"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {"path": str(path), "sha256": digest(path.read_bytes())}


def dump(value):
    return ast.dump(value, include_attributes=False)


def scoped(tree):
    found = []

    def visit(node, stack):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            stack = [*stack, node.name]
        found.append((".".join(stack), node))
        for child in ast.iter_child_nodes(node):
            visit(child, stack)

    visit(tree, [])
    return found


summary_path = DIAG / "ACTUAL_summary.json"
summary = json.loads(summary_path.read_text(encoding="utf-8"))
report = summary["steps"]["pytest-A"]["report"]
failure = next(row for row in report["failures"] if row["id"] == SELECTOR)
diff = [re.sub(r"^E\s+\+ ?", "", row) for row in failure["lines"] if re.match(r"^E\s+\+", row)]
original_findings = ast.literal_eval("\n".join(diff))
assert len(original_findings) == 13
parsed = []
for finding in original_findings:
    matched = re.fullmatch(r"(src/[^:]+):N \[VEN-1\] unlisted branch in (.+)", finding)
    assert matched
    parsed.append(matched.groups())

before = json.loads((DIAG / "BEFORE.json").read_text(encoding="utf-8"))
assert before["head"] == "65e6ae90a0973699c13dda447693a4ed357a626f"
policy_paths = [".cache/p5-design/PLAN.md", ".cache/mv-design/PLAN.md", ".cache/fv-design/PLAN.md", ".cache/kr-design/PLAN.md"]
policies = {name: pin(ROOT / name) for name in policy_paths}
assert policies[policy_paths[0]]["sha256"] == "d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2"
support = [RULE, "src/trader_domain/venues.py", "src/trader_domain/contract_family.py", "src/trader_domain/funding_history.py", "docs/spec/RULES-PRECEDENCE.md", "docs/spec/readme-answers.md"]
names = sorted({path for path, _ in parsed} | set(support))
originals = {name: (WORK / name).read_bytes() for name in names}
trees = {name: ast.parse(raw.decode("utf-8")) for name, raw in originals.items() if name.endswith(".py")}
rule_tree = trees[RULE]
bindings = {}


def data(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return bindings[node.id]
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        value = [data(item) for item in node.elts]
        return tuple(value) if isinstance(node, ast.Tuple) else set(value) if isinstance(node, ast.Set) else value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "frozenset":
        return frozenset(data(node.args[0]))
    raise ValueError(type(node).__name__)


for statement in rule_tree.body:
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name) and isinstance(statement.value, ast.Constant):
        bindings[statement.targets[0].id] = statement.value.value
    if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
        try:
            bindings[statement.target.id] = data(statement.value)
        except (ValueError, KeyError, TypeError):
            pass
guarded = bindings["GUARDED_BRANCHES"]
assert len(guarded) == 20

inventory = []
for path, name in parsed:
    tree = trees[path]
    nodes = scoped(tree)
    function = next(node for scope, node in nodes if scope == name and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
    comparisons = [node for scope, node in nodes if scope == name and isinstance(node, ast.Compare) and any(isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name) and item.value.id == "ContractVenue" for item in ast.walk(node))]
    assert len(comparisons) == 1, (path, name, len(comparisons))
    branch = comparisons[0]
    guards = [node for scope, node in nodes if scope == name and isinstance(node, ast.Call) and (isinstance(node.func, ast.Name) and node.func.id == "require_binance_segment" or isinstance(node.func, ast.Attribute) and node.func.attr == "require_binance_segment")]
    assert not guards and (path, name) not in guarded
    historical_path = ORIGINAL_WORK / path
    old_raw = historical_path.read_bytes()
    assert digest(old_raw) == before["files"][path]["sha256"]
    old_nodes = scoped(ast.parse(old_raw.decode("utf-8")))
    old_function = next(node for scope, node in old_nodes if scope == name and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
    old_comparisons = [node for scope, node in old_nodes if scope == name and isinstance(node, ast.Compare) and any(isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name) and item.value.id == "ContractVenue" for item in ast.walk(node))]
    assert len(old_comparisons) == 1
    assert dump(branch) == dump(old_comparisons[0])
    inventory.append({
        "path": path,
        "function": name,
        "current_file_sha256": digest(originals[path]),
        "original65e_file_sha256": digest(old_raw),
        "original_snapshot_matches_actual_before_manifest": True,
        "current_function_ast_sha256": digest(dump(function).encode("utf-8")),
        "original65e_function_ast_sha256": digest(dump(old_function).encode("utf-8")),
        "whole_function_ast_unchanged_from_actual65e": dump(function) == dump(old_function),
        "current_branch_line": branch.lineno,
        "original65e_branch_line": old_comparisons[0].lineno,
        "branch_expression": ast.unparse(branch),
        "branch_ast_unchanged_from_actual65e": True,
        "registered_in_current_guarded20": False,
        "same_function_original_guard_call_present": False,
    })

venue_tree = trees["src/trader_domain/venues.py"]
mapping_node = next(node.value.args[0] for node in venue_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "_MARGIN_MODELS")
assert isinstance(mapping_node, ast.Dict)
margin_rows = {key.attr: value.attr for key, value in zip(mapping_node.keys, mapping_node.values, strict=True)}
enum = next(node for node in trees["src/trader_domain/contract_family.py"].body if isinstance(node, ast.ClassDef) and node.name == "ContractVenue")
members = [node.targets[0].id for node in enum.body if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)]
assert set(margin_rows) == set(members) and len(members) == 5
assert [key for key, value in margin_rows.items() if value == "BINANCE_USDM"] == ["USD_M"]

sources = {name: {"current_sha256": digest(raw), "original65e_sha256": before["files"].get(name, {}).get("sha256")} for name, raw in originals.items()}
assert all((WORK / name).read_bytes() == raw for name, raw in originals.items())
assert all(pin(ROOT / name) == value for name, value in policies.items())
result = {
    "status": "READONLY_SOURCE_PREFLIGHT_RUNTIME_UNRUN_NO_CANDIDATE",
    "owner": "RootCodex01a1d35d / recovery_source readonly / win-naji",
    "claim_source": "Root Wc117/mainc040; HANDOFF P5 venue branch confinement row",
    "current_head_root_reported_only_no_git_read": "code095 plus claimc117",
    "actual_original": {"selector": SELECTOR, "summary": pin(summary_path), "raw_pytest": pin(DIAG / "ACTUAL_pytest-A.log"), "before": pin(DIAG / "BEFORE.json"), "receipt": pin(DIAG / "ACTUAL_receipt.json"), "source_head": before["head"], "scope": "DIAGNOSTIC_NOT_QUALIFYING", "outcomes": report["outcomes"], "original13": original_findings},
    "current_case_inventory": inventory,
    "all_original13_branch_ast_still_present_exact": True,
    "current_guards_registry": {"count": len(guarded), "rows": sorted(guarded), "missing_original13_count": 13, "same_scope_guard_missing_count": 13, "no_rule_or_test_execution": True},
    "existing_typed_margin_vocabulary": {"rows": margin_rows, "current_enum_members": members, "total_table": True, "BINANCE_USDM_is_USD_M_only": True, "equivalence_proof": "AST DATA of original total vocabulary only, not caller model input or product execution", "margin_model_of_source_line": 318},
    "source_pins": sources,
    "effective_policy_pins": policies,
    "source_and_policy_before_after_identity": True,
    "limitations": ["This is source inspection, not a replay of the VEN1 architecture test or an authoritative current-pass/fail claim", "Only original13 cases and their exact current source/registry are qualified, not every possible new alias/string branch in the full tree", "No production/test source edits, candidate, imports, runtime, Git, API, role, vault or LIVE changes"],
}
destination = HERE / "SOURCE_INVENTORY.json"
destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": digest(destination.read_bytes()), "actual_cases": len(inventory), "whole_function_ast_unchanged_count": sum(row["whole_function_ast_unchanged_from_actual65e"] for row in inventory), "branch_ast_unchanged_count": len(inventory), "source_identity": True}, ensure_ascii=True))
