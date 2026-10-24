"""Normalize saved R9 payloads and witness metadata; no project code is imported/executed."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
R9 = ROOT / ".cache/p4-impl/R9"
ASSEMBLY = ROOT / ".cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE"
SOURCE = ASSEMBLY / "source"
TABLE = R9 / "mutation-catalogue-linux.json"
STATIC = HERE.parent / "root-legacy/R9-static-catalogue.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, data):
    (HERE / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


def scopes(tree, prefix=""):
    found = {}
    for node in getattr(tree, "body", []):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            if not isinstance(node, ast.ClassDef):
                found[name] = node
            found.update(scopes(node, name + "."))
    return found


def main():
    static_before = sha(STATIC)
    manifest_bytes = (ASSEMBLY / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    assert manifest["head"] == "0431127aa1b6b7889d03898bb63f9b39ac77c50a"
    assert hashlib.sha256(manifest_bytes).hexdigest() == "efd6797be804bd34b48c1dc3e067d61d723ac0d56acfd7f2e7fcdff0d914ac12"
    assert len(manifest["files"]) == 1257
    originals = json.loads(TABLE.read_bytes())["mutants"]
    analysis = json.loads((HERE / "initial-analysis.json").read_bytes())
    result_path = R9 / "linux-mutations/run-0002/results.json"
    historical = {x["id"]: x for x in json.loads(result_path.read_bytes())["results"]}
    acceptance = json.loads((R9 / "acceptance-review.json").read_bytes())
    eq_ids = set(acceptance["equivalent_ids"])
    eq_proofs = {}
    for filename in ["mutation-equivalences.json", "guard-mutation-equivalences.json"]:
        path = R9 / filename
        for entry in json.loads(path.read_bytes())["entries"]:
            eq_proofs[entry["id"]] = {"file": str(path), "sha256": sha(path), "proof": entry}
    old_manifest = json.loads((R9 / "linux-mutations/run-0002/manifest.json").read_bytes())["copied_inputs_sha256"]
    current = {}

    def parsed(relative):
        if relative not in current:
            path = SOURCE / relative
            assert sha(path) == manifest["files"][relative]
            text = path.read_text()
            current[relative] = text, scopes(ast.parse(text))
        return current[relative]

    def body(relative, scope):
        text, functions = parsed(relative)
        node = functions[scope]
        return "".join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno]), node

    def line_patch(relative, scope, old_trimmed, new_trimmed, reason):
        text, node = body(relative, scope)
        matches = [line for line in text.splitlines(keepends=True) if line.strip() == old_trimmed]
        assert len(matches) == 1, (scope, old_trimmed, len(matches))
        old = matches[0]
        indent = old[:len(old) - len(old.lstrip())]
        return {"scope": scope, "old": old, "new": indent + new_trimmed + "\n", "method": "explicit_semantic_remap", "reason": reason}

    def require_patch(relative, scope, called, reason):
        text, functions = parsed(relative)
        function = functions[scope]
        candidates = [n for n in function.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == "_require" and n.value.args and isinstance(n.value.args[0], ast.Call) and isinstance(n.value.args[0].func, ast.Name) and n.value.args[0].func.id == called]
        assert len(candidates) == 1
        node = candidates[0]
        old = "".join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
        indent = old[:len(old) - len(old.lstrip())]
        return {"scope": scope, "old": old, "new": indent + "_require(True)\n", "method": "explicit_semantic_remap", "reason": reason}

    overrides = {}
    evaluate = "src/trader_domain/risk_evaluate.py"
    book = "src/trader_domain/risk_book.py"
    overrides["R9-M01-cvar"] = {"scope": "_EntryCase._caps", "old": "if cvar < quantity:", "new": "if False:", "method": "explicit_qualified_scope", "reason": "The original venue CVaR comparison now also occurs in the newly added aggregate helper. Mutate ONLY original venue _caps, leaving _aggregate_capped and its independent aggregate cap unchanged."}
    overrides["R9-M02-014"] = {"scope": "_worst_entry_price", "old": "TickRounding.DOWN if sign > 0 else TickRounding.UP", "new": "TickRounding.DOWN if sign >= 0 else TickRounding.UP", "method": "explicit_semantic_remap", "reason": "The exact worst MARKET entry/tick computation moved out of _instrument_context into _worst_entry_price. Its sign argument comes from the same _sign (+1/-1) public path; historical equivalent disposition retained, no kill credit."}
    for identifier, operand in [("R9-M02-027", "intent.created_utc_ns"), ("R9-M02-028", "self.inputs.now_utc_ns")]:
        old = "                and " + operand + "\n                < authority.valid_until_utc_ns - self.policy.authority_margin_ns\n"
        overrides[identifier] = {"scope": "_EntryCase._guard_inputs", "old": old, "new": old.replace("\n                < ", "\n                <= "), "method": "explicit_operand_context", "reason": "Disambiguate the two identical deadline comparison lines by their complete preceding operand. Created-time027 remains historical equivalent; actual-now028 preserves the one-nanosecond strict deadline defect."}
    for identifier, old, new in [
        ("R9-M02-050", "if count <= 0:", "if count < 0:"),
        ("R9-M02-051", "while low < high:", "while low <= high:"),
        ("R9-M02-052", "if low <= 0:", "if low < 0:"),
        ("R9-M02-053", "if low < count:", "if low <= count:"),
    ]:
        overrides[identifier] = line_patch(evaluate, "_EntryCase._sized_at", old, new, "The per-leverage integer interval search moved unchanged in purpose from search's loop into _sized_at; return/sentinel feeds the same outer leverage choice. Preserve the exact original comparison operand/direction, not an unrelated comparison in outer search.")
    overrides["R9-M02-060"] = line_patch(evaluate, "_EntryCase._management_size", "if capped.quantity < held.quantity:", "if capped.quantity <= held.quantity:", "Old require(upper>=held) is now if(capped.quantity<held):refuse. The original >= to > defect maps to refusal < to <=, preserving the exact equality refusal boundary; the new aggregate floor check is left unchanged.")
    for identifier, scope in [("R9-M02-071", "_room"), ("R9-M02-076", "_net_room")]:
        text, _ = body(book, scope)
        old = next(line for line in text.splitlines(keepends=True) if "count = math.floor(room / per_unit" in line)
        overrides[identifier] = {"scope": scope, "old": old, "new": old.replace("if room > 0", "if room >= 0"), "method": "explicit_semantic_remap", "reason": "H2 retained the same room zero boundary but introduced per_unit (optional exact raw use). Historical equivalence is retained separately; current proof needs denominator-domain review, so this row is BLOCKED rather than automatically recredited/equated."}
    overrides["R9-M03-entry"] = require_patch(evaluate, "_EntryCase.answer", "verify", "The exact independent approval gate now calls local verify, selected from ordinary/minimum verifier and including aggregate originals. Remove the current final gate, not old source. The designated ordinary entry witness has minimum_query=False; no old producer implementation is donated.")
    overrides["R9-M03-management"] = require_patch(evaluate, "_EntryCase._protection_answer", "verify_approval", "Same final independent management approval gate, now with the aggregate-originals keyword; removing that gate preserves the historical bypass defect and all current producer logic.")
    fence_text, fence = body(evaluate, "_EntryCase._fences")
    source_text, _ = parsed(evaluate)
    statements = fence.body
    if isinstance(statements[0], ast.Expr) and isinstance(statements[0].value, ast.Constant) and isinstance(statements[0].value.value, str):
        statements = statements[1:]
    old_fence = "".join(source_text.splitlines(keepends=True)[statements[0].lineno - 1:fence.end_lineno])
    overrides["R9-M97"] = {"scope": "_EntryCase._fences", "old": old_fence, "new": "        return None\n", "method": "explicit_current_body_bypass", "reason": "Original mutant removes the complete engine-fence implementation. Replace ONLY the current _fences body with return None, deliberately bypassing the same entire current fence boundary including its later native additions. Never overwrite a new function with the historical producer implementation."}
    anchor = "        self.stop = stop_toward_entry(self.raw_stop, side=self.side, tick=spec.tick)\n"
    overrides["R9-management-raw-stop"] = {"scope": "_EntryCase._instrument_context", "old": anchor, "new": anchor + "        if self.management:\n            self.raw_stop = self.stop\n", "method": "explicit_insertion_context", "reason": "Insert the historical management raw-declaration overwrite immediately after the same current stop attachment. Preserve the rest of current context/freshness/public-bracket/native authority logic."}

    # M031 delegates its assertions to a same-module helper. Preserve that actual old node,
    # rather than inventing a new test or overlooking a real helper-based assertion.
    target = next(x for x in analysis if x["id"] == "R9-M02-031")
    failure = historical[target["id"]]["failure_details"][0]
    module, name = failure["case"]
    relative = module.replace(".", "/") + ".py"
    text, functions = parsed(relative)
    function = functions[name.split("[", 1)[0]]
    helper = functions["_assert_quantity"]
    target["witness_candidates"] = [{"historical_selector": relative + "::" + name, "current_function_selector": relative + "::" + name.split("[", 1)[0], "current_test_sha256": sha(SOURCE / relative), "function_lines": [function.lineno, function.end_lineno], "current_assertions": [], "current_raises": [], "helper_assertions": [{"line": n.lineno, "source": ast.unparse(n)} for n in ast.walk(helper) if isinstance(n, ast.Assert)], "helper_scope": "_assert_quantity", "historical_message": failure["message"], "historical_failure_details_index": 0}]

    rows = []
    mapping = []
    test_pins = {}
    for original, reviewed in zip(originals, analysis, strict=True):
        assert original["id"] == reviewed["id"]
        identifier = original["id"]
        options = reviewed["anchor_options"]
        option = overrides.get(identifier) or (options[0] if len(options) == 1 else None)
        failures = []
        if option is None:
            failures.append("No unique exact qualified scope or proven semantic remap")
        witness = reviewed["witness_candidates"][0] if reviewed["witness_candidates"] else None
        if witness is None and identifier not in eq_ids:
            failures.append("No current named assertion witness identified")
        payload = {"kind": "scoped_replace", "scope": option["scope"] if option else None, "old": option["old"] if option else original["old"], "new": option["new"] if option else original["new"], "expected_matches": 1}
        source, functions = parsed(original["path"])
        candidate_sha = None
        scope_sha = None
        if option:
            scoped, node = body(original["path"], option["scope"])
            assert scoped.count(payload["old"]) == 1, identifier
            replacement = scoped.replace(payload["old"], payload["new"], 1)
            lines = source.splitlines(keepends=True)
            hypothetical = "".join(lines[:node.lineno - 1]) + replacement + "".join(lines[node.end_lineno:])
            ast.parse(hypothetical)
            candidate_sha = hashlib.sha256(hypothetical.encode()).hexdigest()
            scope_sha = hashlib.sha256(scoped.encode()).hexdigest()
        current_equivalence_block = identifier in {"R9-M02-071", "R9-M02-076"}
        status = "BLOCKED" if failures or current_equivalence_block else "EQUIVALENT" if identifier in eq_ids else "READY"
        primary = []
        if witness and identifier not in eq_ids:
            relative = witness["current_function_selector"].split("::")[0]
            test_pins[relative] = sha(SOURCE / relative)
            exact_old_module = old_manifest.get(relative) == test_pins[relative]
            # Old parameter IDs are used only where the entire module is byte-exact.
            # Otherwise use its existing named function and retain the old exact case as rationale.
            selected = witness["historical_selector"] if exact_old_module else witness["current_function_selector"]
            primary = [selected]
            witness["selected_primary"] = selected
            witness["module_byte_exact_to_accepted_old_run"] = exact_old_module
            witness["selection_is_not_a_fresh_kill"] = True
        marker = ["quantity search revisited a converged interval"] if identifier == "R9-M02-051" else ["binding_constraint"] if identifier == "R9-M02-031" else []
        row = {
            "id": "H4-R9-" + identifier,
            "origin": {"task": "R9", "id": identifier, "catalogue": str(TABLE), "sha256": sha(TABLE), "row_index": reviewed["row_index"]},
            "description": original["description"], "requirement": original["requirement"], "path": original["path"],
            "base_sha256": sha(SOURCE / original["path"]), "application": payload,
            "tests": primary, "primary_nodes": primary, "target_kind": "python_module", "status": status,
            "disposition": "Current equivalence denominator proof needs explicit H2 exact/per_unit domain review; preserve historical equivalent, zero kill credit." if current_equivalence_block else "; ".join(failures) if failures else "Reviewed historical valid-domain equivalence; zero execution/kill credit, current preconditions referenced." if identifier in eq_ids else "Exact current scoped application + actual historical failure selector and current causal assertion witness; fresh same-source baseline, execution, failure-cause review and restoration remain mandatory.",
            "expected_assertion": {"any_message_contains": marker},
            "normalization": {"method": option["method"] if option else "UNRESOLVED", "reason": option.get("reason", "Original byte-exact function/line delta inside the uniquely qualified current function; no financial formula is transplanted from old source.") if option else "BLOCKED", "scope_sha256": scope_sha, "syntax": "AST_PARSED_IN_MEMORY_ONLY" if option else "NOT_APPLIED", "hypothetical_mutant_sha256": candidate_sha},
            "historical_disposition": {"accepted_source": acceptance["source_checkpoint"], "accepted_result_status": historical[identifier]["status"], "accepted_semantic_disposition": "EQUIVALENT_ON_VALID_INPUT_DOMAIN" if identifier in eq_ids else "KILLED_CAUSAL_OLD_RUN_ONLY", "accepted_result": str(result_path), "accepted_result_sha256": sha(result_path), "accepted_result_row_index": reviewed["row_index"], "proof": eq_proofs.get(identifier), "fresh_credit": 0},
            "witness_review": witness,
            "historical_targets_preserved_as_reference": original["tests"],
            "fresh_execution_credit": 0,
        }
        rows.append(row)
        mapping.append({"id": identifier, "status": status, "scope": payload["scope"], "method": row["normalization"]["method"], "primary_nodes": primary, "historic_equivalent": identifier in eq_ids})
    assert len(rows) == 142 and len({x["origin"]["id"] for x in rows}) == 142
    catalogue = {"schema": "h4-pack-v1", "pack_id": "r9-reviewed", "source_head": manifest["head"], "source_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(), "source_archive_sha256": manifest["archive_sha256"], "source_file_count": 1257, "mutations": rows, "pre_execution_only": True, "actual_new_kills": 0, "historical_equivalent_ids": sorted(eq_ids), "old_results_are_selector_rationale_only": True}
    save("catalogue.json", catalogue)
    save("mapping-summary.json", mapping)
    save("current-test-pins.json", test_pins)
    original_copy = HERE / "original-catalogue.json"
    if original_copy.exists():
        assert original_copy.read_bytes() == TABLE.read_bytes()
    else:
        original_copy.write_bytes(TABLE.read_bytes())
    assert sha(STATIC) == static_before
    counts = {status: sum(x["status"] == status for x in rows) for status in ["READY", "BLOCKED", "EQUIVALENT"]}
    save("receipt.json", {"status": "CACHE_ONLY_R9_MAPPING_FOR_REVIEW_NOT_EXECUTED", "catalogue_sha256": sha(HERE / "catalogue.json"), "source_head": manifest["head"], "source_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(), "counts": counts, "original_rows": 142, "historical_equivalents_preserved": 12, "root_legacy_untouched_sha256": static_before, "original_catalogue_sha256": sha(TABLE), "accepted_results_sha256": sha(result_path), "old_M035_gap_preserved": acceptance["native_m035_gap"], "actual_project_imports": 0, "actual_tests": 0, "actual_mutants": 0, "new_kill_credit": 0, "note": "READY means current application and named witness reviewed statically; it never imports old kills. BLOCKED rows retain original payload/disposition and require parent review. No root-legacy/source/Git/HANDOFF change."})
    print(json.dumps({"counts": counts, "catalogue_sha256": sha(HERE / "catalogue.json"), "receipt_sha256": sha(HERE / "receipt.json"), "root_legacy_unchanged": sha(STATIC) == static_before, "execution": 0}))


if __name__ == "__main__":
    main()
