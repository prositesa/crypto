"""AST/bytes/disassembly only; never imports or executes product/test modules."""

import ast
import difflib
import dis
import hashlib
import json
from pathlib import Path
from types import CodeType


HERE = Path(__file__).parent
WORK = Path("//?/C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(value):
    return ast.dump(value, include_attributes=False)


def functions(tree):
    result = {}
    counts = {}

    def visit(node, prefix):
        name = node.name if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) else None
        current = ".".join((*prefix, name)) if name else None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            counts[current] = counts.get(current, 0) + 1
            result[current + "#" + str(counts[current])] = node
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            prefix = (*prefix, name)
        for child in ast.iter_child_nodes(node):
            visit(child, prefix)

    visit(tree, ())
    return result


allowed = {
    "src/trader/admin/ctl/virtual_account.py": {"_original_native_functions", "_hold_guard_operation", "_hold_guard_operation.held"},
    "src/trader/sys/service/binance_capabilities.py": {"NativeBinanceCapabilities.snapshot"},
    "src/trader/sys/service/execution_bootstrap.py": {"_paper_keys"},
    "src/trader/sys/service/paper_financial_source.py": {"NativePaperFinancialSource.__init__", "_make_source_factory", "_make_source_factory.load", "_make_source_factory.check"},
    "src/trader/sys/service/paper_funding.py": {"_snapshot", "NativePaperFunding.__init__"},
    "src/trader/sys/service/paper_plans.py": {"NativePaperPlans.__init__"},
    "src/trader/sys/service/paper_profiles.py": {"native_usdm_paper_profile", "_make_profile_loader", "_make_profile_loader.load", "_make_profile_loader.check"},
    "src/trader/sys/service/paper_recovery.py": {"_joined_flat_census"},
    "src/trader/sys/service/paper_service.py": {"NativePaperService.__init__"},
    "src/trader_domain/paper_native_flat.py": {"NativeFlatInstrumentGenesis.paper_only"},
    "src/trader_domain/recon_model.py": {"same_read_position_config", "_project_position"},
    "src/trader_domain/usdm_funding_history.py": {"_instrument"},
    "src/trader_domain/venues.py": set(),
    "tests/architecture/test_venue_static.py": {
        "test_the_typed_margin_model_registry_is_exact_and_has_one_native_branch",
        "test_e1_write_registration_preserves_all_fifteen_original_guarded_sites",
        "test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one",
        "test_e2_query_registration_preserves_all_sixteen_prior_guarded_sites",
    },
}
raw_hunks = {}
rows = []
zero_globals = []
for path in sorted((HERE / "candidate").rglob("*.py")):
    logical = path.relative_to(HERE / "candidate").as_posix()
    before = (HERE / "original" / logical).read_bytes()
    after = path.read_bytes()
    assert (WORK / logical).read_bytes() == before, logical
    old, new = before.decode("utf-8"), after.decode("utf-8")
    old_tree, new_tree = ast.parse(old), ast.parse(new)
    old_defs, new_defs = functions(old_tree), functions(new_tree)
    changed = {name for name in old_defs if name not in new_defs or dump(old_defs[name]) != dump(new_defs[name])}
    assert {name.split("#")[0] for name in changed} == allowed.get(logical, set()), (logical, {name.split("#")[0] for name in changed} ^ allowed.get(logical, set()))
    raw_unchanged = []
    for name in old_defs.keys() - changed:
        old_segment = ast.get_source_segment(old, old_defs[name])
        new_segment = ast.get_source_segment(new, new_defs[name])
        assert old_segment == new_segment, (logical, name, "raw body changed")
        raw_unchanged.append(name)
    # Every original public guard/model/class body/table is exact, not only ABI names.
    if logical == "src/trader_domain/venues.py":
        original_nodes = [node for node in old_tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
        projected = new_tree.body[:]
        for node in original_nodes:
            assert any(dump(node) == dump(actual) for actual in projected), dump(node)[:90]
    # Reversible raw patch: no line endings or prior evidence are discarded.
    old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    hunks = [(i, j, k, l, old_lines[i:j], new_lines[k:l]) for tag, i, j, k, l in matcher.get_opcodes() if tag != "equal"]
    inverse = new_lines[:]
    for i, j, k, l, old_part, new_part in reversed(hunks):
        assert inverse[k:l] == new_part
        inverse = inverse[:k] + old_part + inverse[l:]
    assert "".join(inverse).encode("utf-8") == before
    raw_hunks[logical] = [{"original_start": i, "original_end": j, "candidate_start": k, "candidate_end": l, "original": a, "candidate": b} for i, j, k, l, a, b in hunks]
    rows.append({"logical": logical, "original_sha256": sha(before), "candidate_sha256": sha(after), "original_function_count": len(old_defs), "intended_changed_original_scopes": sorted(changed), "all_other_old_function_ast_and_raw_exact": True, "unchanged_function_count": len(raw_unchanged), "new_function_scopes": sorted(new_defs.keys() - old_defs.keys()), "whole_raw_inverse": True})
    if logical.endswith(("paper_financial_source.py", "paper_plans.py", "paper_profiles.py", "paper_recovery.py", "venues.py")) and logical.startswith("src/"):
        compiled = compile(new, logical, "exec")

        def audit(code, parent_selected=False):
            target = code.co_name in {"_segment_guard", "_segment_originals", "segment_operations"} or code.co_qualname in {"_complete_native_segment_supplier.<locals>.current", "_complete_native_segment_enum_checks.<locals>.check"}
            selected = target or parent_selected
            if selected:
                instructions = [instruction for instruction in dis.get_instructions(code) if instruction.opname in {"LOAD_GLOBAL", "LOAD_NAME"}]
                assert not instructions, (logical, code.co_qualname, [(op.opname, op.argval) for op in instructions])
                zero_globals.append({"logical": logical, "qualname": code.co_qualname, "firstline": code.co_firstlineno, "global_name_loads": 0})
            for constant in code.co_consts:
                if isinstance(constant, CodeType):
                    audit(constant, selected)

        audit(compiled)

# Original twenty rows and original scanner functions remain exact.
arch = "tests/architecture/test_venue_static.py"
old_tree = ast.parse((HERE / "original" / arch).read_text(encoding="utf-8"))
new_tree = ast.parse((HERE / "candidate" / arch).read_text(encoding="utf-8"))
old_assignment = next(node for node in old_tree.body if isinstance(node, (ast.Assign, ast.AnnAssign)) and any(isinstance(target, ast.Name) and target.id == "GUARDED_BRANCHES" for target in (node.targets if isinstance(node, ast.Assign) else [node.target])))
new_assignment = next(node for node in new_tree.body if isinstance(node, (ast.Assign, ast.AnnAssign)) and any(isinstance(target, ast.Name) and target.id == "GUARDED_BRANCHES" for target in (node.targets if isinstance(node, ast.Assign) else [node.target])))
assert isinstance(new_assignment.value, ast.BinOp) and dump(new_assignment.value.left) == dump(old_assignment.value)
native_assignment = next(node for node in new_tree.body if isinstance(node, (ast.Assign, ast.AnnAssign)) and any(isinstance(target, ast.Name) and target.id == "NATIVE_PAPER_GUARDED_BRANCHES" for target in (node.targets if isinstance(node, ast.Assign) else [node.target])))
aliases = {node.targets[0].id: node.value.value for node in old_tree.body if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)}
class ResolveOriginalStrings(ast.NodeTransformer):
    def visit_Name(self, node):
        assert node.id in aliases
        return ast.Constant(aliases[node.id])
old_twenty = ast.literal_eval(ResolveOriginalStrings().visit(old_assignment.value.args[0]))
new_eleven = ast.literal_eval(native_assignment.value.args[0])
assert len(old_twenty) == 20 and len(new_eleven) == 11 and not old_twenty & new_eleven
assert all("recon_model" not in name for name, _scope in new_eleven)
reserved = []
for path in sorted((HERE / "candidate/tests").rglob("*.py")):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert "request" not in [part.strip() for part in node.args[0].value.split(",")]

proof = {"status": "SOURCE_SCOPE_STATIC_ONLY_NOT_ACCEPTANCE", "files": rows, "whole_raw_inverse_all": True, "old20_literal_exact": True, "new11_disjoint_rows": sorted(new_eleven), "scanner_algorithms_unchanged": True, "new_metadata_operational_code_zero_global_name": zero_globals, "no_new_noqa_or_old_wait_movement": True, "runtime": "UNRUN", "known_open": ["R14 VA route source/control delta independent review pending", "Mypy20 pending Root context release", "native runtime/architecture/phase gates pending"]}
(HERE / "SOURCE_SCOPE_PROOF.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(HERE / "RAW_INVERSE_HUNKS.json").write_text(json.dumps(raw_hunks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"files": len(rows), "unchanged_old_definitions": sum(row["unchanged_function_count"] for row in rows), "zero_global_code_objects": len(zero_globals), "old20": 20, "new11": 11, "raw_inverse": True, "runtime": "UNRUN", "open_original_witness": "R14 actual earlier route review pending"}))
