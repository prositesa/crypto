"""Exact11 additions; preserve scanner algorithms and legacy20 registry controls."""

import ast
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).parent
LOGICAL = "tests/architecture/test_venue_static.py"
original = (HERE / "original" / LOGICAL).read_text(encoding="utf-8")
cases = json.loads((HERE.parent / "SOURCE_INVENTORY.json").read_text(encoding="utf-8"))["current_case_inventory"]
rows = [(row["path"], row["function"], row["branch_expression"].split(" is ")[0]) for row in cases if row["path"] != "src/trader_domain/recon_model.py"]
assert len(rows) == 11
literal = "\n".join(f"        ({path!r}, {function!r})," for path, function, _ in rows)
registration = '\n# R12: exact native Binance/PAPER owners; every row retains the real early guard.\nNATIVE_PAPER_GUARDED_BRANCHES: Final = frozenset(\n    {\n' + literal + '\n    }\n)\n\n'
tree = ast.parse(original)
node = next(node for node in tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "GUARDED_BRANCHES")
lines = original.splitlines(keepends=True)
statement = "".join(lines[node.lineno - 1:node.end_lineno])
assert statement.rstrip().endswith(")")
changed_statement = statement.rstrip() + " | NATIVE_PAPER_GUARDED_BRANCHES\n"
candidate = original.replace(statement, registration + changed_statement, 1)
assert candidate.count("assert len(GUARDED_BRANCHES) == 20") == 3
candidate = candidate.replace("assert len(GUARDED_BRANCHES) == 20", "assert len(GUARDED_BRANCHES - NATIVE_PAPER_GUARDED_BRANCHES) == 20")
candidate = candidate.replace("    assert GUARDED_BRANCHES - {\n", "    assert (GUARDED_BRANCHES - NATIVE_PAPER_GUARDED_BRANCHES) - {\n", 1)
candidate = candidate.replace("            GUARDED_BRANCHES\n            - {\n", "            GUARDED_BRANCHES\n            - NATIVE_PAPER_GUARDED_BRANCHES\n            - {\n", 1)
operands = "\n".join(f"        ({path!r}, {function!r}): {operand!r}," for path, function, operand in rows)
extra = '''


_NATIVE_PAPER_GUARD_OPERANDS = MappingProxyType(
    {
@@OPERANDS@@
    }
)


def _native_guard_model(site: tuple[str, str], fault: str) -> str:
    """AST MODEL only; this is never a Source, issuance or runtime-positive fixture."""
    _label, scope = site
    parts = scope.split(".")
    name = parts[-1]
    if fault == "copied_function":
        name = "copied_" + name
    operand = _NATIVE_PAPER_GUARD_OPERANDS[site]
    guard = f"require_binance_segment({operand})"
    if fault == "wrong_operand":
        guard = "require_binance_segment(other.segment)"
    body = [] if fault in {"missing", "late"} else [guard]
    body.extend((f"if {operand} is ContractVenue.USD_M:", "    return True"))
    if fault == "late":
        body.append(guard)
    if fault == "second_operand":
        body.extend(("if other.segment is ContractVenue.COIN_M:", "    return True"))
    body.append("return False")
    source = f"def {name}(self, key, k, scope, listing, snapshot, pool, venue, other):\\n"
    source += "".join("    " + line + "\\n" for line in body)
    if len(parts) == 2:
        source = f"class {parts[0]}:\\n" + "".join("    " + line + "\\n" for line in source.splitlines())
    return source


def test_native_paper_guard_rows_are_exact_and_preserve_the_original_twenty() -> None:
    expected = frozenset(
        {
@@ROWS@@
        }
    )
    assert expected == NATIVE_PAPER_GUARDED_BRANCHES
    assert set(_NATIVE_PAPER_GUARD_OPERANDS) == NATIVE_PAPER_GUARDED_BRANCHES
    assert len(GUARDED_BRANCHES - NATIVE_PAPER_GUARDED_BRANCHES) == 20
    assert len(NATIVE_PAPER_GUARDED_BRANCHES) == 11
    assert not any(label.endswith("recon_model.py") for label, _name in NATIVE_PAPER_GUARDED_BRANCHES)


@pytest.mark.parametrize("site", sorted(NATIVE_PAPER_GUARDED_BRANCHES))
def test_native_paper_guard_model_is_clean_only_at_its_actual_site(site: tuple[str, str]) -> None:
    assert scan_branches(ast.parse(_native_guard_model(site, "healthy")), site[0]) == []


@pytest.mark.parametrize("fault", ["missing", "late", "wrong_operand", "copied_function", "foreign_file", "second_operand"])
@pytest.mark.parametrize("site", sorted(NATIVE_PAPER_GUARDED_BRANCHES))
def test_native_paper_guard_model_refuses_missing_foreign_or_non_dominating_calls(site: tuple[str, str], fault: str) -> None:
    source = _native_guard_model(site, fault)
    label = "src/not_the_owner.py" if fault == "foreign_file" else site[0]
    findings = scan_branches(ast.parse(source), label)
    assert len(findings) == 1
    assert findings[0].rule == "VEN-1"
'''
extra = extra.replace("@@OPERANDS@@", operands).replace("@@ROWS@@", literal)
candidate += extra
candidate_tree = ast.parse(candidate)
old_defs = {node.name: ast.dump(node, include_attributes=False) for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_defs = {node.name: ast.dump(node, include_attributes=False) for node in candidate_tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
algorithms = [name for name in old_defs if not name.startswith("test_")]
assert all(old_defs[name] == new_defs[name] for name in algorithms)
changed_tests = [name for name in old_defs if name.startswith("test_") and old_defs[name] != new_defs[name]]
assert set(changed_tests) == {"test_the_typed_margin_model_registry_is_exact_and_has_one_native_branch", "test_e1_write_registration_preserves_all_fifteen_original_guarded_sites", "test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one", "test_e2_query_registration_preserves_all_sixteen_prior_guarded_sites"}
target = HERE / "candidate" / LOGICAL
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(candidate, encoding="utf-8", newline="")
proof = {"status": "WIP_SOURCE_CONTROLS_RUNTIME_UNRUN", "original_sha256": hashlib.sha256(original.encode("utf-8")).hexdigest(), "candidate_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "all_original_scanner_algorithm_ast_exact": True, "legacy20_raw_literal_held": statement.rstrip() in candidate, "new_exact_rows": len(rows), "only_changed_old_tests": changed_tests, "old_assertions_preserved_by_subtracting_new11_only": True, "controls": "11 healthy MODEL +66 targeted hostile MODEL, no Source/native-positive claim"}
(HERE / "ARCHITECTURE_WIP.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof, ensure_ascii=True))
