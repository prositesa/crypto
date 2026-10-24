"""Cache-only source proposal: stdlib reads/AST, no project imports or checks."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
OUT = ROOT / ".cache/continuation-20261024/phase5-continuation/E1-scope-proposal"
PATH = "src/trader_domain/venue_ports.py"
TARGETS = ("tests/architecture/rules/scope.py", "tests/architecture/test_tripwires.py", PATH)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


sources = {name: (WT / name).read_bytes() for name in TARGETS}
trees = {name: ast.parse(data.decode("utf-8")) for name, data in sources.items()}
names = ("amend_order", "cancel_order", "set_leverage", "set_margin_type", "submit_order")
methods = {
    "submit_order": ("OrderRequest", "VenueOrder"),
    "submit_algo": ("AlgoRequest", "VenueAlgo"),
    "cancel_order": ("CancelRequest", "VenueOrder"),
    "cancel_algo": ("CancelRequest", "VenueAlgo"),
    "amend_order": ("AmendRequest", "VenueOrder"),
    "set_leverage": ("SettingRequest", "VenueConfig"),
    "set_margin_type": ("SettingRequest", "VenueConfig"),
}
grants = [
    {
        "path": PATH,
        "rule": "SCOPE-TRADE",
        "detail": f"defines {name}",
        "document": "ARCHITECTURE AR-P-05; C-19; P5 E1 (PLAN 1041-1062); AMEND5",
        "reason": (
            "E1 pure VenueWrites Protocol declaration only; exact seven token-first "
            "signatures and ellipsis-only bodies are guarded; no runtime call or implementation"
        ),
    }
    for name in names
]
pins = [[g["path"], g["rule"], g["detail"]] for g in grants]
facts = {
    "ports_class": [
        {"name": n.name, "line": n.lineno, "bases": [ast.unparse(b) for b in n.bases]}
        for n in trees[PATH].body
        if isinstance(n, ast.ClassDef) and n.name == "VenueWrites"
    ],
    "granted_definition_sites": {
        name: [
            {"line": n.lineno, "kind": type(n).__name__}
            for n in ast.walk(trees[PATH])
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.name == name
        ]
        for name in names
    },
    "methods": [
        {"name": n.name, "line": n.lineno, "signature": ast.unparse(n.args),
         "returns": ast.unparse(n.returns) if n.returns else None,
         "body": [ast.dump(b, include_attributes=False) for b in n.body]}
        for c in trees[PATH].body
        if isinstance(c, ast.ClassDef) and c.name == "VenueWrites"
        for n in c.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ],
}
protected = {
    "tests/architecture/rules/scope.py": [
        "PHASE_2_GRANTS", "PHASE_3_GRANTS", "PHASE_4_GRANTS", "RESTRICTED_GRANT_RULES",
        "Grant", "apply_grants", "unused_grants", "new_restricted_grants", "_name_findings",
    ],
    "tests/architecture/test_tripwires.py": [
        "test_phase_5_cannot_inherit_a_restricted_grant_by_copying_its_fields",
        "test_step_1b_scope_law_holds_in_src",
        "test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach",
    ],
}
protected_pins = {}
for path, wanted in protected.items():
    for node in trees[path].body:
        node_name = getattr(node, "name", None)
        if isinstance(node, ast.Assign):
            node_name = node.targets[0].id if isinstance(node.targets[0], ast.Name) else None
        elif isinstance(node, ast.AnnAssign):
            node_name = node.target.id if isinstance(node.target, ast.Name) else None
        if node_name in wanted:
            protected_pins[f"{path}::{node_name}"] = sha(ast.dump(node, include_attributes=False).encode())

proposal = {
    "schema": "e1-protocol-scope-metadata-proposal-v1",
    "status": "READ_ONLY_SOURCE_PROPOSAL_NOT_IMPLEMENTED_NOT_TESTED",
    "source_worktree": str(WT),
    "source_pins": {name: sha(data) for name, data in sources.items()},
    "exact_five_grants": grants,
    "exact_sorted_restricted_pin": pins,
    "why_five_not_seven": "Raw trade-name scanner currently flags only these five definitions. submit_algo and cancel_algo receive no invented grant, but the structural guard covers all seven.",
    "existing_metadata_assertions_to_change_only": [
        {"name": "PHASE_5_GRANTS", "change": "Append exactly these five Grant objects; package set stays exact."},
        {"name": "PINNED_PHASE_5_RESTRICTED", "change": "Exact literal sorted five triples above, independent of production grant iteration."},
        {"name": "test_nothing_that_trades_is_granted", "change": "Retain old Phase2 READ literals/assertion exactly. Replace only empty Phase5 set with exact five full path/detail pairs; clarify declarations-only wording."},
        {"name": "test_phase_5_opens_exactly_its_named_homes_without_a_grant", "change": "Retain eight package/disjoint/home assertions. Replace obsolete PHASE_5_GRANTS==() with exact five identity-restricted triples and rule-only assertion. Clarify E0 historical/no runtime capability wording."},
        {"name": "test_phase_5_grants_are_pinned_by_identity_and_name_their_owner", "change": "Retain identity-based added check, literal-pin equality, all owner/path/reason checks and later-home check; update only literal empty pin to exact five."},
    ],
    "new_guard": {
        "proposed_test_name": "test_e1_write_name_grants_cover_only_exact_abstract_token_first_ports",
        "input": "Read the actual src/trader_domain/venue_ports.py as AST; do not import the producer.",
        "class": "Exactly one top-level VenueWrites class, sole literal Protocol base, no decorators/type parameters/keywords. Exactly docstring + abstract scope property + seven direct async methods; no class-level executable statements.",
        "binding": "Require canonical unaliased from typing import Protocol and canonical imports of DispatchToken/request/result types; reject rebinding of those names or VenueWrites in this module.",
        "granted_occurrences": "For each of five granted definition names, require exactly one definition/class occurrence in ast.walk(module) and that same node must be the direct expected VenueWrites method. This prevents one path/detail grant from hiding a second concrete definition elsewhere in the file.",
        "all_seven_method_shapes": {
            name: {
                "kind": "AsyncFunctionDef", "decorators": [], "type_params": [],
                "posonlyargs": [], "args": ["self", "token: DispatchToken", f"request: {req}"],
                "defaults": [], "vararg": None, "kwonlyargs": ["deadline_ns: int"],
                "kw_defaults": [None], "kwarg": None,
                "returns": f"VenueResult[{res}]", "body": "Exactly one Expr(Constant(Ellipsis)); no pass/return/raise/call/await/assignment or hidden nested definitions.",
            }
            for name, (req, res) in methods.items()
        },
        "scope_property": "Exactly @property def scope(self) -> VenueScope: ...; no setter or additional decorators/body.",
        "implementation_choice": "A small AST helper with named structural diagnostics is sufficient. A literal expected AST declaration skeleton (strip only class docstring) is also precise. Neither requires changing the generic raw scanner.",
    },
    "seeded_controls_proposed_not_executed": [
        "Positive: actual current seven-port declaration passes the structural helper.",
        "Positive: formatting/comments only do not alter its AST.",
        "Negative: replace any granted method ellipsis with pass, return, a local call, or assignment; all must fail independently of trade-name scanning.",
        "Negative: append a second same-name definition outside VenueWrites; grant still matches its raw name but the AST helper must reject the duplicate.",
        "Negative: remove/replace Protocol base or shadow Protocol; fail the declaration provenance check.",
        "Negative: reorder request before token, change token annotation/default, or make deadline optional/missing; fail exact signature.",
        "Negative: alter each of submit_algo and cancel_algo bodies to concrete execution; fail despite their names having no current SCOPE-TRADE finding.",
        "Negative: use exact five grants against a calls submit_order finding, a different path or a credential/network finding; nothing is suppressed.",
        "Retain original Phase2 copied-fields identity negative and seeded execution/dispatch.py calls submit_order negative byte/AST exact.",
    ],
    "protected_before_ast_sha256": protected_pins,
    "current_facts_from_stdlib_ast_only": facts,
    "no_changes": ["No source/docs/Git changes", "No project imports/tests/native/scanner execution", "No runtime trading/network/signing/credential grant", "No Phase2 READ row or identity-negative relaxation", "No reopened Phase4 obligation"],
    "findings": [
        {"severity": "PROPOSAL_REQUIREMENT", "detail": "Grant.matches deliberately omits line and suppresses every identical path/rule/detail occurrence. Guard uniqueness over the full module, not just the one class body."}
    ],
    "acceptance": "Source proposal only; ROOT implements/checkpoints and records actual affected checks. No gate or E1 completion credit.",
}
OUT.mkdir(parents=True, exist_ok=True)
target = OUT / "proposal.json"
target.write_text(json.dumps(proposal, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
receipt = {"status": proposal["status"], "proposal": str(target), "proposal_sha256": sha(target.read_bytes()), "source_pins": proposal["source_pins"], "new_executions": 0, "source_edits": 0}
(OUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({**receipt, "receipt_sha256": sha((OUT / "receipt.json").read_bytes())}))
