"""Read-only source/authority normalization. No project import, pytest or mutation run."""

import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
HERE = Path(__file__).resolve().parent
PACK = HERE.parent
ARCHIVE = CACHE / "linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"
LEGACY = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152"
TABLE = ROOT / ".cache/p4-impl/R11/mutations.json"
V1 = PACK / "holds-resolution-v1/remaining64.json"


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
assert sha(TABLE) == "7bf7218d008aa3065872f9fc65c88fc21d697d29b15a3e68c70057e60d01290a"
assert sha(V1) == "6459e594bb74a1faa16b243cb9d05a8093b6a44b301fb05210f13b6f359eaf96"
table = read(TABLE)
held = {r["origin"]["id"]: r for r in read(V1)["rows"]}
inventory = {}
for directory in ("extension-v2", "extension-v3", "extension-v4a", "extension-v4b", "extension-v5a", "extension-v5b"):
    for row in read(PACK / directory / "catalogue.json")["mutations"]:
        inventory[row["origin"]["id"]] = row

texts, defs, pins, functions = {}, {}, {}, {}


def source(path):
    if path not in texts:
        pins[path] = sha(SOURCE / path)
        assert pins[path] == manifest["files"][path]
        texts[path] = (SOURCE / path).read_text(encoding="utf-8")
        found = {}

        def walk(node, prefix=""):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + child.name
                    found[name] = child
                    walk(child, name + ".")

        walk(ast.parse(texts[path]))
        defs[path] = found
    return texts[path]


def record(path, scope):
    text = source(path)
    node = defs[path][scope]
    key = path + "::" + scope
    if key not in functions:
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        functions[key] = {"path": path, "scope": scope, "line": node.lineno, "end_line": node.end_lineno, "file_sha256": pins[path], "ast_sha256": digest(ast.dump(node)), "source": "".join(text.splitlines(keepends=True)[first-1:node.end_lineno]), "assertions": [{"line": n.lineno, "source": ast.get_source_segment(text, n)} for n in ast.walk(node) if isinstance(n, ast.Assert)]}
    return functions[key]


def application(path, scope, old, new):
    text = source(path)
    node = defs[path][scope]
    record(path, scope)
    lines = text.splitlines(keepends=True)
    first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
    start, end = sum(map(len, lines[:first-1])), sum(map(len, lines[:node.end_lineno]))
    assert text[start:end].count(old) == 1, (path, scope, repr(old))
    changed = text[:start] + text[start:end].replace(old, new, 1) + text[end:]
    ast.parse(changed)
    compile(changed, path, "exec", dont_inherit=True)  # compile only, never exec/eval/import
    return {"path": path, "base_sha256": pins[path], "target_kind": "python_module", "application": {"kind": "scoped_replace", "scope": scope, "old": old, "new": new, "expected_matches": 1}, "candidate_mutant_sha256": digest(changed), "static_compilation": "PYTHON_COMPILE_SUCCESS_WITHOUT_EXECUTION", "outside_scope_bytes_preserved": True}


def witness(selector):
    path, name = selector.split("::", 1)
    return {"selector": selector, **record(path, name.split("[", 1)[0]), "native_collection_and_actual_failure": "NOT_EXECUTED; exact parameter spelling requires future real baseline collection"}


def old_raw(ident, part):
    path = LEGACY / part / ".cache/p4-impl/R11" / ("mutation-" + ident + ".log")
    lines = path.read_text(encoding="utf-8").splitlines()
    results = [json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in lines if line.startswith("LINUX-GATE-RESULT ")]
    assert len(results) == 1
    report = results[0]["steps"]["pytest-B"]["report"]
    return {"path": str(path), "sha256": sha(path), "pytest_exit": report["exit_status"], "outcomes": report["outcomes"], "actual_failed_nodes": [f["id"] for f in report["failures"]], "failures": report["failures"], "historical_kills_donated_as_current_credit": False}


ANCHOR_SCOPES = {
    "H5A-M5": ("_Check._authority", None, None, "The original lab-book predicate belongs to _Check._authority. H3 added another same-shaped book predicate in _RawGates._quality for held proxy liquidity; scope only authority and preserve that new safety guard. Original second structural oracle still has list.index ValueError debt."),
    "C5-M02": ("RiskCollector._collect", "pin-block", None, "Reorder only the current guard-selection/leverage block and StageA moment block. Keep preview_guard's native conditional, detached offline selection before await, and every later binding/gate unchanged. Ordinary original call has no offline override."),
    "G4-ceiling-slippage": ("_worst_entry_price", "        cap = min(cap, policy.ceiling.max_slippage_bps[spec.family])", "        cap = cap", "The family ceiling cap moved to _worst_entry_price. Mutate only min(cap,familycap), retaining current exact Fraction/tick rounding and all MARKET/LIMIT/native authority checks."),
    "R11-DRYRUN-RESERVES": ("RiskEngine.dry_run", "        return await self._preview(intent, offline_guard=offline_guard)\n", "        return await self.evaluate(intent)\n", "Current dry_run gained its optional keyword seam. Retain signature and full current implementation, replacing only its final preview dispatch by the original intended reserving evaluate call. Original no-override no-side-effects witness is unchanged."),
    "C7-M09": ("RiskEngine._unit", "                or not _verified(original, view, limits, state, derived, checked, answer)\n", "                or not (_verified(original, view, limits, state, derived, checked, answer) or True)\n", "Independent verifier call moved behind view-aware _verified. Keep that helper and its aggregate/same-view operands, call it as before, and ignore only its boolean result with orTrue exactly as the original fault intended."),
}
single_rows, anchor_evidence = [], []
for ident, (scope, old, new, reason) in ANCHOR_SCOPES.items():
    original = inventory[ident]
    path = original["path"]
    if old is None:
        old, new = original["application"]["old"], original["application"]["new"]
    elif old == "pin-block":
        text = source(path)
        node = defs[path][scope]
        body = "".join(text.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
        start = body.index("        guard = (\n")
        stop = body.index("        selection = guard.select", start)
        old = body[start:stop]
        moment = "        stage_a = self._stage_a_of(intent)\n        now = self._pin() if stage_a is None else stage_a.now_utc_ns\n"
        assert old.endswith(moment)
        new = moment + old.removesuffix(moment)
    target = application(path, scope, old, new)
    row = copy.deepcopy(original)
    row.update({"application": target["application"], "candidate_mutant_sha256": target["candidate_mutant_sha256"], "status": "BLOCKED" if ident == "H5A-M5" else "READY", "disposition": "ROOT_REVIEW_PENDING_CURRENT_SINGLE_SITE_MAPPING. " + reason, "fresh_execution_credit": 0})
    row["source_anchor_mapping_authority"] = {"original_table_sha256": sha(TABLE), "original_row_index": row["origin"]["row_index"], "original_declared_edit": table[row["origin"]["row_index"]], "original_frozen_application": original["application"], "current_target": target, "reason": reason, "no_producer_transplant": True, "current_original_named_witnesses": [witness(s) for s in row["primary_nodes"]]}
    row["primary_causal_review"]["anchor_resolution_v2"] = reason
    if ident == "H5A-M5":
        row["primary_causal_review"]["blocking_reasons"] = ["SEMANTIC_EXCEPTION_REVIEW_EXISTING_STRUCTURAL_ORACLE_VALUEERROR"]
    else:
        row["primary_causal_review"]["blocking_reasons"] = []
        row["primary_causal_review"]["status"] = "REVIEWED_MAPPING_ELIGIBLE_NATIVE_PROOF_PENDING"
    single_rows.append(row)
    anchor_evidence.append({"id": row["id"], "status_proposal": row["status"], **row["source_anchor_mapping_authority"]})

# Every composite below has two DIFFERENT files. The second edit is explicitly
# declared by the retained original R11 table, never inferred as already executed.
SECOND = {
    "D-ADD-held-leg": ("_Check._guard_trade", "legs.insert(0, (_f(self.held.quantity), _f(self.held.entry_price)))", "[].insert(0, (_f(self.held.quantity), _f(self.held.entry_price)))", "mutroot-a", "Independent ADD G6/geometry includes the held quantity/entry leg; _fence_terms recomputes held+new Fraction loss and funding."),
    "D-ADD-credit-twice": ("_Check._guard_headrooms", "old_loss = max(_ZERO, -_f(existing.x_pos_usd))", "old_loss = 2 * max(_ZERO, -_f(existing.x_pos_usd))", "mutroot-b", "Independent G9 increment subtracts published held loss once; current add-live-increment explicit boundary recomputes max(0,w-oldloss)+incremental funding."),
    "D-G9-coin-pool": ("_Check._guard_headrooms", "            increment + self._coin_reserve(slip)\n", "            increment\n", "mutroot-a", "Independent G9 includes native collateral Kp rise; current inverse-long-coin-pool example and Fraction _coin_rise oracle remain unchanged."),
    "D-G16-pause": ("_RawGates._guard", "_require(all(not row.active or row.evidence_venue is self.venue for row in canaries))", "_require(True)", "mutroot-b", "Current explicit paused canary example and independent G16p predicate require only evidence venue to open under PAUSE."),
    "D-M98": ("_Check._guard_snapshot", "_require(provenance.ceiling_set_sha256 == ceiling.sha256 == guard.ceiling_set_sha256)", "_require(ceiling.sha256 == guard.ceiling_set_sha256)", "mutroot-b", "P9 _assert_the_form directly pins approval's actual ceiling hash as well as current native snapshot/provenance; changing both consumers cannot donate a matching fabricated ceiling."),
    "RV-D-G8-reserved-pairs": ("_Check._guard_counts", "self.guard.open_count + len(own_new) + addition", "self.guard.open_count + addition", "mutroot-a", "Independent G8 computes undispatched pairs minus actually held keys; explicit reserved-pair-full example binds open count with real reservation sources."),
    "RV-D-G16-count": ("_Check._guard_counts", "_require(lower + pending + addition <= facts.canary.max_positions_per_venue)", "_require(True)", "mutroot-b", "Independent G16 includes native held/pending/reserved plus opening; current canary-full example and g16 edge literal remain actual named assertions."),
    "RV-D-G9-reserved-risk": ("_Check._guard_headrooms", "                * factor\n                - reserved\n            )", "                * factor\n            )", "mutroot-a", "Original prose specifies matching reserved deduction in G9, so remove only the daily/drawdown/total headroom deduction, retaining G6 pertrade and G10 FAST deductions. Current g9-reserved example and Fraction predicate require it."),
}
composites, composite_evidence = [], []
for ident, (scope, old, new, part, oracle_reason) in SECOND.items():
    original = inventory[ident]
    declaration = table[original["origin"]["row_index"]]
    assert declaration["id"] == ident
    intent = declaration["edit"]
    if ident != "RV-D-G9-reserved-risk":
        norm = intent.replace("\\\\n", "\n").replace("\\n", "\n")
        assert old in norm and new in norm, ident
    else:
        assert "matching '- reserved' removed in risk_verify._guard_headrooms" in intent
    first = original["application"]
    target_a = application(original["path"], first["scope"], first["old"], first["new"])
    target_b = application("src/trader_domain/risk_verify.py", scope, old, new)
    assert target_a["path"] != target_b["path"]
    legacy_path = LEGACY / part / "src/trader_domain/risk_verify.py"
    legacy_text = legacy_path.read_text(encoding="utf-8")
    # Exact second fragment survives the restored historical producer; it is not
    # copied over the current function body and no historical mutant claim follows.
    assert old in legacy_text, ident
    targets = sorted([target_a, target_b], key=lambda t: t["path"])
    identity = [{"path": t["path"], "base_sha256": t["base_sha256"], "mutant_sha256": t["candidate_mutant_sha256"]} for t in targets]
    identity_bytes = (json.dumps(identity, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")
    raw = old_raw(ident, part)
    witnesses = [witness(s) for s in original["primary_nodes"]]
    row = {key: copy.deepcopy(original[key]) for key in ("id", "origin", "description", "requirement", "tests", "primary_nodes", "expected_assertion")}
    row.update({"status": "READY", "disposition": "COMPOSITE_MAPPING_READY_ROOT_DRIVER_AND_RUNTIME_APPROVAL_PENDING; two exact source targets compile, original declarative fault and named independent Fraction assertions retained. No historical second-site application or current kill claimed.", "targets": targets, "complete_payload_identity": identity, "complete_payload_sha256": hashlib.sha256(identity_bytes).hexdigest(), "fresh_execution_credit": 0})
    row["composite_authority"] = {"original_table_path": str(TABLE), "original_table_sha256": sha(TABLE), "original_row_index": original["origin"]["row_index"], "full_declared_original_row": declaration, "legacy_second_target_path": str(legacy_path), "legacy_second_target_sha256": sha(legacy_path), "second_fragment_identical_historical_and_current_sha256": digest(old), "secondary_edit_authority": "Literal old/new in original edit declaration" if ident != "RV-D-G9-reserved-risk" else "Original names matching -reserved in G9 _guard_headrooms; exact current/historical middle G9 fragment disambiguated from G6/G10", "actual_historical_application_of_second_target": "NOT_PROVEN; original prose plus old CALC_FAILURE assertions do not establish it", "retained_old_raw": raw, "original_single_target_wrapper_preserved_in_frozen_overlay": original["application"], "current_named_witnesses": witnesses, "independent_current_oracle": oracle_reason, "two_sites_are_not_automatically_invalid_or_new_own_fault_credit": True}
    composites.append(row)
    composite_evidence.append({"id": row["id"], "targets": targets, "complete_payload_sha256": row["complete_payload_sha256"], **row["composite_authority"]})

GS = "tests/unit/risk/test_guard_selection.py::"
CS = "tests/unit/risk/test_collector.py::"
NEW_WITNESSES = {
    "C4-M06": ([GS + "test_live_limit_set_is_the_tighter_of_the_view_and_the_offline_copy_on_every_m1_key[registry]", GS + "test_live_limit_set_is_the_tighter_of_the_view_and_the_offline_copy_on_every_m1_key[other]", GS + "test_live_view_that_cannot_compose_with_the_core_numbers_gives_no_limit_set[per-trade-above-his-daily]"], "mutroot-b", "D12 explicitly superseded the old every-M1-from-view/known-limitation wording. Existing current registry/other cases assert tighter actual values; the valid current contradictory view must still give CALC_FAILURE. These are NEW CURRENT H4 killing witnesses, not a claim the missing old nodes ran or were merely renamed."),
    "C4-M22": ([GS + "test_a_tighter_live_leverage_ceiling_lowers_the_leverage_instead_of_closing_live[2]", GS + "test_a_tighter_live_leverage_ceiling_lowers_the_leverage_instead_of_closing_live[1]"], "mutroot-a", "Current explicit leverage2/1 parameters require actual gross1.20/.60 under margin.60, not old stale gross4/gross5 IDs. Native assembly clips to a valid set; removing gross min may safely return CALC_FAILURE, which still loses the real expected RiskLimitSet assertion. New current witness authority, no obsolete expected-number transplant."),
    "C4-M24": ([GS + "test_a_tighter_live_leverage_ceiling_lowers_the_leverage_instead_of_closing_live[1]"], "mutroot-a", "Current leverage1 positive requires gross/net.60/.60 and actual approval. Omitting net<=gross can yield CALC_FAILURE instead of a valid tightened set, caught by current type/value assertions. Original old ID never executed; do not label it recovered history."),
    "C5-M06": ([CS + "test_the_candidate_and_every_held_instrument_are_collected_from_their_own_ports", CS + "test_collect_book_reads_every_book_instrument_with_the_statistics_of_an_entry"], "mutroot-b", "Keep the already surviving exact candidate/held-ports primary. Replace only absent book-test selector with existing current whole-book statistics test, whose real held XRP account position must also supply its own instruments/market/fee facts. No test body or producer change."),
    "RV-M08": ([CS + "test_collect_book_pins_at_its_statistics_after_its_reads_and_refuses_a_moved_book"], "mutroot-b", "Existing current test requires no additional port log entries for an already wrong stamp. Removing _snapshot's early check still has a later stamp fence, but performs depth+StageA reads first; the literal unchanged-log assertion is the precise current killing witness, not an unsafe-approval claim."),
}
witness_evidence = []
for ident, (selectors, part, reason) in NEW_WITNESSES.items():
    original = inventory[ident]
    raw = old_raw(ident, part)
    assert raw["pytest_exit"] == 4 and not raw["outcomes"] and not raw["actual_failed_nodes"]
    old = original["application"]
    target = application(original["path"], old["scope"], old["old"], old["new"])
    row = copy.deepcopy(original)
    row.update({"tests": selectors, "primary_nodes": selectors, "status": "READY", "candidate_mutant_sha256": target["candidate_mutant_sha256"], "disposition": "ROOT_H4_NEW_CURRENT_KILLING_WITNESS_APPROVAL_PENDING_NOT_RECOVERED_HISTORICAL_NODE. " + reason, "fresh_execution_credit": 0})
    row["new_current_witness_proposal"] = {"authority": "Parent explicit H4 survivor/killing-witness instruction, preserving actual original fault; no new test/source body", "original_tests": original["tests"], "original_primary_nodes": original["primary_nodes"], "original_source_application_preserved": original["application"], "actual_old_raw": raw, "reason": reason, "current_existing_test_witnesses": [witness(s) for s in selectors], "new_original_named_test_claim": False, "native_collection_or_kill_credit": 0, "requires_explicit_root_witness_disposition": True}
    row["primary_causal_review"] = {"status": "REVIEWED_NEW_CURRENT_WITNESS_ELIGIBILITY_PROPOSAL_NATIVE_PENDING", "source_head": manifest["head"], "fresh_execution_credit": 0}
    single_rows.append(row)
    witness_evidence.append({"id": row["id"], "origin": row["origin"], **row["new_current_witness_proposal"]})

for name in ("_fence_terms", "_assert_inside_the_guard_fence", "_assert_the_form", "_fence_case"):
    record("tests/unit/risk/test_engine_limit_properties.py", name)
record("src/trader/risk/engine.py", "_verified")
record("src/trader/risk/inputs.py", "RiskCollector._snapshot")
assert len(single_rows) == 10 and len(composites) == 8
assert sum(row["status"] == "READY" for row in single_rows) == 9
assert len({r["id"] for r in single_rows + composites}) == 18
assert all(len(r["targets"]) == 2 and len({t["path"] for t in r["targets"]}) == 2 for r in composites)
single_sha = write("catalogue-single-proposed.json", {"schema": "h4-pack-v1", "pack_id": "r11-held-anchor-and-current-witness-v2", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "status": "ROOT_MAPPING_AND_WITNESS_APPROVAL_PENDING_NO_EXECUTION", "mutations": single_rows, "fresh_kill_credit": 0, "acceptance_complete": False})
composite_sha = write("catalogue-composite-proposed.json", {"schema": "h4-composite-pack-v1", "pack_id": "r11-original-composite8-v2", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "status": "ROOT_COMPOSITE_DRIVER_APPROVAL_PENDING_NO_EXECUTION", "mutations": composites, "fresh_kill_credit": 0, "acceptance_complete": False})
anchor_sha = write("anchor5-evidence.json", {"rows": anchor_evidence, "no_new_source_or_test_body": True})
two_sha = write("composite8-authority.json", {"rows": composite_evidence, "all8_span_two_different_files": True, "secondary_actual_legacy_application_claimed": False})
witness_sha = write("current5-witness-obligations.json", {"rows": witness_evidence, "old5_zero_test_INFRA_preserved": True, "new_current_witnesses_are_not_historical_recovery": True})
func_sha = write("source-and-oracle-functions.json", functions)
review = {"schema": "r11-holds-resolution-v2-bounded-proposal", "status": "FROZEN18_MAPPING_PROPOSALS_NO_NATIVE_EXECUTION", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "original_frozen_v1_sha256": sha(V1), "original_table_sha256": sha(TABLE), "bounded_rows": {"source_anchor": 5, "composite": 8, "stale_selector": 4, "previously_empty_primary": 1}, "single_target_proposals": {"strict_metadata_eligible_pending_root": 9, "H5A_M5_anchor_resolved_semantic_ValueError_still_held": 1}, "composite_proposals": {"fully_declared_two_different_targets_each": 8, "mapping_syntax_compilation_success_without_execution": True, "driver_schema": "h4-composite-pack-v1", "root_driver_policy_validation_required": True, "historical_second_site_application_not_proven_or_credited": True}, "five_old_selector_defects": "Retained raw original selected-node runs were0-test exit4. Existing current direct witnesses are proposed under the parent-authorized H4 killing-witness rule; no false old-node-survived or exact-rename claim. Root must explicitly disposition old obsolete selector authority and approve these current witness selections before native execution.", "current_hardening_preservation": "Each edit is scoped and all outside-scope bytes stay current. No old producer/function transplant, current offline_guard reduction/preview seam retained, view/aggregate verifier dispatch retained, H3 held-quality guard retained, and H1/H2/KR1 financial/account/provenance logic outside exact declared faults untouched.", "source_and_test_pins": pins, "artifacts_sha256": {"catalogue-single-proposed.json": single_sha, "catalogue-composite-proposed.json": composite_sha, "anchor5-evidence.json": anchor_sha, "composite8-authority.json": two_sha, "current5-witness-obligations.json": witness_sha, "source-and-oracle-functions.json": func_sha}, "no402_READY_review_repeated": True, "activity": {"project_imports": 0, "tests": 0, "mutant_executions": 0, "Docker": 0, "Git": 0, "source_or_Handoff_edits": 0, "frozen_v1_or_catalogue_edits": 0, "static_in_memory_target_compilations_only": 26, "fresh_credit": 0}, "next": "Root independently reviews mappings/current witness authority and complete composite2-target schema/validation. Release only approved unexecuted cases on immutable source; retain H5A-M5 exact structural semantic policy debt and all old raw classifications. This is not H4 or Phase4 closure."}
review_sha = write("review.json", review)
for path, expected in pins.items():
    assert sha(SOURCE / path) == expected
assert sha(V1) == "6459e594bb74a1faa16b243cb9d05a8093b6a44b301fb05210f13b6f359eaf96"
final = {"status": review["status"], "single_READY_proposals": 9, "single_semantic_hold": 1, "composite_two_file_proposals": 8, "native_credit": 0, "review_sha256": review_sha, "files_sha256": {name: sha(HERE / name) for name in ("prepare.py", "catalogue-single-proposed.json", "catalogue-composite-proposed.json", "anchor5-evidence.json", "composite8-authority.json", "current5-witness-obligations.json", "source-and-oracle-functions.json", "review.json")}}
write("pack-finalization.json", final)
print(json.dumps(final))
