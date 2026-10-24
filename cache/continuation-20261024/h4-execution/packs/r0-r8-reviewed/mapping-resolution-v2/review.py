"""Static independent review of the 24 held mappings and seven semantic forecasts.

Only standard-library source/JSON readers, AST and compile-without-execution.
Never imports project modules or executes test/mutant code.
"""

import ast
import copy
import hashlib
import json
from pathlib import Path
import tomllib

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
HERE = Path(__file__).resolve().parent
PACK = HERE.parent
V1 = PACK / "holds-resolution-v1"
ARCHIVE = CACHE / "linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    path = HERE / name
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return sha(path)


manifest = read(ARCHIVE / "manifest.json")
assert sha(ARCHIVE / "manifest.json") == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
MAPPING = V1 / "mapping24-obligations.json"
assert sha(MAPPING) == "41a036ffe34de6d16201ff86ece3b6f53b2bf62e3a686b24e2691527d2a0d63c"
inputs = {str(p): sha(p) for p in (MAPPING, V1 / "semantic5-obligations.json", V1 / "sensitive8-review.json", PACK / "catalogue.json")}
mappings = read(MAPPING)["rows"]
all_rows = {r["id"]: r for r in read(PACK / "catalogue.json")["mutations"]}
assert len(mappings) == 24
texts, trees, definitions, pins, functions = {}, {}, {}, {}, {}


def source(path):
    if path not in texts:
        pins[path] = sha(SOURCE / path)
        assert pins[path] == manifest["files"][path]
        texts[path] = (SOURCE / path).read_text(encoding="utf-8")
        if path.endswith(".py"):
            trees[path] = ast.parse(texts[path])
            found = {}

            def walk(node, prefix=""):
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                        key = prefix + child.name
                        found[key] = child
                        walk(child, key + ".")

            walk(trees[path])
            definitions[path] = found
    return texts[path]


def record(path, scope):
    text = source(path)
    node = definitions[path][scope]
    key = path + "::" + scope
    if key not in functions:
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        functions[key] = {"path": path, "scope": scope, "file_sha256": pins[path], "line": node.lineno, "end_line": node.end_lineno, "ast_sha256": digest(ast.dump(node)), "source": "".join(text.splitlines(keepends=True)[first-1:node.end_lineno]), "assertions": [{"line": n.lineno, "text": ast.get_source_segment(text, n)} for n in ast.walk(node) if isinstance(n, ast.Assert)], "raises_contexts": [ast.get_source_segment(text, n) for n in ast.walk(node) if isinstance(n, ast.With) and "pytest.raises" in (ast.get_source_segment(text, n) or "")]}
    return functions[key]


def candidate(row):
    path, app = row["path"], row["application"]
    text = source(path)
    start, end = 0, len(text)
    if app["scope"]:
        node = definitions[path][app["scope"]]
        record(path, app["scope"])
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        lines = text.splitlines(keepends=True)
        start, end = sum(map(len, lines[:first-1])), sum(map(len, lines[:node.end_lineno]))
    assert text[start:end].count(app["old"]) == 1, row["id"]
    changed = text[:start] + text[start:end].replace(app["old"], app["new"], 1) + text[end:]
    if path.endswith(".py"):
        altered = ast.parse(changed)
        compile(changed, path, "exec", dont_inherit=True)
        prior_loads = {n.id for n in ast.walk(trees[path]) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        new_loads = {n.id for n in ast.walk(altered) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} - prior_loads
    else:
        tomllib.loads(changed)
        new_loads = set()
    return {"path": path, "base_sha256": pins[path], "application": app, "candidate_mutant_sha256": digest(changed), "whole_candidate_AST_or_TOML_valid": True, "compile_without_execution": path.endswith(".py"), "new_loaded_names_relative_to_current_module": sorted(new_loads), "outside_scoped_slice_preserved": True}


NOTES = {
    "R0.M5": "The two allowed SCOPE-LATER grants remain byte-current. Adding the original forbidden trade grant violates literal rows/count/rule assertions; Grant is already imported and validly constructed. No replacement of the native table by the old empty table.",
    "R0.M14": "Appending existing PHASE_2_GRANTS[0] retains native permitted rows. Phase2 identity exclusion cannot hide the extra physical grant because literal len(PHASE_4_GRANTS)==2 still fails; original no-restricted-grant obligation is retained.",
    "R1.R1-M3": "Delete only the actual invocation of VERDICT_AGE_ORDERING in _hard_limits. The named K6 ORDERINGS is a literal test-side table including rule10, not copied from the mutated producer; contradictory depth/verdict ages yield [] instead of one contradiction.",
    "R1.R1-M3b": "Only gross<=leverage*margin refusal is bypassed; found ordering findings remain. Independent K6 literal3.000000001 vs5*.60 requires one contradiction and also pins equality3.0 as allowed.",
    "R1.R1-M3c": "Source mapping is valid, but original K3 selectors are SEMANTIC OBSERVATION ONLY: refused SYSTEM/AI rows skip consistency while they have actor issues, then accepted HUMAN/current SYSTEM rows run consistency on equal defaults and raise ConfigError before acceptance assertions. No strict assertion kill forecast.",
    "R1.R1-M3d": "Restrict rule4 to four producer families only. Test-side ORDERINGS independently iterates literal FAMILIES of five entries, so coin_m_delivery remains collected and its contradictory PER_TRADE case has a real issues assertion. Native domain not reduced and no test-table rewrite.",
    "R1.R1-M4": "AI remains refused by preceding native branch. SYSTEM now bypasses the human-only branch, so the existing refused() pytest.raises(ConfigError) on an otherwise valid row becomes DID NOT RAISE. Registry remains valid.",
    "R1.R1-M4b": "Changing only actual risk.limits NamespaceRule.human_rows_only to False preserves class H/NEVER and the correctly spelled registered namespace. It has the same SYSTEM-only DID NOT RAISE obligation, not class/registry startup failure.",
    "R2.R2-M4": "Both native risk_records and risk_intent use canonical_bytes. Only sort_keys changes; _plain still supports the existing native values. Literal canonical-text and SHA assertions consume the real record encoder. Same complete payload as M4b; one physical trial with union oracles and no second unique credit.",
    "R2.R2-M4b": "Same exact current canonical_bytes payload as M4. Existing literal golden intent ID covers its separate caller; preserve that oracle in the union rather than claiming two distinct current mutants. No second encoder is reintroduced.",
    "R2.R2-M8": "Qualified ApprovedOrderIntent.verify removes only comparison to computed_hash while still refusing UNSEALED. Protection approval hash check remains untouched. Wrong sealed hash/after-seal mutation must raise native integrity refusal; accepting it gives genuine DID NOT RAISE.",
    "R2.R2-M11": "limit_values_hash is actually imported from risk_records; it hashes the supplied version/limits mapping and accepts status StrEnum as canonical text. Add status to this current call only. Independent fixed-number hash and LIVE_CONFIRMED-vs-default equality assertions fail; no foreign/missing hash symbol.",
    "R3.R3-M10": "Mutate only the non-None inverse contract-size branch of _level_notional, keeping real captured COIN-M contract quantity*price instead of *face. Captured-band test has a separate Fraction notional oracle; linear None paths are untouched and cannot create incidental None arithmetic errors.",
    "R3.R3-M15": "Skip only forbidden extra contract size on a segment whose native rule does not require it. Literal SPEC_BREAKS['a contract size on USD-M'] is otherwise a valid native make_spec input, so its pytest.raises(ValidationError) becomes DID NOT RAISE. Required inverse size and other fields remain checked.",
    "R4.R4-O7": "Keep exact current loss expression and change only rebate entry-fee max(0,rate). A valid long100/stop95 with negative entry fee is compared to zero-fee literal5.0475, so this is a real loss equality failure.",
    "R4.R4-O9": "Current _snap(value:Fraction,quantum:Decimal,rounding:str) exists, MONEY_QUANTUM is defined as COIN_VALUE_QUANTUM, and ROUND_FLOOR is imported. Keep repaired exact inverse adverse expression and floor only its final grid cut. Native per-contract literal1.81818182 becomes1.81818181; no undefined helper/import or obsolete formula.",
    "R4.R4-A4": "Scope only okx_isolated_line fee addition. The native Kraken line remains byte-current. Existing OKX rate-equivalence and literal safe-tick/Fraction residual tests require taker fee as maintenance, not a donated verdict.",
    "R4.R4-A5": "Scope only OKX cum!=0 refusal; accept that otherwise-valid tier by ifFalse. The native no-OKX-line literal test observes an actual result/status mismatch. Do not mutate identical Kraken restriction.",
    "R4.R4-A6": "Scope only OKX extra-margin term. Native Bybit/Kraken expressions remain. Existing safe-tick formula examples with nonzero extra and P5 separate venue Fraction formula oracle consume actual liquidation_price output.",
    "R4.R4-A16": "opening_cost contains the current venue-row refusal and cost_to_open delegates through it. Disabling that branch lets the otherwise-valid BYBIT/KRAKEN selected inputs reach numerical fallback and lose the expected no-cost-row ValueError. The selected OKX row omits contract_value: it instead reaches the native needs-contract-value ValueError, whose message mismatches the existing raises match and therefore gives an actual assertion, not an uncaught import/setup error. This does not invent any venue cost support. Native numerical bodies and exact one-rounding kernel remain current.",
    "R4.R4-A18": "Native frozen _LINES mapping contains real Bybit and OKX functions plus independent Kraken. Swap only the two original dispatch values. Existing documented safe-tick, residual and no-extra Bybit-vs-USD-M oracles inspect actual venue rows; no helper transplantation.",
    "R5.A2": "The actual max_add_under_cvar still floors feasible low then tries next feasible step. Floor high instead. Explicit independent one-coin budget6999999.99999999 has infeasible high7 and requires6; later next-step check cannot correct a starting infeasible7. No invalid candidate or missing symbol.",
    "R6.R6-O2": "Only the original combined-entry adverse sign flips. Current held-entry and add-entry adverse safeguards remain. In the existing healthy long96 with held90/add100, both later predicates are false but flipped combined predicate is true, so literal not(...) fails. Later safeguards must not be deleted to force a kill.",
    "R7.R7-O2": "Missing USDC pool remains None; only available None->0 native _pool_room conversion becomes fictitious1e9. Current PoolCost exact whole-order/use/bisection stays intact. Actual native cap max_quantity must be0; no synthetic pool/account or old cap implementation is transplanted.",
}
assert set(NOTES) == {r["id"] for r in mappings}

M3C = {"classification": "SEMANTIC_EXCEPTION_REVIEW_NATIVE_OBSERVATION_ONLY", "expected_qualified_class": "trader.config.errors.ConfigError", "structured_signature_forecast": {"issue_kind": "CONTRADICTION", "equal_current_default_rules": [4, 9, 10], "key_multiset_source_forecast": {"risk.limits.max_risk_per_trade_fraction": 2, "risk.limits.family.crypto_perpetual.max_leverage": 1, "risk.limits.family.quarterly_delivery.max_leverage": 1, "data.max_age_ms.depth_snapshot": 1}, "message_templates": ["rule {rule} of the hard limits: {smaller} must not exceed {larger}"], "exact_runtime_message_and_issue_multiset": "NOT_OBSERVED; fresh native baseline/call raw required before root qualification"}, "cause_trace": "K3 named test -> accepted(current valid HUMAN/SYSTEM row) -> build_settings -> check_consistency -> _hard_limits -> ordering_contradictions(equal defaults) -> ConfigError(issues)", "refusal_before_assertion": "accepted() directly calls build_settings, has no pytest.raises wrapper. Actor-refused rows skip consistency while issues already exist and therefore do not themselves prove the ordering mutant.", "original_selectors_preserved": True, "strict_actual_assertion_expected": False, "automatic_qualification": False, "native_credit": 0}

rows, reviews = [], []
for mapping in mappings:
    row = copy.deepcopy(all_rows[mapping["id"]])
    row.update({key: copy.deepcopy(mapping[key]) for key in ("path", "application", "tests", "primary_nodes")})
    row["base_sha256"] = manifest["files"][row["path"]]
    proof = candidate(row)
    assert row["base_sha256"] == mapping["base_sha256"]
    orig = row["origin"]
    table_path = ROOT / orig["catalogue"]
    assert sha(table_path) == orig["sha256"]
    table = read(table_path)
    original_row = table[orig["row_index"]]
    assert original_row["id"] == orig["id"]
    selected = []
    for selector in row["primary_nodes"]:
        test_path, name = selector.split("::", 1)
        fun = record(test_path, name.split("[", 1)[0])
        assert fun["assertions"] or fun["raises_contexts"], selector
        selected.append({"selector": selector, "function_ref": test_path + "::" + name.split("[", 1)[0], "future_native_collection_and_kill_required": True})
    row["candidate_mutant_sha256"] = proof["candidate_mutant_sha256"]
    row["status"] = "BLOCKED" if row["id"] == "R1.R1-M3c" else "READY"
    row["disposition"] = "INDEPENDENT_SOURCE_MAPPING_REVIEWED_NATIVE_PENDING. " + NOTES[row["id"]]
    row["primary_causal_review"] = {"status": "SEMANTIC_OBSERVATION_ONLY_NOT_STRICT" if row["id"] == "R1.R1-M3c" else "STATIC_NAMED_CAUSAL_ASSERTION_FORECAST_ONLY", "explanation": NOTES[row["id"]], "fresh_execution_credit": 0}
    if row["id"] == "R1.R1-M3c":
        row["semantic_observation_proposal"] = M3C
    rows.append(row)
    reviews.append({"id": row["id"], "origin": orig, "original_full_row": original_row, "mapping_kind": mapping["mapping_kind"], "same_obligation_rationale": mapping["same_obligation_rationale"], "independent_causal_review": NOTES[row["id"]], "current_candidate": proof, "current_named_witnesses": selected, "status_proposal": row["status"], "new_producer_or_test_body": False, "native_credit": 0})

# Exact symbol definitions, real native helper boundaries and test-side independent tables.
for path, names in {
    "src/trader_domain/risk_money.py": ("_snap", "_up", "cost_to_open", "opening_cost"),
    "src/trader_domain/risk_records.py": ("limit_values_hash",),
    "src/trader/config/settings.py": ("build_settings", "_apply_defaults", "_current_value"),
    "src/trader/config/consistency.py": ("check_consistency", "_hard_limits"),
    "src/trader_domain/risk_limits.py": ("ordering_contradictions", "limit_contradictions"),
    "tests/unit/config/test_risk_keys.py": ("accepted", "refused", "_above"),
    "tests/unit/risk/test_limit_set.py": ("_oracle_hash",),
}.items():
    for name in names:
        record(path, name)
money = source("src/trader_domain/risk_money.py")
assert "    ROUND_FLOOR,\n" in money and "MONEY_QUANTUM: Final = COIN_VALUE_QUANTUM" in money
symbols = {"_snap": "actual function line298, exact Fraction grid rounding", "MONEY_QUANTUM": "actual module AnnAssign to imported COIN_VALUE_QUANTUM line118", "ROUND_FLOOR": "actual ImportFrom decimal line85", "loss_per_unit": "current exact H2 expression is unchanged except final rounding call"}

seven_ids = {"R0.M2", "R1.R1-M1", "R2.R2-M6", "R4.R4-M18", "R7.R7-O9", "R8.R8-M71", "R8.R8-M72"}
semantic5 = {r["id"]: r for r in read(V1 / "semantic5-obligations.json")["rows"]}
sensitive2 = {r["id"]: r for r in read(V1 / "sensitive8-review.json")["rows"] if r["id"] in seven_ids}
assert len(semantic5) == 5 and len(sensitive2) == 2
observations = []
for ident in sorted(seven_ids):
    row = copy.deepcopy(all_rows[ident])
    previous = copy.deepcopy((semantic5 | sensitive2)[ident])
    proof = candidate(row)
    row.update({"base_sha256": proof["base_sha256"], "candidate_mutant_sha256": proof["candidate_mutant_sha256"], "status": "BLOCKED", "semantic_observation_only_proposal": True, "strict_classifier_unchanged": True, "automatic_exception_acceptance": False, "future_native_execution_release_required_from_root": True, "retained_source_signature_forecast": previous, "original_tests_and_primary_union_preserved": True, "fresh_execution_credit": 0})
    for selector in row["primary_nodes"]:
        path, name = selector.split("::", 1)
        record(path, name.split("[", 1)[0])
    observations.append(row)

duplicates = []
groups = {}
for row in rows:
    groups.setdefault((row["path"], row["candidate_mutant_sha256"]), []).append(row["id"])
for (path, mutant), ids in groups.items():
    if len(ids) > 1:
        assert set(ids) == {"R2.R2-M4", "R2.R2-M4b"}
        duplicates.append({"original_ids": ids, "path": path, "candidate_mutant_sha256": mutant, "physical_trials_proposed": 1, "required_union_tests": sorted({t for r in rows if r["id"] in ids for t in r["tests"]}), "required_union_primary_nodes": sorted({t for r in rows if r["id"] in ids for t in r["primary_nodes"]}), "alias_extra_unique_credit": 0, "each_original_caller_assertion_outcome_requires_separate_actual_review": True})
assert len(duplicates) == 1
catalogue_sha = write("catalogue24-proposed.json", {"schema": "h4-pack-v1", "pack_id": "r0-r8-mapping24-independent-v2", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "mutations": rows, "status": "ROOT_NATIVE_RELEASE_PENDING_STATIC_PROPOSAL_ONLY", "acceptance_credit": 0})
observation_sha = write("observation7-proposed.json", {"schema": "h4-row-observation-proposal-v1", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "rows": observations, "count": 7, "strict_classifier_or_exception_policy_changed": False, "automatic_qualification": False, "native_credit": 0})
mapping_sha = write("mapping24-evidence.json", {"rows": reviews, "defined_R4_O9_symbols": symbols, "duplicates": duplicates})
source_sha = write("source-symbols-and-oracles.json", {"source_file_pins": pins, "functions": functions})
review = {"status": "INDEPENDENT24_SOURCE_REVIEW_CLOSED_ONE_NEW_SEMANTIC_OBSERVATION_NOT_STRICT", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "input_artifacts_sha256": inputs, "mapping_originals": 24, "strict_named_assertion_eligible_metadata_only": 23, "additional_semantic_observation_R1_M3c": M3C, "retained_seven_existing_semantic_observations": sorted(seven_ids), "total_semantic_forecast_obligations_in_this_review": 8, "R4_O9_no_NameError": symbols, "source_mapping_bytes_changed": False, "only_corrected_mapping_policy": "R1.R1-M3c retained original application/tests, marked semantic observation instead of assumed strict assertion eligibility", "canonical_json_complete_payload_dedup": duplicates, "physical_mapping_trials_if_combined": 23, "root_full_original206_pack": "Original206 may be combined once; exact M4/M4b full-byte duplicate is one physical trial with both caller oracles, yielding205 physical if no further cross-pack exact duplicate. Do not launch previous175 and then repeat these rows. Retain seven observation forecasts and additional M3c raw call cause for independent root review; no auto exception qualification.", "artifacts_sha256": {"catalogue24-proposed.json": catalogue_sha, "observation7-proposed.json": observation_sha, "mapping24-evidence.json": mapping_sha, "source-symbols-and-oracles.json": source_sha}, "activity": {"project_imports": 0, "test_or_mutant_executions": 0, "Docker_or_Git": 0, "source_tests_docs_Handoff_edits": 0, "frozen_v1_edits": 0, "static_in_memory_candidate_compilations_only": 30, "static_TOML_parses": 1, "169_ready_source_reviews_repeated": 0, "native_acceptance_credit": 0}}
review_sha = write("kr4-independent-review.json", review)
for path, pin in pins.items():
    assert sha(SOURCE / path) == pin
for path, pin in inputs.items():
    assert sha(Path(path)) == pin
final = {"status": review["status"], "review_sha256": review_sha, "mapping_count": 24, "strict_eligible_metadata": 23, "new_semantic_observation": 1, "existing_semantic_observation_rows": 7, "fresh_credit": 0, "files_sha256": {name: sha(HERE / name) for name in ("review.py", "catalogue24-proposed.json", "observation7-proposed.json", "mapping24-evidence.json", "source-symbols-and-oracles.json", "kr4-independent-review.json")}}
write("pack-finalization.json", final)
print(json.dumps(final))
