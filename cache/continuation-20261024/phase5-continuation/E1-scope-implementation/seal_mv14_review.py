"""Independent stdlib-only source delta evidence; never imports project/tests."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
CACHE = ROOT / ".cache/continuation-20261024/phase5-continuation"
OUT = CACHE / "E1-scope-implementation"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree(data: bytes) -> ast.Module:
    return ast.parse(data.decode("utf-8"))


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def top(module: ast.Module) -> dict[str, ast.AST]:
    result = {}
    for node in module.body:
        name = getattr(node, "name", None)
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
        if name is not None:
            result[name] = node
    return result


def write(path: Path, value: dict) -> str:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return sha(path.read_bytes())


current = {p: (WT / p).read_bytes() for p in (
    "tests/architecture/rules/scope.py", "tests/architecture/test_tripwires.py",
    "src/trader_domain/venue_ports.py",
)}
before_scope = (OUT / "scope.py.before").read_bytes()
before_trip = (OUT / "test_tripwires.py.before").read_bytes()
scope_old, scope_new = top(tree(before_scope)), top(tree(current["tests/architecture/rules/scope.py"]))
trip_old, trip_new = top(tree(before_trip)), top(tree(current["tests/architecture/test_tripwires.py"]))
scope_changed = [n for n in scope_old if dump(scope_old[n]) != dump(scope_new[n])]
trip_changed = [n for n in trip_old if n in trip_new and dump(trip_old[n]) != dump(trip_new[n])]
trip_removed = sorted(set(trip_old) - set(trip_new))
trip_added = sorted(set(trip_new) - set(trip_old))
read_test = "test_nothing_that_trades_is_granted"
read_prefix_equal = [dump(n) for n in trip_old[read_test].body[1:4]] == [dump(n) for n in trip_new[read_test].body[1:4]]
protected_names = [
    "test_phase_5_cannot_inherit_a_restricted_grant_by_copying_its_fields",
    "test_step_1b_scope_law_holds_in_src",
    "test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach",
]
protected_equal = {n: dump(trip_old[n]) == dump(trip_new[n]) for n in protected_names}
scope_protected = [
    "PHASE_2_GRANTS", "PHASE_3_GRANTS", "PHASE_4_GRANTS", "Grant",
    "apply_grants", "unused_grants", "new_restricted_grants", "_name_findings",
    "PHASE_5_PACKAGES", "RESTRICTED_GRANT_RULES",
]
scope_protected_equal = {n: dump(scope_old[n]) == dump(scope_new[n]) for n in scope_protected}

scope_review = {
    "status": "SOURCE_DELTA_REVIEW_CLOSED_NATIVE_NOT_RUN",
    "reviewer": "/root/mv14c_review",
    "findings": [],
    "inputs": {"current": {p: sha(data) for p, data in current.items()},
               "scope_before": sha(before_scope), "tripwires_before": sha(before_trip)},
    "scope_named_AST_changed": scope_changed,
    "tripwires_named_AST_changed": trip_changed,
    "tripwires_named_AST_removed_or_renamed": trip_removed,
    "tripwires_named_AST_added_or_renamed": trip_added,
    "protected_scope_AST_equal": scope_protected_equal,
    "protected_tripwire_AST_equal": protected_equal,
    "Phase2_READ_allowed_assignment_granted_assignment_and_assert_AST_equal": read_prefix_equal,
    "reviewed_semantics": [
        "Exactly five full-path SCOPE-TRADE defines grants; no call/import/network/signing/credential/write runtime grants.",
        "Independent exact five literal restricted pins, identity-based comparison, existing stale/path/owner/reason checks retained.",
        "Actual VenueWrites equals a literal class AST after dropping only its class docstring. This fixes sole Protocol base, no decorators/keywords, exact scope property and seven async signatures/body Ellipsis.",
        "Every seven method name has exactly one full-module definition, and its node is a direct member. A duplicate concrete function cannot hide behind the line-agnostic grant.",
        "Canonical type imports checked for exact owner/unaliased/top-level/absolute binding; wildcard and declaration imports, Name Store/Del rebindings and duplicate named declarations refused.",
        "Five negative source fixtures split at the actual VenueWrites declaration, so concrete/token-order/algo changes affect the intended write class; duplicate/rebinding appended to that module. Each requires a structural AssertionError rather than relying on import/compile failure.",
        "Raw scanner remains responsible for any distinct calls/imports/other-file finding; no generic Protocol exemption was introduced.",
    ],
    "review_scope": "Current two-file source delta and direct frozen venue_ports consumer only; no arbitrary Python execution solver claim.",
    "actions": {"source_edits": 0, "project_or_test_imports": 0, "tests": 0, "native": 0, "Git": 0},
    "acceptance": "Conditional source eligibility only. ROOT owns official affected native checks and E1 gate; no new runtime credit.",
}
scope_pin = write(OUT / "mv14-source-review.json", scope_review)

F = CACHE / "E1-ports-proposal/final"
V = CACHE / "E1-ports-proposal/final-v2"
freeze = json.loads((V / "source-ready.json").read_text(encoding="utf-8"))
copy_files = tuple(freeze["owned_pins"])
copy_current = {p: (WT / p).read_bytes() for p in copy_files}
matches = {p: sha(data) == freeze["owned_pins"][p]["sha256"] for p, data in copy_current.items()}
old_model = (F / "source/src/trader_domain/venue_models.py").read_bytes()
old_test = (F / "source/tests/unit/execution/test_venue_models.py").read_bytes()
new_model = copy_current["src/trader_domain/venue_models.py"]
new_test = copy_current["tests/unit/execution/test_venue_models.py"]
old_m, new_m = top(tree(old_model)), top(tree(new_model))
old_t, new_t = top(tree(old_test)), top(tree(new_test))
copy_delta = {
    "production_named_AST_changed": [n for n in old_m if dump(old_m[n]) != dump(new_m[n])],
    "test_named_AST_changed": [n for n in old_t if dump(old_t[n]) != dump(new_t[n])],
    "all_assertion_ASTs_equal": [dump(n) for n in ast.walk(tree(old_test)) if isinstance(n, ast.Assert)] == [dump(n) for n in ast.walk(tree(new_test)) if isinstance(n, ast.Assert)],
    "ports_byte_exact": sha(copy_current["src/trader_domain/venue_ports.py"]) == "7827b846ace4ea76a24eed94916495de7143af90ccddc28e9ee1819caa1e8e30",
    "port_tests_byte_exact": sha(copy_current["tests/unit/execution/test_venue_ports.py"]) == "2a8725d41d5835b34561e3eea3d2ed561107b731ea3a253dfd024a5760be1384",
}
copy_review = {
    "status": "TINY_COPY_DELTA_SOURCE_REVIEW_CLOSED_FIRST_NATIVE132_PENDING",
    "reviewer": "/root/mv14c_review", "findings": [],
    "original_review": {"path": str(F / "mv14-source-review.json"), "sha256": sha((F / "mv14-source-review.json").read_bytes()), "unchanged_API_review_reused": True},
    "v2_freeze": {"path": str(V / "source-ready.json"), "sha256": sha((V / "source-ready.json").read_bytes())},
    "patch": {"path": str(V / "copy-boundary.patch"), "sha256": sha((V / "copy-boundary.patch").read_bytes())},
    "current_pins": {p: sha(data) for p, data in copy_current.items()},
    "current_matches_frozen": matches,
    "independent_stdlib_AST_comparison": copy_delta,
    "reviewed_semantics": [
        "Copy a mapping of raw declared fields, not serialized dataclass InstrumentKey mappings, into the same type(value).model_validate(strict=True). No coercion, bypass or strict-mode reduction.",
        "Existing _Record revalidate_instances=always plus inherited _detach_key and optional key validators revalidate/copy key and VenueScope; existing VenueConfig bracket/trading-status validators detach nested mutable read facts.",
        "One quantity-negative input construction uses raw typed fields so the original executed_quantity>quantity assertion reaches the intended validation boundary. All assertion ASTs and all other production/test named ASTs remain unchanged.",
        "The unchanged BracketTable-specific copy path is unaffected by this InstrumentKey correction and remains subject to its existing independent tests.",
    ],
    "actions": {"source_edits": 0, "project_or_pydantic_imports": 0, "tests": 0, "native": 0, "Git": 0},
    "acceptance": "Source delta eligibility only, not native132 or formal E1 acceptance. Original freeze/review and source concern are retained unchanged.",
}
copy_pin = write(V / "mv14-source-review.json", copy_review)
print(json.dumps({"scope_review": str(OUT / "mv14-source-review.json"), "scope_sha256": scope_pin, "copy_review": str(V / "mv14-source-review.json"), "copy_sha256": copy_pin, "scope_protected_all_equal": all(scope_protected_equal.values()), "tripwire_protected_all_equal": all(protected_equal.values()), "copy_current_all_frozen": all(matches.values()), "copy_delta": copy_delta}))
