"""Bounded held-catalogue review only. Reads source text; no project imports/tests."""

import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import tomllib

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
HERE = Path(__file__).resolve().parent
PACK = HERE.parent
ARCHIVE = CACHE / "linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"
RELEASE = PACK.parent / "r0-r8-release-review"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, data):
    path = HERE / name
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return sha(path)


CATALOGUE = PACK / "catalogue.json"
MAPPINGS = PACK / "semantic-mappings.proposed.json"
QUEUE = PACK / "review-queue.json"
SEMANTIC = RELEASE / "semantic-exception-policy-note.json"
REVIEW = RELEASE / "independent-review.json"
assert sha(CATALOGUE) == "122289a517b0ecb5415b914f72ae709aeda67e15922ff37c74412959c78c4ace"
assert sha(SEMANTIC) == "091a2397493cfde638d06110f1d6c5b3e7e05f1941d9cdffda226ab9c9f410bc"
manifest = read(ARCHIVE / "manifest.json")
assert sha(ARCHIVE / "manifest.json") == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
input_pins = {str(path): sha(path) for path in (CATALOGUE, MAPPINGS, QUEUE, SEMANTIC, REVIEW)}
catalogue = read(CATALOGUE)
by_id = {row["id"]: row for row in catalogue["mutations"]}
queue = read(QUEUE)
mapping_rows = read(MAPPINGS)["proposals"]
semantic_rows = read(SEMANTIC)["concrete_rows_pending_native_review"]
held = [row for row in catalogue["mutations"] if row["status"] == "BLOCKED"]
sensitive_ids = {row["id"] for row in queue["compile_import_sensitive"]}
assert len(held) == 32 and len(mapping_rows) == 24 and len(sensitive_ids) == 8 and len(semantic_rows) == 5
assert {row["id"] for row in held} == {row["id"] for row in mapping_rows} | sensitive_ids
assert not sensitive_ids & {row["id"] for row in mapping_rows}
assert not {row["id"] for row in held} & {row["id"] for row in semantic_rows}

texts, definitions, source_pins, functions = {}, {}, {}, {}


def source(path):
    if path not in texts:
        source_pins[path] = sha(SOURCE / path)
        assert source_pins[path] == manifest["files"][path], path
        texts[path] = (SOURCE / path).read_text(encoding="utf-8")
        if path.endswith(".py"):
            found = {}

            def walk(node, prefix=""):
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        name = prefix + child.name
                        found[name] = child
                        walk(child, name + ".")

            walk(ast.parse(texts[path]))
            definitions[path] = found
    return texts[path]


def record(path, name):
    text = source(path)
    node = definitions[path][name]
    key = path + "::" + name
    if key not in functions:
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        functions[key] = {
            "path": path,
            "qualified_name": name,
            "file_sha256": source_pins[path],
            "line": node.lineno,
            "end_line": node.end_lineno,
            "ast_sha256": digest(ast.dump(node)),
            "source": "".join(text.splitlines(keepends=True)[first - 1:node.end_lineno]),
            "assertions": [ast.get_source_segment(text, n) for n in ast.walk(node) if isinstance(n, ast.Assert)],
        }
    return functions[key]


DECISIONS = {
    "R0.M2": {
        "status": "BLOCKED",
        "classification": "SEMANTIC_EXCEPTION_REVIEW_AFTER_COMPILE_IMPORT_CONCERN_RESOLVED",
        "target_kind": "metadata",
        "consumer": "tomllib parses the altered pyproject during named test calls; no Python compilation applies to TOML.",
        "cause": "Deleting AR-P-04-RISK leaves syntactically valid TOML. The first test has an actual contract-set assertion; the other retained options test indexes that missing contract and raises KeyError for its AR-P-04-RISK parameter before assertions. Preserve the full original selector union.",
        "expected_exception": {"qualified_class": "builtins.KeyError", "message_exact_static_forecast": "'AR-P-04-RISK'", "primary": "tests/architecture/test_import_contracts.py::test_contract_options_match_the_documented_module_lists[AR-P-04-RISK]", "trace": "_configured_contracts()[spec.contract_id]", "path": "tests/architecture/test_import_contracts.py", "function": "test_contract_options_match_the_documented_module_lists"},
    },
    "R0.M2b": {
        "status": "READY",
        "classification": "ORDINARY_VALID_PYTHON_TABLE_ASSERTION_PROPOSAL",
        "target_kind": "python_module",
        "consumer": "The tests import a valid ContractSpec table with exactly one entry removed; the module still defines every imported symbol. No compile/import bypass needed.",
        "cause": "The documented-set test compares TOML ids with CONTRACTS. The real-tree named test compares import-linter's unchanged configured verdict set with the shortened CONTRACTS. Both are actual call-phase set assertions; removing one tuple item does not remove a module symbol or invalidly construct a ContractSpec.",
    },
    "R0.M3": {
        "status": "READY",
        "classification": "EXPLICIT_SOURCE_TEXT_ARCHITECTURE_GRAPH_ASSERTION_PROPOSAL",
        "target_kind": "source_text",
        "consumer": "The target package source is input to import-linter's graph analysis, not a fabricated imported failing module. run_import_linter returns a LinterRun even when the analyzed contract is BROKEN.",
        "cause": "Appending import trader.config creates the forbidden edge out of trader.risk. The existing native test asserts returncode0 and all contractsKEPT. To qualify, later raw evidence must show the named AR-P-04-RISK contract BROKEN from precisely this edge, rather than a subprocess/import/parser startup error.",
        "required_future_native_evidence": "Same exact baseline and selectors, target syntax valid, import-linter graph analyzed, AR-P-04 risk contract explicitly BROKEN, actual primary call AssertionError, no unrelated import/fixture/setup error, unchanged complete source/private inventory after restoration.",
    },
    "R0.M4": {
        "status": "READY",
        "classification": "EMBEDDED_SOURCE_TEXT_SCANNER_ASSERTION_PROPOSAL",
        "target_kind": "source_text",
        "consumer": "Only the CLEAN_RISK_MODULE string changes. scan_text parses its contents and scan_risk_static reports the deliberate forbidden random import; the outer test module remains valid Python.",
        "cause": "The named test requires exactly no findings for its clean snippet. Adding import random to that snippet is its intentional RSK-1 scanner input and gives an actual findings-vs-empty assertion, not a startup exception.",
    },
    "R0.M4b": {
        "status": "READY",
        "classification": "EXPLICIT_SOURCE_TEXT_SCANNER_ASSERTION_PROPOSAL",
        "target_kind": "source_text",
        "consumer": "risk_files -> scan_files reads target bytes -> parse_source -> scan_risk_static; this oracle consumes source rather than executing the inserted random import.",
        "cause": "The real-tree scanner test requires no rendered findings. A random import in risk/__init__.py must produce RSK-1 at exactly that file and an actual list-vs-empty call assertion. Native parser/import failures do not qualify.",
        "required_future_native_evidence": "Actual RSK-1 forbidden random finding at src/trader/risk/__init__.py in the named AssertionError; valid outer target syntax; zero setup/collection/import errors; baseline/complete restore exact.",
    },
    "R1.R1-M1": {
        "status": "BLOCKED",
        "classification": "SEMANTIC_EXCEPTION_REVIEW_AFTER_COMPILE_IMPORT_CONCERN_RESOLVED",
        "target_kind": "python_module",
        "consumer": "Native tests import and read NAMESPACE_RULES. _RISK_GOVERNOR is actually defined before the table, NamespaceRule is a plain valid dataclass, and the modified constructor remains syntax/binding valid. No source_text bypass is appropriate.",
        "cause": "The namespace rule changes H/NEVER to A/WRITE while concrete risk.limits keys remain H. Its direct document-row test has an actual class assertion, but the other retained session-filter test calls default_registry -> Registry._check_definition, which collects REGISTRY_INVALID classH-vs-A issues and raises ConfigError on valid original registry construction. Preserve that semantic failure union rather than drop a selector.",
        "expected_exception": {"qualified_class": "trader.config.errors.ConfigError", "structured_issues_required": {"kind": "REGISTRY_INVALID", "keys": "risk.limits.* keys only", "detail_exact": "class H differs from the namespace row class A"}, "message_precision": "Full aggregate message not observed; do not invent an exact list/order until native proof. Only this exact namespace contradiction qualifies for future row policy.", "primary": "tests/unit/config/test_documented_names.py::test_the_session_filter_keys_are_class_h_and_never_ai", "trace": "default_registry -> Registry.__init__ -> _adapter_of -> _check_definition -> ConfigError(issues)", "path": "src/trader/config/registry.py", "function": "Registry._check_definition"},
    },
    "R2.R2-M1": {
        "status": "READY",
        "classification": "ORDINARY_VALID_ENUM_VALUE_ASSERTION_PROPOSAL",
        "target_kind": "python_module",
        "consumer": "RiskCode is an ordinary undecorated StrEnum; replacing LIMIT_CVAR's value with existing LIMIT_CORRELATION retains the member name and makes an alias, with no @unique startup guard.",
        "cause": "The named tests literally pin iteration values and catalogue length. The alias removes a distinct enumerated value and fails those real assertions; module-level CODE_KINDS/INDEX constructions iterate actual members and all referenced member names still exist. No compile/import exemption is needed.",
    },
    "R2.R2-M5": {
        "status": "READY",
        "classification": "ORDINARY_VALID_MODEL_FIELD_ASSERTION_PROPOSAL",
        "target_kind": "python_module",
        "consumer": "AiRiskView accepts an additional valid ExactDecimal|None defaultNone field; that annotation is already defined in the same module. The named test iterates actual model.model_fields.",
        "cause": "Adding wallet_balance is valid Pydantic model syntax/schema. The existing AiRiskView case fails is_money_name(name) in the actual assertion, while LimitHeadroom/FeasibilityAnswer remain controls. This is a money-boundary field oracle, not an incidental import failure.",
    },
}
assert set(DECISIONS) == sensitive_ids
sensitive_proposals, sensitive_evidence = [], []
for ident, decision in DECISIONS.items():
    row = copy.deepcopy(by_id[ident])
    text = source(row["path"])
    assert source_pins[row["path"]] == row["base_sha256"]
    assert row["application"]["scope"] is None
    assert text.count(row["application"]["old"]) == 1
    candidate = text.replace(row["application"]["old"], row["application"]["new"], 1)
    syntax = "TOML_VALID" if row["path"].endswith(".toml") else "PYTHON_AST_VALID"
    if syntax == "TOML_VALID":
        tomllib.loads(candidate)
    else:
        ast.parse(candidate)
    references = []
    for selector in row["primary_nodes"]:
        path, name = selector.split("::", 1)
        references.append(record(path, name.split("[", 1)[0]))
    row.update({"status": decision["status"], "target_kind": decision["target_kind"], "candidate_mutant_sha256": digest(candidate), "execution_credit": 0, "disposition": "ROOT_INDEPENDENT_REVIEW_PENDING_METADATA_ONLY. " + decision["cause"], "sensitive_guard_resolution": {**decision, "outer_syntax": syntax, "no_blanket_compile_or_import_error_acceptance": True, "actual_native_execution": False, "original_target_kind": by_id[ident]["target_kind"], "original_selectors_and_exact_payload_preserved": True, "references": references}})
    assert row["application"] == by_id[ident]["application"]
    assert row["tests"] == by_id[ident]["tests"]
    assert row["primary_nodes"] == by_id[ident]["primary_nodes"]
    sensitive_proposals.append(row)
    sensitive_evidence.append({"id": ident, "origin": row["origin"], "status_proposal": decision["status"], **decision, "base_sha256": row["base_sha256"], "candidate_mutant_sha256": row["candidate_mutant_sha256"], "outer_syntax": syntax, "reference_functions": references, "fresh_credit": 0})

# Preserve every unapproved scoped/semantic mapping as its own original obligation.
# This consolidation does not rerun or silently approve the previous24 mapping proposals.
mapping_obligations = []
for proposal in mapping_rows:
    row = by_id[proposal["id"]]
    assert row["status"] == "BLOCKED" and row["application"] == proposal["application"]
    assert manifest["files"][row["path"]] == row["base_sha256"]
    mapping_obligations.append({
        "id": row["id"],
        "origin": row["origin"],
        "path": row["path"],
        "base_sha256": row["base_sha256"],
        "application": row["application"],
        "tests": row["tests"],
        "primary_nodes": row["primary_nodes"],
        "existing_named_assertion_proof": row["test_oracles"],
        "mapping_kind": proposal["mapping_kind"],
        "same_obligation_rationale": proposal["semantic_mapping"],
        "original_mapping_authority": str(MAPPINGS),
        "status": "ROOT_INDEPENDENT_MAPPING_APPROVAL_PENDING_NO_EXECUTION",
        "full_mutant_byte_dedup_requirement": "R2-M4/M4b share one canonical encoder edit with two caller oracles: union their original selectors/primaries and preserve alias attribution; do not credit as two distinct complete target mutations or two new own designs." if row["id"] in {"R2.R2-M4", "R2.R2-M4b"} else "Check full current target edit identity when root composes the next bundle; no new distinct credit from an ID/remap.",
        "no_obsolete_producer_transplant": True,
        "fresh_credit": 0,
    })

# Already-reviewed five valid financial call exceptions are obligations, not new runs.
new5 = []
for signature in semantic_rows:
    assert by_id[signature["id"]]["status"] == "READY"  # prior static label, not execution credit
    new5.append({"id": signature["id"], "origin": by_id[signature["id"]]["origin"], "classification": "SEMANTIC_EXCEPTION_REVIEW", "signature_and_valid_original_contract": signature, "source_of_signature": str(SEMANTIC), "source_of_signature_sha256": sha(SEMANTIC), "current_native_exception_observed_by_this_writer": False, "existing_strict_release_excluded": True, "expected_message_precision": "Source-only forecast; exact runtime-qualified identity/message/parameter must be verified before a narrow per-row registry can qualify any later native failure.", "fresh_credit": 0})

SUPPORT = {
    "tests/architecture/test_import_contracts.py": ["_configuration", "_configured_contracts", "real_tree_run"],
    "tests/architecture/rules/linter.py": ["run_import_linter", "parse_output"],
    "tests/architecture/rules/sources.py": ["scan_files", "scan_text"],
    "tests/architecture/test_risk_static.py": ["scan_risk_static", "risk_files"],
    "src/trader/config/registry.py": ["NamespaceRule", "Registry.__init__", "Registry._check_definition"],
    "src/trader/config/keys.py": ["default_registry"],
    "src/trader/config/errors.py": ["ConfigError", "ConfigIssue"],
    "src/trader_domain/risk_codes.py": ["RiskCode"],
    "src/trader_domain/risk_verdict.py": ["_Answer", "AiRiskView"],
}
for path, names in SUPPORT.items():
    for name in names:
        record(path, name)

mapping_sha = write("mapping24-obligations.json", {"status": "ORIGINAL24_PROPOSALS_PRESERVED_NO_SILENT_PROMOTION", "rows": mapping_obligations, "count": 24, "source_binding_manifest_matches": True})
semantic_sha = write("semantic5-obligations.json", {"status": "EXISTING5_SIGNATURES_REUSED_NO_NATIVE_CREDIT", "rows": new5, "count": 5, "policy_driver_changed": False})
function_sha = write("sensitive-source-and-oracles.json", functions)
sensitive_sha = write("sensitive8-review.json", {"status": "ROW_SPECIFIC6_STRICT_SOURCE_PROPOSALS_AND2_SEMANTIC_HOLDS", "rows": sensitive_evidence, "count": 8, "no_blanket_exclusion_or_compile_bypass": True, "hypothetical_syntax_in_memory_only": True, "new_execution_credit": 0})
catalogue_sha = write("catalogue-sensitive8-proposed.json", {"schema": "h4-pack-v1", "pack_id": "r0-r8-sensitive8-static-proposals", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "status": "ROOT_REVIEW_PENDING_NO_NATIVE_RELEASE", "mutations": sensitive_proposals, "fresh_kill_credit": 0, "phase_acceptance": False})
review = {
    "schema": "r0-r8-bounded-holds-resolution-v1",
    "status": "FROZEN37_HELD_OBLIGATIONS_8_ROW_SPECIFIC_SENSITIVE_PROPOSALS_NO_EXECUTION",
    "source_head": manifest["head"],
    "source_manifest_sha256": sha(ARCHIVE / "manifest.json"),
    "source_archive_sha256": manifest["archive_sha256"],
    "original_inventory": 206,
    "scoped_or_semantic_mapping_holds_preserved": 24,
    "sensitive_original_holds_reviewed": 8,
    "additional_already_reviewed_semantic_financial_call_holds": 5,
    "total_obligations_in_this_receipt": 37,
    "prior169_strict_source_rows_not_reaudited_or_reexecuted": True,
    "sensitive8_proposals": {"strict_assertion_metadata_eligible": [row["id"] for row in sensitive_proposals if row["status"] == "READY"], "semantic_union_review_required": ["R0.M2", "R1.R1-M1"], "proposed_source_text_reclassification_only": ["R0.M3", "R0.M4b"], "source_text_already_correct": ["R0.M4"], "no_import_error_or_syntax_error_can_qualify": True},
    "if_root_accepts6_strict_proposals": {"original_holds32_remaining": 26, "plus_existing_new_semantic5": 31, "strict_source_candidates_added_not_executed": 6, "two_semantic_sensitive_unions_remain_held": True, "actual_h4_credit_added": 0},
    "execution_policy_boundary": "An explicitly reviewed source_text/metadata target is consumed as data by its actual named architecture oracle. Keep its syntactic validity where applicable and require intended scanner/contract output inside a real call AssertionError. Startup/import/setup/collection errors, missing packages, malformed unrelated fixtures, subprocess tool startup failure or arbitrary nonzero exit never qualify. Ordinary executable model/table rows retain Python syntax/import guards. No global.py compile exemption, broad exception waiver, new assertion or selector removal.",
    "new5_exception_contracts": {"R2.R2-M6": "IntentSchemaError: public parse_intent_json valid recorded-only numeric JSON loses Decimal parsing and rejects recorded floats", "R4.R4-M18": "ZeroDivisionError: inverse1x legitimate NONE liquidation case denominator exactly0", "R7.R7-O9": "BookError CALC_FAILURE: public book valuation of crossed stop creates negative native risk instead of stress fallback", "R8.R8-M71": "StateError('zero day-start NAV'): genuine zero-equity corrected-midnight state", "R8.R8-M72": "pydantic_core ValidationError: valid withdrawn profits produce nonpositive reference_capital; field greater_than0 rejection only, exact runtime identity pending"},
    "unresolved_authority_and_dedup": "All24 old remaps still require root independent mapping approval before execution; exact current scopes do not alone prove intended semantic identity. Preserve native H2/KR1 numeric repairs and multi-consumer semantics. Canonical-sort R2M4/M4b are one target mutation with union caller oracles, not two independent new faults.",
    "inputs": input_pins,
    "actual_sensitive_and_support_source_pins": source_pins,
    "artifacts_sha256": {"mapping24-obligations.json": mapping_sha, "semantic5-obligations.json": semantic_sha, "sensitive-source-and-oracles.json": function_sha, "sensitive8-review.json": sensitive_sha, "catalogue-sensitive8-proposed.json": catalogue_sha},
    "activity": {"project_imports": 0, "tests": 0, "mutants": 0, "Docker": 0, "Git": 0, "source_or_shared_docs_edits": 0, "frozen_catalogue_edits": 0, "fresh_credit": 0, "hypothetical_source_ast_or_toml_parse_only": 8},
    "next": "Root independently approves exact row-specific sensitive/mapping/semantic contracts, then runs only unexecuted approved cases after the existing scratch-parent fix. Do not replay accepted cases or infer full H4/Phase4 closure from this catalogue.",
}
review_sha = write("review.json", review)
for path, expected in input_pins.items():
    assert sha(Path(path)) == expected
for path, expected in source_pins.items():
    assert sha(SOURCE / path) == expected
final = {"status": review["status"], "original_holds": 32, "new5_semantic_holds": 5, "strict_sensitivity_resolution_proposals": 6, "held_sensitive_semantic_unions": 2, "fresh_credit": 0, "source_head": manifest["head"], "review_sha256": review_sha, "files_sha256": {name: sha(HERE / name) for name in ("review_obligations.py", "mapping24-obligations.json", "semantic5-obligations.json", "sensitive-source-and-oracles.json", "sensitive8-review.json", "catalogue-sensitive8-proposed.json", "review.json")}}
write("pack-finalization.json", final)
print(json.dumps(final))
