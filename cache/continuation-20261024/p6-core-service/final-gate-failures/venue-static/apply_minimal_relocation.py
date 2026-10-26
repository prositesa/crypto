from pathlib import Path
import ast
import hashlib
import json
import subprocess

work = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p6-core-service")
archive = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P6-L8-BOOTSTRAP-COPY-REPAIRED-SOURCE")
cache = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p6-core-service/final-gate-failures/venue-static")
cache.mkdir(parents=True, exist_ok=True)
relative = "tests/architecture/test_venue_static.py"
source = work / relative
before = source.read_bytes()
archived = (archive / "source" / relative).read_bytes()
assert before == archived
head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, check=True, text=True).stdout.strip()
assert head == "4069c84308ec3688462f52e9abdcf81959ea022d"
before_path = cache / "before" / "test_venue_static.py"
before_path.parent.mkdir(exist_ok=True)
assert not before_path.exists()
before_path.write_bytes(before)
changes = {
    "src/trader/sys/marketcheck/facts.py": "src/trader/admin/ctl/marketcheck/facts.py",
    "src/trader/sys/marketcheck/checks_listing.py": "src/trader/admin/ctl/marketcheck/checks_listing.py",
}
assert before.count(next(iter(changes)).encode()) == 1
assert before.count("src/trader/sys/marketcheck/checks_listing.py".encode()) == 2
after = before
for old, new in changes.items():
    assert new.encode() not in before
    after = after.replace(old.encode(), new.encode())
inverse = after
for old, new in changes.items():
    inverse = inverse.replace(new.encode(), old.encode())
assert inverse == before
before_tree = ast.parse(before)
after_tree = ast.parse(after)
class InversePaths(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            for old, new in changes.items():
                if node.value == new:
                    return ast.copy_location(ast.Constant(old), node)
        return node
normalized = InversePaths().visit(ast.parse(after))
assert ast.dump(before_tree, include_attributes=False) == ast.dump(normalized, include_attributes=False)
before_asserts = [ast.dump(node, include_attributes=False) for node in ast.walk(before_tree) if isinstance(node, ast.Assert)]
after_asserts = [ast.dump(node, include_attributes=False) for node in ast.walk(after_tree) if isinstance(node, ast.Assert)]
assert len(before_asserts) == len(after_asserts)
assert sum(a != b for a, b in zip(before_asserts, after_asserts, strict=True)) == 1
scanner_names = {"_branch_nodes", "_branches", "_guards", "_guarded", "scan_branches", "_scoped_nodes", "enum_names"}
scanner_before = {node.name: ast.dump(node, include_attributes=False) for node in before_tree.body if isinstance(node, ast.FunctionDef) and node.name in scanner_names}
scanner_after = {node.name: ast.dump(node, include_attributes=False) for node in after_tree.body if isinstance(node, ast.FunctionDef) and node.name in scanner_names}
assert scanner_before == scanner_after
registry = next(node for node in after_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "GUARDED_BRANCHES")
assert isinstance(registry.value, ast.Call) and isinstance(registry.value.args[0], ast.Set)
assert len(registry.value.args[0].elts) == 16
source.write_bytes(after)
frozen_path = cache / "frozen" / "test_venue_static.py"
frozen_path.parent.mkdir(exist_ok=True)
frozen_path.write_bytes(after)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def dump(name, value):
    (cache / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
logs = archive / "source" / ".cache" / "linux-gate" / "P6-CORE-PUBLIC-SERVICE-FINAL" / "run-0001"
summary = json.loads((logs / "summary.json").read_bytes())
assert summary["verdict"] == "RED"
assert summary["counts"] == {"pytest-A": {"failed": 6, "passed": 37408}, "pytest-B": {"failed": 6, "passed": 37408}}
log_pins = {}
for name in ("summary.json", "failures.json", "observed-results.json", "pytest-A.log", "pytest-B.log", "tools.log"):
    log_pins[name] = sha((logs / name).read_bytes())
for leg in ("A", "B"):
    data = (logs / ("pytest-" + leg + ".log")).read_bytes()
    found = data.index(b"test_every_binary_branch_over_the_segments_is_listed_and_guarded")
    start = data.rfind(b"\n", 0, found) + 1
    next_test = data.index(b"test_the_type_table_names_exactly_the_registered_keys", found)
    end = data.rfind(b"\n", 0, next_test) + 1
    (cache / ("original-venue-static-trace-" + leg + ".log")).write_bytes(data[start:end])
failures = json.loads((logs / "failures.json").read_bytes())
selected = [item for item in failures["failures"] if item["id"].startswith("tests/architecture/test_venue_static.py::")]
assert len(selected) == 4
dump("original-failure-records.json", {"gate_label": failures["label"], "run": failures["run"], "records": selected})
manifest = json.loads((archive / "manifest.json").read_bytes())
archive_source_pins = {}
for name in (relative, "tests/architecture/rules/sources.py", "src/trader/admin/ctl/marketcheck/facts.py", "src/trader/admin/ctl/marketcheck/checks_listing.py", "src/trader/sys/marketcheck/facts.py", "src/trader/sys/marketcheck/checks_listing.py"):
    actual = sha((archive / "source" / name).read_bytes())
    assert actual == manifest["files"][name]
    archive_source_pins[name] = actual
proof = {
    "format": 1, "claim_head": head, "failed_source_head": manifest["head"],
    "path": relative, "before_sha256": sha(before), "after_sha256": sha(after),
    "before_matches_failed_gate_source": True, "changed_literal_occurrences": 3,
    "mapping": changes, "inverse_bytes_identical": True,
    "full_ast_identical_after_inverse_path_literals": True,
    "assertion_count_before": len(before_asserts), "assertion_count_after": len(after_asserts),
    "assertions_with_only_relocated_expected_path_literal": 1,
    "all_assertion_predicates_and_other_literals_preserved": True,
    "all_scanner_function_asts_unchanged": True,
    "guarded_registry_rows": 16,
    "source_order_and_line_count_preserved": len(before.splitlines()) == len(after.splitlines()),
    "production_edits": 0, "pytest_native_runs": 0,
}
dump("inverse-proof.json", proof)
report = {
    "format": 1, "status": "DIAGNOSED_AND_MINIMAL_OWN1_REPAIR_STAGED_FOR_ROOT",
    "failed_gate": {"source": manifest["head"], "archive": str(archive), "run": str(logs), "verdict": "RED", "counts": summary["counts"], "original_log_sha256": log_pins},
    "cause": "Three implementation sites were relocated to trader.admin.ctl.marketcheck, while GUARDED_BRANCHES and its exact expected mirror retained old trader.sys.marketcheck implementation labels. The old files now only re-export the implementation. The guard has not disappeared.",
    "failure_relationship": {
        "first": "VEN-1 reports the three real implementation branches as unlisted.",
        "second": "GUARDED_BRANCHES-seen reports the exact three obsolete compatibility-wrapper labels as absent.",
        "legs": "The same logical failures appear in both original A and B logs.",
    },
    "actual_sites": [
        {"path": "src/trader/admin/ctl/marketcheck/checks_listing.py", "scope": "check_listing_cross", "guard_line": 294, "branch_line": 296, "guard_operand": "venue", "branch_operand": "venue", "member": "ContractVenue.USD_M"},
        {"path": "src/trader/admin/ctl/marketcheck/facts.py", "scope": "MarketFacts.listing_of", "guard_line": 341, "branch_line": 342, "guard_operand": "venue", "branch_operand": "venue", "member": "ContractVenue.USD_M"},
        {"path": "src/trader/admin/ctl/marketcheck/facts.py", "scope": "MarketFacts.book_of", "guard_line": 350, "branch_line": 351, "guard_operand": "venue", "branch_operand": "venue", "member": "ContractVenue.USD_M"},
    ],
    "census_source": {
        "owner": "tests/architecture/test_venue_static.py; multi-venue MV0 VEN-1",
        "registry_lines": [108, 126], "facts_constant_line": 89,
        "source_discovery": "SRC_CODE=python_files(src) at line190; tests/architecture/rules/sources.py python_files recursively finds sorted src/*.py, pruning caches.",
        "branch_discovery": "_branch_nodes lines332-344 and _branches lines347-350 inspect actual module AST with qualified scopes, not compatibility imports.",
        "guard_check": "_guards lines353-362 and _guarded lines365-369 require the same compared operand on an earlier line in the same qualified scope.",
        "registry_predicate": "scan_branches lines519-534 requires the exact (label,scope) row and guard; no scanner or rule changes needed.",
        "assertions": "test every_binary line1053 and every_listed line1342; cardinality16 retained at1086/1244/1343; exact expected row mirror check at1238 relocated.",
        "not_a_generated_file": True,
    },
    "minimal_repair": {"owned_paths": [relative], "changed_lines": [89, 120, 1238], "literal_relocations": changes, "site_count_remains": 16, "all_predicates_guards_values_and_order_preserved": True},
    "archive_source_pins": archive_source_pins,
    "verification": "Read-only saved logs and static AST/byte proof only; no pytest/native/scanner execution. ROOT must run the exact failed/affected source-bound checks, then required gate. Whole RED remains RED until those required gates pass.",
    "other_gate_failures": "Four remaining failures per leg (two config type-table failures and their two nested scaffold relays) are outside this OWN1 and remain ROOT/phase8 work.",
}
dump("diagnosis.json", report)
print(json.dumps({"path": relative, "before_sha256": sha(before), "after_sha256": sha(after), "assertions": len(before_asserts), "sites": 16, "inverse_proof_sha256": sha((cache / "inverse-proof.json").read_bytes()), "diagnosis_sha256": sha((cache / "diagnosis.json").read_bytes())}, indent=2))
