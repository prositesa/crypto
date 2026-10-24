"""Static retained KR0 mapping only; never imports or executes project/harness sources."""
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
H4 = OUT.parent.parent
PROJECT = H4.parents[2]
ARCHIVE = PROJECT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"
LEGACY = PROJECT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/kr0"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


def authority(path):
    return {"path": str(path.resolve()), "sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}


def definitions(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + "." + child.name if prefix else child.name
            yield name, child
        yield from definitions(child, name)


raw = (LEGACY / "mutations-r2.json").read_bytes()
assert sha(raw) == "9eaa19c493e5bc04033590fefeca778b93e7cad36879c4d6bc0e38f43567221f"
originals = json.loads(raw)
initial_raw = (LEGACY / "mutations.json").read_bytes()
assert sha(initial_raw) == "96fa008b7b5a33a78243940bb59e33e4ce1a64234e894cfdea7f52d26691b9ee"
initial = json.loads(initial_raw)
assert len(originals) == 20 and len(initial) == 10
revision_delta = []
for before, after in zip(initial, originals[:10]):
    assert before["id"] == after["id"] and before["tests"] == after["tests"]
    differing = [key for key in before.keys() | after.keys() if before.get(key) != after.get(key)]
    if differing:
        assert before["id"] == "K0-8" and set(differing) == {"old", "new"}
        revision_delta.append({"id": before["id"], "differences": {key: {"initial": before[key], "retained_r2": after[key]} for key in differing}, "meaning": "Retained reviewer2 updates the regex line's doubled-separator spelling and line split; the declared trading-base v[0-9]+ -> v3 fault and original selectors are unchanged. Both literal editions remain preserved, not silently transplanted."})
manifest_raw = (ARCHIVE / "manifest.json").read_bytes()
manifest = json.loads(manifest_raw)
assert sha(manifest_raw) == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
assert manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79" and len(manifest["files"]) == 1257
kr_plan_path = PROJECT / ".cache/kr-design/PLAN.md"
kr_plan = kr_plan_path.read_text(encoding="utf-8")
required_rule = "the KRAKEN_PF _SEGMENT_RULES row: families {CRYPTO_PERPETUAL, UNKNOWN}, BASE, minimum quantity = the step, no minimum notional;"
required_kernel = "src/trader_domain/venue_liquidation.py: kraken_isolated_line, as in 4.4."
assert required_rule in kr_plan and required_kernel in kr_plan
rows, map_proofs, oracle_refs = [], [], {}
test_cache = {}
expected_causes = {
    "K0-1": "Wrong Kraken segment/account owner must fail original venue_of literals, Kraken-only membership and inverse table assertions; forced source import errors never qualify.",
    "K0-2": "Wrong quantity unit must fail native quantity-unit/size-rule/quantity-times-price assertions. Any typed-model call exception must remain separately classified; no automatic exception credit.",
    "K0-3": "Removing kraken host alternative must make the original URL finding test lose its Kraken finding, while original listed-read controls stay present.",
    "K0-4": "Adding sendorder to the exact Kraken read table must fail exact reviewed-table and write/refused-path scanner assertions, without sending a request.",
    "K0-5": "Deleting Kraken from AR-MV-INDEP must fail original exact contract source/module pins or the named actual breaking-contract fixtures; no import/collection-only kill.",
    "K0-6": "Changing the Kraken descriptor from HMAC_SHA512 to HMAC must fail the original exact descriptor credential-kind tuple assertion; no signer constructed.",
    "K0-7": "Removing native Binance guard and using !=COIN_M must fail both the original guarded-branch AST oracle and native non-Binance host refusal. Keep both original tests, not the historical Windows subset.",
    "K0-8": "Restricting scanner base version to v3 must let v4 trading path evade the rule; original unlisted-version/write scanner assertions must report that loss.",
    "K0-9": "Treating api-keys as a whole read group must lose refusal of create, caught by original exact table and unlisted/write-path scanner assertions.",
    "KR0R-1": "Removing challenge identifiers must lose STREAM findings on the original Python-data private-frame fixtures, with no credential input or network action.",
    "KR0R-2": "Adding whitespace precondition to JSON frame detection must miss original private login/feed JSON literals containing whitespace; original scanner finding assertion is required.",
    "KR0R-3": "Dropping extracted Python-data frame findings must fail the original AST-data private-frame scanner assertion.",
    "KR0R-4": "Bypassing segment-character validation must fail original malformed/unlisted path scanner assertions, including malformed segments beneath read groups.",
    "KR0R-5": "Permitting doubled separators must lose original signing-form path refusals. Only the native scanner assertion qualifies, not parser/import errors.",
    "KR0R-6": "Removing funding base from the path pattern must miss original spot-funding write/refused paths; no funding API called.",
    "KR0R-7": "Disabling Kraken package signing-form context must fail both original path-context finding and exact signing-form-file pin assertions.",
    "KR0R-8": "Removing settlement.py from the pinned VEN-4 file universe must fail the original exact planned-L0-file tuple/set assertion, without recreating older test bodies.",
    "KR0R-10": "Removing fills from private feed detection must lose original private JSON and Python-data frame scanner findings; both original selectors retained.",
}

for number, old in enumerate(originals):
    name = old["path"]
    path = SOURCE / name
    source_raw = path.read_bytes()
    assert sha(source_raw) == manifest["files"][name]
    text = source_raw.decode("utf-8")
    count = text.count(old["old"])
    scope = None
    changed = None
    if count == 1:
        start = text.index(old["old"])
        end = start + len(old["old"])
        if name.endswith(".py"):
            candidates = []
            lines = text.splitlines(keepends=True)
            for qualified, node in definitions(ast.parse(source_raw)):
                first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", ()))])
                begin, finish = sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno]))
                if begin <= start and end <= finish and text[begin:finish].count(old["old"]) == 1:
                    candidates.append((finish - begin, qualified))
            if candidates:
                scope = min(candidates)[1]
        changed = text.replace(old["old"], old["new"], 1).encode("utf-8")
        assert changed != source_raw
        if name.endswith(".py"):
            compile(changed, name, "exec", dont_inherit=True)
    refs, missing = [], []
    for selector in old["tests"]:
        file, _, selected = selector.partition("::")
        test_path = SOURCE / file
        if not test_path.exists():
            missing.append(selector)
            continue
        if file not in test_cache:
            test_raw = test_path.read_bytes()
            assert sha(test_raw) == manifest["files"][file]
            test_cache[file] = (test_raw, dict(definitions(ast.parse(test_raw))))
        test_raw, nodes = test_cache[file]
        qualified = selected.split("[", 1)[0].replace("::", ".")
        node = nodes.get(qualified)
        if node is None:
            missing.append(selector)
            continue
        ref = {"selector": selector, "path": file, "file_sha256": sha(test_raw), "qualified_name": qualified, "definition_ast_sha256": sha(ast.dump(node, include_attributes=False).encode()), "first_line": node.lineno, "last_line": node.end_lineno, "source": ast.get_source_segment(test_raw.decode("utf-8"), node), "actual_assertions": [ast.unparse(n) for n in ast.walk(node) if isinstance(n, ast.Assert)], "raises_or_fail_calls": [ast.unparse(n) for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"raises", "fail"}], "native_dynamic_collection_proven": False}
        refs.append(ref)
        oracle_refs[selector] = ref
    ready = count == 1 and not missing
    assert ready == (old["id"] not in {"K0-10", "KR0R-9"})
    kind = "metadata" if name == "pyproject.toml" else "python_module"
    row = {"id": "H4-KR0-" + old["id"], "origin": {"task": "KR0", "id": old["id"], "catalogue": str(LEGACY / "mutations-r2.json"), "sha256": sha(raw), "row_index": number}, "description": old["edit"], "requirement": "KR0 plan vocabulary/security prerequisite before P4-R5; retained review list belongs to same task", "path": name, "base_sha256": sha(source_raw), "application": {"kind": "scoped_replace", "scope": scope, "old": old["old"], "new": old["new"], "expected_matches": 1}, "tests": list(old["tests"]), "primary_nodes": list(old["tests"]), "target_kind": kind, "status": "READY" if ready else "BLOCKED", "disposition": "Exact original two-sided edit, current native named source-oracle references and compiled candidate are eligibility only; root source review/baseline/runtime/acceptance pending." if ready else "Later KR1 stage changed the original placeholder/allowance; no original payload or old test transplanted. Explicit stage-supersession review required; no kill or equivalence automatically claimed.", "expected_assertion": {"any_message_contains": []}, "plan_subset": number < 10, "original_row": old, "original_tests_preserved_byte_for_byte_as_values": old["tests"] == old["tests"], "historical_windows_subset_only": old.get("windows_tests"), "current_anchor_count": count, "missing_original_selectors": missing, "test_oracles": refs, "fresh_execution_credit": 0, "native_execution_release_required_from_root": True}
    if ready:
        row["candidate_mutant_sha256"] = sha(changed)
        row["primary_causal_review"] = {"status": "SOURCE_PROPOSAL_CURRENT_ORIGINAL_SELECTOR_VALIDITY_ONLY", "expected_behavior": expected_causes[old["id"]], "references": refs, "classification_limit": "No forecast guarantees strict kill. Original named call exceptions, grouped/collection drift or import errors remain raw separate outcomes; root must review actual baseline and failure cause. No policy broadening."}
    else:
        if old["id"] == "K0-10":
            current = '            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),'
            assert current in text and '            usd_settled=True,' in text
            row["stage_review"] = {"proposal": "REQUIRES_ROOT_CONFIRMED_SUPERSESSION_BY_KR1", "plan": authority(kr_plan_path), "specific_KR1_requirement": required_rule, "current_rule_fragment": text[text.index('            label="a Kraken perpetual",'):text.index('            label="a Kraken perpetual",') + 370], "missing_original_test": missing, "limit": "KR0's UNKNOWN-only placeholder was explicitly promoted by KR1. Do not demote supported current rule or invent an alternative fault under this id."}
        else:
            assert '"kraken_isolated_line"' in text
            row["stage_review"] = {"proposal": "REQUIRES_ROOT_CONFIRMED_SUPERSESSION_BY_KR1", "plan": authority(kr_plan_path), "specific_KR1_requirement": required_kernel, "current_allowed_kernel_lines": [line for line in text.splitlines() if '"kraken_isolated_line"' in line], "limit": "The formerly future kernel is now explicitly implemented/allowed by KR1; an already-legitimate identical pair or old absent-block insertion cannot be a genuine new guard escape. No arbitrary replacement kernel invented."}
    rows.append(row)
    map_proofs.append({"id": row["id"], "status": row["status"], "current_source_sha256": row["base_sha256"], "anchor_count": count, "scope": scope, "candidate_mutant_sha256": row.get("candidate_mutant_sha256"), "original_selector_count": len(old["tests"]), "resolved_selector_count": len(refs), "missing_selectors": missing})

pack = {"schema": "h4-pack-v1", "pack_id": "kr0-original-review20-current-cef-proposal", "source_head": manifest["head"], "source_manifest_sha256": sha(manifest_raw), "source_archive_sha256": manifest["archive_sha256"], "status": "SOURCE_PROPOSAL_ROOT_REVIEW_AND_RELEASE_PENDING_NO_EXECUTION", "mutations": rows}
(OUT / "catalogue.json").write_bytes(encoded(pack))
(OUT / "originals-preserved.json").write_bytes(encoded({"initial10": authority(LEGACY / "mutations.json"), "review20": authority(LEGACY / "mutations-r2.json"), "first10_ids_and_original_selectors_exact_initial10": True, "initial10_rows": initial, "retained_review_revision_delta": revision_delta, "runner": authority(LEGACY / "run_mutations.py"), "rows": originals, "historical_runner_limit": "Old runner accepted any nonzero failure/error and used optional Windows subsets, so its labels do not establish current native H4 acceptance. No old campaign rerun or credit donation."}))
(OUT / "native-oracle-source-references.json").write_bytes(encoded({"status": "STATIC_ORIGINAL_SELECTOR_REFERENCES_NOT_NATIVE_COLLECTION", "references": oracle_refs}))
review = {"status": "FROZEN_KR0_SOURCE_PROPOSAL_18_EXACT_2_LATER_STAGE_REVIEW_HOLDS", "source_manifest": authority(ARCHIVE / "manifest.json"), "source_head": manifest["head"], "catalogue": authority(OUT / "catalogue.json"), "originals": authority(OUT / "originals-preserved.json"), "oracle_source_references": authority(OUT / "native-oracle-source-references.json"), "plan10": [r["id"] for r in rows[:10]], "retained_review10": [r["id"] for r in rows[10:]], "ready_exact": [r["id"] for r in rows if r["status"] == "READY"], "blocked_stage_review": [r["id"] for r in rows if r["status"] == "BLOCKED"], "mapping_proofs": map_proofs, "every_current_candidate_compiles_without_execution": True, "originals_and_all_native_selectors_retained": True, "two_holds_not_silently_waived_or_counted": True, "project_or_harness_imports": 0, "tests_mutants_Docker_process_polls": 0, "source_Git_shared_docs_edits": 0, "runtime_runs": 0, "H4_credit": 0, "phase_acceptance": False, "required_next": "Independent source/causal eligibility review of exact18 and explicit root disposition for two KR1-stage placeholders, full-payload dedup against current accepted registry, then root frozen native baseline/mutant/restore controls. No unreviewed source variants or original selector rewrites."}
(OUT / "review.json").write_bytes(encoded(review))
print(json.dumps({"status": review["status"], "catalogue_sha256": sha((OUT / "catalogue.json").read_bytes()), "review_sha256": sha((OUT / "review.json").read_bytes()), "counts": dict(Counter(r["status"] for r in rows)), "oracle_references": len(oracle_refs)}))
