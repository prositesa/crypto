"""Bounded read-only R11 normalization, syntax checks only, no harness/project imports."""

import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024"
HERE = BASE / "h4-execution/packs/r11-reviewed"
INPUT = BASE / "h4-execution/packs/root-legacy/R11-static-catalogue.json"
LEGACY = ROOT / ".cache/p4-impl/R11/mutations.json"
EXCLUDED = ROOT / ".cache/p4-impl/R11/excluded.json"
ACCEPTANCE = ROOT / ".cache/p4-impl/R11/acceptance.json"
ARCHIVE = BASE / "linux-archives/P4-RESIDUAL-CLOSURE"
SOURCE = ARCHIVE / "source"

REVIEWED = {
    "C2-M11": "An actual duplicate fill answer is mutated through returned Fraction/binding graphs; a subsequent owned repository snapshot must remain identical and filled units1/4. Direct state equality proves detachment.",
    "C2-M12": "The dispatch-specific input/answer graph is mutated after publication; stored snapshot and possible-send client/event identity must remain unchanged. Existing _fact validation remains exercised by the edit.",
    "C2-M13": "The terminal-specific supplied and returned event graphs are mutated after publication; repository snapshot/event identity and exact1/4 units must remain unchanged.",
    "C2-M14": "A real quantity contradiction publishes a blocking exact fault; mutating returned original/retry fault witnesses must not alter stored Fraction2 or client identity. Future revoke stays refused.",
    "C2-M15": "Injected cross-book commit wins between lifecycle preparation/publication; stale answer must name the winning current stamp, not pre-race stamp; retry against it succeeds.",
    "C2-M16": "An already tombstoned revoke retry explicitly supplies bool/negative time under pytest.raises with strict-integer/bounds message, isolating validation before the early duplicate answer.",
    "C2-M17": "After genuine expired/revoked tombstone releases cash, a late dispatch revives UNKNOWN and restores exactly the original whole cash hold and exposure; exact blocking lifecycle fault and retry stamps persist.",
    "C2-M18": "The unknown-specific supplied and returned graph is mutated after publication; repository snapshot/binding/event identity and absent units must remain unchanged.",
    "C2-M19": "Exact retries of real contradictory quantity or late dispatch remain duplicates with unchanged stamps and the original blocking fault; they must never return a fault-free send signal.",
    "C2-M20": "After revoke, late DISPATCH/FILL revives full UNKNOWN commitment; a further revoke must raise never-dispatched-RESERVED, retain full quantity/margin and keep the blocking conflict.",
    "C2-M21": "Returned faulted/retry event graphs are both deliberately mutated; repository conflict witness remains exact and immutable, so aliasing retry faults triggers the direct snapshot/value assertions.",
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(path, value):
    with path.open("xb") as handle:
        handle.write((json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def scopes(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + "." + child.name if prefix else child.name
            yield name, child
        yield from scopes(child, name)


def span(text, node):
    lines = text.splitlines(keepends=True)
    first = min([node.lineno, *(item.lineno for item in getattr(node, "decorator_list", ()))])
    return sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno]))


def static_edit(raw, application):
    text = raw.decode("utf-8")
    candidates = list(scopes(ast.parse(text)))
    first, end = 0, len(text)
    chosen = application["scope"]
    if chosen is not None:
        found = [node for name, node in candidates if name == chosen]
        if len(found) != 1:
            return {"status": "BLOCKED", "reason": "Original qualified scope does not resolve uniquely", "anchor_count": None}
        first, end = span(text, found[0])
    piece = text[first:end]
    count = piece.count(application["old"])
    if count != 1:
        return {"status": "BLOCKED", "reason": "Current exact original scoped anchor occurs " + str(count) + " times; no replacement invented", "anchor_count": count}
    if chosen is None:
        # Qualify only an already unique original edit. Never use scope inference
        # to guess which occurrence a stale/nonunique original table meant.
        names = Counter(name for name, _ in candidates)
        containing = []
        for name, node in candidates:
            start, stop = span(text, node)
            if names[name] == 1 and text[start:stop].count(application["old"]) == 1:
                containing.append((stop - start, name, start, stop))
        if containing:
            _, chosen, first, end = min(containing)
            piece = text[first:end]
    changed = (text[:first] + piece.replace(application["old"], application["new"], 1) + text[end:]).encode("utf-8")
    if changed == raw:
        return {"status": "BLOCKED", "reason": "Original edit is a no-op", "anchor_count": count}
    try:
        ast.parse(changed)
        compile(changed, "<static R11 mutant syntax only>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, TypeError) as error:
        return {"status": "BLOCKED", "reason": "Original exact mutation does not compile: " + repr(error), "anchor_count": count}
    return {"status": "EXACT_STATIC_EDIT_VALID_NOT_EXECUTED", "scope": chosen, "anchor_count": count, "mutant_sha256": sha(changed)}


def primary_ref(selector, manifest):
    path, name = selector.split("::", 1)
    name = name.split("[", 1)[0]
    raw = (SOURCE / path).read_bytes()
    assert sha(raw) == manifest["files"][path]
    text = raw.decode("utf-8")
    found = [node for qualified, node in scopes(ast.parse(text)) if qualified == name]
    assert len(found) == 1
    node = found[0]
    first, end = span(text, node)
    assertions = [ast.get_source_segment(text, item) for item in ast.walk(node) if isinstance(item, ast.Assert)]
    raises = [ast.get_source_segment(text, item) for item in ast.walk(node) if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == "raises"]
    assert assertions or raises
    return {"selector": selector, "path": path, "file_sha256": sha(raw), "first_line": node.lineno, "last_line": node.end_lineno, "definition_ast_sha256": sha(ast.dump(node, include_attributes=False).encode()), "definition_source_sha256": sha(text[first:end].encode()), "assertions": assertions, "pytest_raises": raises}


def main():
    raw_inputs = {str(path): path.read_bytes() for path in (INPUT, LEGACY, EXCLUDED, ACCEPTANCE, ARCHIVE / "manifest.json")}
    original, legacy, exclusions = [json.loads(raw_inputs[str(path)]) for path in (INPUT, LEGACY, EXCLUDED)]
    manifest = json.loads(raw_inputs[str(ARCHIVE / "manifest.json")])
    assert len(original["mutations"]) == len(legacy) == 468 and len(exclusions) == 41
    assert manifest["head"] == "0431127aa1b6b7889d03898bb63f9b39ac77c50a" and len(manifest["files"]) == 1257
    by_id = {row["id"]: (index, row) for index, row in enumerate(legacy)}
    assert len(by_id) == 468 and not ({row[0] for row in exclusions} & set(by_id))
    rows, static_problems, pins, references = [], [], {}, {}
    for index, before in enumerate(original["mutations"]):
        row = copy.deepcopy(before)
        ident = before["origin"].split(":", 1)[1]
        legacy_index, historical = by_id[ident]
        assert row["path"] == historical["path"]
        row["origin"] = {"task": "R11", "id": ident, "catalogue": str(LEGACY), "sha256": sha(raw_inputs[str(LEGACY)]), "row_index": legacy_index}
        row["root_static_mapping_preserved"] = {"catalogue": str(INPUT), "sha256": sha(raw_inputs[str(INPUT)]), "row_index": index, "origin": before["origin"], "status": before["status"], "disposition": before["disposition"], "application": before["application"]}
        row["primary_nodes"] = row.pop("namedprimary_nodes")
        row["expected_assertion"] = {"any_message_contains": []}
        name = row["path"]
        if name not in manifest["files"]:
            proof = {"status": "BLOCKED", "reason": "Target file absent from final manifest"}
        else:
            raw = (SOURCE / name).read_bytes()
            assert sha(raw) == manifest["files"][name]
            pins[name] = sha(raw)
            row["base_sha256"] = manifest["files"][name]
            proof = static_edit(raw, row["application"])
        row["current_static_edit_review"] = proof
        if proof["status"] != "BLOCKED":
            row["application"]["scope"] = proof["scope"]
            row["candidate_mutant_sha256"] = proof["mutant_sha256"]
        row["static_anchor_matches"] = proof.get("anchor_count")
        row["fresh_execution_credit"] = 0
        row["legacy_status"] = "Historical R11 acceptance468/468 at d7309f26; not fresh H4 execution or a current-source baseline"
        if proof["status"] == "BLOCKED":
            row["status"] = "BLOCKED"
            row["disposition"] = proof["reason"] + "; current primary/semantic review remains pending; no kill credit"
            static_problems.append({"id": row["id"], **proof})
        elif ident in REVIEWED:
            row["status"] = "READY"
            row["disposition"] = "Bounded C2 current-source oracle review completed; eligibility only. Fresh native green baseline and actual named primary assertion/source-origin/exact-restore evidence plus independent causal review remain required."
        else:
            row["status"] = "BLOCKED"
            row["disposition"] = "Exact static edit exists, but this bounded first pass has NOT manually reviewed this row's actual named primary oracle/current semantic applicability. Historical kill and anchor existence give no READY/fresh credit."
        row["primary_causal_review"] = {"status": "READ_ONLY_MANUAL_SOURCE_REVIEW" if ident in REVIEWED else "PENDING_NOT_REVIEWED", "expected_behavior": REVIEWED.get(ident), "references": [], "assertion_policy": "Only actual designated call AssertionError or DID NOT RAISE, green same-source/settings baseline, zero errors, exact source origins/restores and independent causal review can qualify. Empty markers do not accept arbitrary failure."}
        if ident in REVIEWED:
            for selector in row["primary_nodes"]:
                if selector not in references:
                    references[selector] = primary_ref(selector, manifest)
                row["primary_causal_review"]["references"].append(references[selector])
        rows.append(row)
    for index, (ident, reason, source_table) in enumerate(exclusions):
        rows.append({"id": f"H4-R11-EXCLUDED-{index:02d}-{ident}", "origin": {"task": "R11 historical exclusion witness", "id": ident, "catalogue": str(EXCLUDED), "sha256": sha(raw_inputs[str(EXCLUDED)]), "row_index": index}, "description": "Preserved historical excluded input " + ident, "requirement": "R11 historical exclusion must be explicitly reconciled with final H4 source/amendments, not resurrected or silently waived", "status": "BLOCKED", "disposition": "Historical exclusion reason: " + reason + ". Current applicability/source payload/exact oracle remains unreviewed in this bounded pass; no execution or kill credit.", "metadata_only_exclusion_witness": True, "historical_source_catalogue_reference": source_table, "historical_raw_record": exclusions[index], "tests": [], "primary_nodes": [], "expected_assertion": {"any_message_contains": []}, "fresh_execution_credit": 0})
    assert len(rows) == 509 and len({row["id"] for row in rows}) == 509
    for ref in references.values():
        pins[ref["path"]] = ref["file_sha256"]
    assert all(path.read_bytes() == raw for path, raw in ((Path(name), raw) for name, raw in raw_inputs.items()))
    assert all(sha((SOURCE / name).read_bytes()) == pin for name, pin in pins.items())
    pack = {"schema": "h4-pack-v1", "pack_id": "r11-reviewed-first-pass", "source_head": manifest["head"], "source_manifest_sha256": sha(raw_inputs[str(ARCHIVE / "manifest.json")]), "source_archive_sha256": manifest["archive_sha256"], "source_file_count": 1257, "status": "BOUNDED_STATIC_FIRST_PASS_NOT_COMPLETE_NOT_EXECUTED", "original_task_mutation_rows": 468, "additional_historical_exclusion_metadata_witnesses": 41, "mutations": rows, "fresh_kill_credit": 0, "acceptance_complete": False}
    dump(HERE / "catalogue.json", pack)
    counts = dict(Counter(row["status"] for row in rows))
    report = {"schema": "h4-r11-bounded-static-review-v1", "status": "BOUNDED_FIRST_PASS_EXPLICIT_REMAINING_DEBT_NATIVE_PENDING", "source_head": manifest["head"], "source_files": 1257, "catalogue_sha256": sha((HERE / "catalogue.json").read_bytes()), "original468_rows_preserved": True, "historical41_exclusions_preserved_as_blocked_metadata_witnesses": True, "total_inventory_rows_not_fresh_mutant_count": 509, "statuses": counts, "manual_current_oracle_rows": sorted(REVIEWED), "actual_primary_selectors_read": len(references), "static_anchor_or_compile_problems": static_problems, "selected_source_test_pins": pins, "original_inputs_sha256": {name: sha(raw) for name, raw in raw_inputs.items()}, "original_inputs_and_current_pins_unchanged": True, "project_imports": 0, "tests_started": 0, "mutant_executions": 0, "Docker_calls": 0, "fresh_kill_credit": 0, "baseline_green_claim": False, "acceptance_complete": False, "next_steps": ["Manually review the actual current named oracles and semantic applicability for the remaining457 original rows before READY eligibility", "Investigate each retained static anchor/compile problem with explicit evidence; no invented replacement in this pass", "Resolve all41 historical exclusion source payloads/current amendment applicability individually; none are newly accepted or waived", "After root release only, require fresh same-source native baselines, actual primary assertion classification, full source origins and byte-exact restore; preserve every raw result"]}
    dump(HERE / "review.json", report)
    print(json.dumps({"catalogue_sha256": report["catalogue_sha256"], "review_sha256": sha((HERE / "review.json").read_bytes()), "inventory_rows": 509, "statuses": counts, "static_problems": len(static_problems), "manual_primary_selectors": len(references)}))


if __name__ == "__main__":
    main()
