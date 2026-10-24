"""Read saved completed native children only; no imports/tests/subprocess launch."""
import ast
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

PACK = Path(__file__).resolve().parent
H4 = PACK.parent.parent
PROJECT = H4.parents[2]
RUN = H4 / "runs/R11-V5-170-CEF"
ARCHIVE = PROJECT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def match(node, expected):
    return node == expected or node.startswith(expected + "[")


def xml_data(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    return {"cases": len(cases), "failures": sum(len(c.findall("failure")) for c in cases), "errors": max(sum(len(c.findall("error")) for c in cases), sum(int(s.get("errors", 0)) for s in root.iter("testsuite"))), "skips": sum(len(c.findall("skipped")) for c in cases), "failed_identities": [c.get("classname") + "::" + c.get("name") for c in cases if c.find("failure") is not None]}


def xml_identity(node):
    parts = node.split("::")
    return parts[0].removesuffix(".py").replace("/", ".") + ("." + ".".join(parts[1:-1]) if len(parts) > 2 else "") + "::" + parts[-1]


def scopes(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + "." + child.name if prefix else child.name
            yield name, child
        yield from scopes(child, name)


def mutant_hash(row):
    raw = (ARCHIVE / "source" / row["path"]).read_bytes()
    assert digest(raw) == row["base_sha256"]
    text = raw.decode("utf-8")
    app = row["application"]
    first, end = 0, len(text)
    if app["scope"] is not None:
        found = [n for name, n in scopes(ast.parse(raw)) if name == app["scope"]]
        assert len(found) == 1
        node = found[0]
        lines = text.splitlines(keepends=True)
        start_line = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        first, end = sum(map(len, lines[:start_line - 1])), sum(map(len, lines[:node.end_lineno]))
    piece = text[first:end]
    assert piece.count(app["old"]) == app["expected_matches"] == 1
    return digest((text[:first] + piece.replace(app["old"], app["new"], 1) + text[end:]).encode("utf-8"))


def audit():
    terminal_path = H4 / "launchers/R11-V5-170-CEF-result.json"
    if not terminal_path.exists():
        raise SystemExit("Await root terminal notification/artifacts; preserved147-row review is unchanged.")
    prior_raw = (PACK / "handoff-incremental-review.json").read_bytes()
    assert digest(prior_raw) == "5a22eacd5ef028eafb175391f198a8e1a6c5cfd8c08dc86105b3a9a299a9e71c"
    prior = json.loads(prior_raw)
    assert prior["completed_child_rows_audited"] == 147 and prior["baseline_groups_audited"] == 120
    raw_result = (RUN / "results.json").read_bytes()
    result = json.loads(raw_result)
    cat_raw = (PACK / "catalogue.json").read_bytes()
    dedup_raw = (PACK / "dedup.json").read_bytes()
    cat, dedup = json.loads(cat_raw), json.loads(dedup_raw)
    manifest = load(ARCHIVE / "manifest.json")
    inv = manifest["files"]
    request = load(RUN / "host-request.json")
    bundle_dir = H4 / "bundles/R11-V5-170-CEF"
    bundle = load(bundle_dir / "bundle.json")
    assert digest(cat_raw) == result["catalogue_sha256"] == bundle["catalogue_sha256"] == "89725c6052556be5aeadf606af547eb50a572f70798fa62c6c89915840803aa2"
    assert digest(dedup_raw) == "c2538280b0225e62bf31e662cf1605f297c06ee4c3afcf1cbc90e0efa178ffd6"
    assert digest((bundle_dir / "bundle.json").read_bytes()) == result["bundle_sha256"] == request["bundle_sha256"]
    assert result["source_head"] == cat["source_head"] == manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
    assert digest((ARCHIVE / "manifest.json").read_bytes()) == cat["source_manifest_sha256"]
    assert len(inv) == 1257 and inv == result["private_postinstall_inventory"] == request["source_files_before"]
    assert result["native_runtime"]["python"].startswith("3.14.8") and result["native_runtime"]["platform"] == "linux" and result["native_runtime"]["machine"] == "x86_64"
    assert request["network"] == "none" and request["pull"] == "never"
    assert request["per_test_timeout"] <= 300 and request["pack_timeout"] <= 7200
    assert result["environment"]["HYPOTHESIS_PROFILE"] == "gate" and result["environment"]["PYTHONDONTWRITEBYTECODE"] == "1"
    assert all(row["exit"] == 0 and not row["unexpected_live_processes"] for row in result["preparation"])
    assert result["locks"] == {name: inv[name] for name in result["locks"]}
    for name, expected in bundle["harness_sha256"].items():
        assert digest((bundle_dir / name).read_bytes()) == expected
    profile = {"database_is_none": True, "deadline_is_none": True, "derandomize": True, "max_examples": 500, "name": "gate"}
    ready = {row["id"]: row for row in cat["mutations"] if row["status"] == "READY"}
    assert len(ready) == len(cat["mutations"]) == len(result["selected_ids"]) == 170
    assert set(ready) == set(result["selected_ids"]) and len(set(result["selected_ids"])) == 170
    # Reuse the frozen147 child reviews/120 baselines; only pin their retained raw bytes.
    pids = list(prior["fresh_child_pids"])
    baseline_rows = dict(prior["baselines"])
    row_reviews = list(prior["rows"])
    pins, refs_checked = dict(prior["raw_artifact_sha256"]), []
    executions = Counter(prior["execution_counts"])
    distinct = {node for base in baseline_rows.values() for node in base["nodes"]}
    prior_ids = {row["id"] for row in row_reviews}
    assert len(prior_ids) == 147
    for name, expected in pins.items():
        assert digest((H4 / name).read_bytes()) == expected, ("Previously reviewed raw bytes changed", name)
    assert set(baseline_rows) == set(result["baselines"])
    for key, base in result["baselines"].items():
        assert base["status"] == "BASELINE_PASS" and base["pid"] == baseline_rows[key]["pid"]
        assert base["proof"]["collected_nodeids"] == baseline_rows[key]["nodes"]
    for item in result["results"]:
        if item["id"] in prior_ids:
            before = next(row for row in row_reviews if row["id"] == item["id"])
            assert all(before[key] == item[key] for key in ("id", "status", "pid", "baseline", "path", "mutant_sha256"))
            assert before["all_failures"] == item["proof"]["failures"]

    def pinned(path):
        raw = path.read_bytes()
        pins[str(path.relative_to(H4))] = digest(raw)
        return raw

    def child(item, expected, target_sha):
        proof = json.loads(pinned(RUN / item["import_proof"]))
        gate = json.loads(pinned(RUN / item["gate_report"]))
        xml_path = RUN / item["junit_file"]
        pinned(xml_path)
        xml = xml_data(xml_path)
        req = json.loads(pinned(RUN / item["command"][2].split("/")[-1]))
        pinned(RUN / item["log"])
        assert proof == item["proof"] and gate == item["gate"]
        assert req["expected_private_inventory"] == expected
        assert proof["pid"] == item["pid"] and proof["cwd"] == "/work" and proof["executable"] == "/opt/venv/bin/python"
        assert proof["profile"] == profile and proof["hash_seed"] == "1" and proof["utf8_mode"] == 1
        assert proof["version"] == "3.14.8" and proof["platform"] == "linux" and proof["machine"] == "x86_64"
        assert not proof["ignore_environment"] and not item["unexpected_live_processes"]
        assert proof["configured"] and proof["finished"] and not proof["integrity_errors"]
        assert proof["bytecode_before_imports"] == proof["bytecode_after_tests"] == []
        assert proof["target_before"] == proof["target_after"] and proof["target_before"]["sha256"] == target_sha
        assert proof["source_target"] == req["target"] and proof["source_target"]["sha256"] == target_sha
        for group in (proof["module_origins_before"], proof["module_origins"]):
            for entry in group.values():
                if "namespace_paths" in entry:
                    assert entry["namespace_paths"] and all(path.startswith("/work/") for path in entry["namespace_paths"])
                else:
                    assert entry["path"].startswith("/work/") and entry["sha256"] == expected[entry["path"][6:]]
        nodes, failures = proof["collected_nodeids"], proof["failures"]
        assert nodes and len(nodes) == len(set(nodes)) == xml["cases"]
        assert xml["errors"] == xml["skips"] == 0 and gate["deselected"] == 0
        assert proof["pytest_exit"] == item["exit"] == gate["exit_status"]
        assert not any(gate["outcomes"].get(name, 0) for name in ("collect", "error", "skipped", "xfailed", "xpassed"))
        assert sorted(xml["failed_identities"]) == sorted(xml_identity(f["nodeid"]) for f in failures)
        assert xml["failures"] == len(failures) == gate["outcomes"].get("failed", 0)
        assert xml["cases"] - xml["failures"] == gate["outcomes"].get("passed", 0)
        pids.append(item["pid"])
        distinct.update(nodes)
        executions.update(cases=xml["cases"], passed=xml["cases"] - xml["failures"], failed=xml["failures"], errors=xml["errors"], skips=xml["skips"])
        return proof, xml, req

    for item in result["results"]:
        if item["id"] in prior_ids:
            continue
        row = ready[item["id"]]
        assert row["path"] == item["path"] and row["base_sha256"] == item["base_sha256"] == inv[item["path"]]
        assert mutant_hash(row) == row["candidate_mutant_sha256"] == item["mutant_sha256"]
        expected = {**inv, item["path"]: item["mutant_sha256"]}
        proof, xml, req = child(item, expected, item["mutant_sha256"])
        base = result["baselines"][item["baseline"]]
        assert base["proof"]["collected_nodeids"] == proof["collected_nodeids"]
        assert base["proof"]["effective_test_settings"] == proof["effective_test_settings"]
        assert base["proof"]["profile"] == proof["profile"]
        assert sorted(req["targets"]) == sorted(row["tests"]) == sorted(baseline_rows[item["baseline"]]["selectors"])
        failures = proof["failures"]
        causal = [f for f in failures if f["when"] == "call" and f["actual_assertion"] and any(match(f["nodeid"], primary) for primary in row["primary_nodes"])]
        strict = item["exit"] == 1 and bool(causal) and all(f["when"] == "call" and f["actual_assertion"] for f in failures)
        markers = row["expected_assertion"]["any_message_contains"]
        strict = strict and (not markers or any(marker in f["longrepr"] for marker in markers for f in causal))
        strict = strict and not any(token in f["longrepr"] for f in failures for token in ("ModuleNotFoundError", "ImportError:", "SyntaxError:", "INTERNALERROR", "Error collecting"))
        if item["status"] == "KILLED_CANDIDATE":
            assert strict, item["id"]
        recover_path = RUN / (item["import_proof"].removesuffix(".imports.json") + ".recovery.json")
        recovery = json.loads(pinned(recover_path))
        assert recovery["original_sha256"] == item["base_sha256"] and recovery["mutant_sha256"] == item["mutant_sha256"]
        assert recovery["restored"] and recovery["whole_inventory_restored"] and item["byte_exact_restored"] and item["whole_private_inventory_restored"]
        assert digest(pinned(RUN / recovery["backup"])) == item["base_sha256"]
        ref_proofs = []
        for ref in row.get("primary_causal_review", {}).get("references", []):
            ref_path = ref.get("path", ref["selector"].split("::")[0])
            raw = (ARCHIVE / "source" / ref_path).read_bytes()
            assert digest(raw) == ref["file_sha256"] == inv[ref_path]
            name = ref.get("qualified_name", ref["selector"].split("::")[-1].split("[")[0])
            found = [node for key, node in scopes(ast.parse(raw)) if key == name]
            expected_ast = ref.get("definition_ast_sha256", ref.get("function_ast_sha256"))
            assert len(found) == 1 and digest(ast.dump(found[0], include_attributes=False).encode()) == expected_ast
            ref_proofs.append({"selector": ref["selector"], "ast_sha256": expected_ast, "file_sha256": ref["file_sha256"]})
        refs_checked.extend(ref_proofs)
        row_reviews.append({"id": item["id"], "status": item["status"], "pid": item["pid"], "baseline": item["baseline"], "path": item["path"], "mutant_sha256": item["mutant_sha256"], "strict_primary_call_valid": bool(strict), "causal_primary_failures": causal, "all_failures": failures, "xml": xml, "current_named_oracle_ast_refs": ref_proofs, "expected_behavior_from_frozen_review": row.get("primary_causal_review", {}).get("expected_behavior"), "per_row_original_and_whole_private_restore": True, "raw_classification_unchanged": True})

    assert len(pids) == len(set(pids)), "Child PID reuse"
    by_id = {row["id"]: row for row in row_reviews}
    aliases = []
    for group in dedup["same_payload_alias_groups"]:
        actual = by_id.get(group["canonical"])
        for alias in group["aliases"]:
            failure_matches = [] if actual is None else [f for f in actual["all_failures"] if f["when"] == "call" and f["actual_assertion"] and any(match(f["nodeid"], primary) for primary in alias["primary_nodes"])]
            aliases.append({"canonical_trial": group["canonical"], "alias": alias["id"], "original_primaries": alias["primary_nodes"], "actual_named_child_failures": failure_matches, "witness_status": "PENDING_TRIAL" if actual is None else "DIRECT_NAMED_FAILURE_PROVEN" if failure_matches else "ALIAS_NO_ACTUAL_NAMED_FAILURE_HOLD", "extra_distinct_credit": 0})
    extensions = []
    for ext in dedup["new_named_witness_extensions_zero_extra_credit"]:
        actual = by_id.get(ext["id"])
        prior_records = []
        for label, old_id in ext["prior"]:
            old_path = H4 / "runs" / label / "results.json"
            old = load(old_path) if old_path.exists() else {}
            observed = next((r for r in old.get("results", []) if r["id"] == old_id), None)
            prior_records.append({"run": label, "id": old_id, "observed_status": None if observed is None else observed["status"], "mutation_execution_observed": observed is not None, "results_sha256": digest(old_path.read_bytes()) if old_path.exists() else None, "no_inferred_prior_acceptance": True})
        extensions.append({"id": ext["id"], "target_key": ext["target_key"], "prior_records": prior_records, "current_trial_status": None if actual is None else actual["status"], "new_primaries": ext["new_primary_witnesses"], "actual_new_named_failures": [] if actual is None else [f for f in actual["all_failures"] if f["when"] == "call" and f["actual_assertion"] and any(match(f["nodeid"], p) for p in ext["new_primary_witnesses"])], "extra_global_planned_fault_credit": 0, "counts_limit": "Four globally planned same-payload rows have new named witnesses; actual prior execution/acceptance is listed per raw run, never inferred from planning."})

    semantic_holds = []
    for row in row_reviews:
        if row["status"] != "INFRA":
            continue
        if row["id"] == "H4-R11-P415-STORE-INLOCK-CAS":
            failure = row["all_failures"]
            assert len(failure) == 1 and failure[0]["when"] == "call"
            assert not failure[0]["actual_assertion"] and failure[0]["exception_type"] == "AuditTapRefused"
            assert failure[0]["message"] == "the audit tap does not stand at the store's head"
            assert "src/trader/risk/memory_store.py:1906" in failure[0]["longrepr"]
            semantic_holds.append({"id": row["id"], "raw_status": "INFRA", "disposition": "EXACT_SEMANTIC_CALL_EXCEPTION_REVIEW_ZERO_STRICT_CREDIT", "exception_qualified_name": "trader.risk.memory_store.AuditTapRefused", "message": failure[0]["message"], "named_call": failure[0]["nodeid"], "native_trace": "commit_state_events -> _tap_state_unit -> AuditTapRefused at memory_store.py1906", "causal_limit": "Valid baseline race returns Stale after competitor commits. Forced published=True bypasses root identity check and reaches tap-head refusal. The tap independently prevents publication; no actual competitor-root overwrite or completed later equality assertion is proven.", "credit": 0})
        else:
            semantic_holds.append({"id": row["id"], "raw_status": "INFRA", "disposition": "NEW_NON_ASSERTION_MANUAL_CAUSE_PENDING", "credit": 0})
    terminal = terminal_path.exists() and result.get("completed_selected_rows") is True and result.get("source_unchanged") is True and result.get("private_fully_restored") is True
    status = "INCREMENTAL_SAVED_CHILD_AUDIT_TERMINAL_AND_WHOLE_RESTORE_PENDING"
    final_proof = None
    if terminal:
        launched, host = load(terminal_path), load(RUN / "host-result.json")
        assert host["inner"] == result and host["error"] is None and not host["timed_out"]
        assert host["source_unchanged"] and host["source_files_after"] == inv
        assert len(result["results"]) == 170 and set(by_id) == set(ready)
        assert launched["source_unchanged"] and launched["private_fully_restored"] and launched["completed_selected_rows"]
        assert not (RUN / "active-mutation.json").exists()
        final_proof = {"launcher": launched, "host_exit": host["exit"], "host_inner_matches_raw": True, "all1257_source_private_restored": True, "no_active_journal": True}
        pinned(terminal_path)
        pinned(RUN / "host-result.json")
        status = "RAW_NATIVE170_AUDITED_MANUAL_CAUSAL_CLOSURE_PENDING"
    output = {"status": status, "phase_acceptance": False, "H4_credit": 0, "reused_frozen_review": {"path": "handoff-incremental-review.json", "sha256": digest(prior_raw), "children": 147, "baseline_groups": 120, "raw_pins_unchanged": True, "new_children_audited_here": len(row_reviews) - 147}, "result_snapshot_sha256": digest(raw_result), "source_head": manifest["head"], "source_files": len(inv), "bundle_sha256": result["bundle_sha256"], "catalogue_sha256": digest(cat_raw), "dedup_sha256": digest(dedup_raw), "observed_native_status": result["status"], "selected_payload_trials": 170, "new_global_planned_faults": 166, "original_ready_rows_in_aliases": 180, "completed_child_rows_audited": len(row_reviews), "pending_rows": sorted(set(ready) - set(by_id)), "observed_summary": dict(Counter(row["status"] for row in row_reviews)), "baseline_groups_audited": len(baseline_rows), "baselines": baseline_rows, "fresh_child_pids": pids, "distinct_case_count": len(distinct), "execution_counts": dict(executions), "rows": row_reviews, "original_alias_specific_evidence": aliases, "global_planned_same_fault_new_witness_rows": extensions, "terminal_proof": final_proof, "whole_run_acceptance_pending": not terminal, "raw_artifact_sha256": pins, "review_limits": "Saved completed child artifacts only. Prior147 reviews and120 baselines reused by frozen receipt+raw byte pins; only remaining23 children newly audited. Per-row call-phase named primary/XML/source/profile/import/backups/restore checked; original aliases require their own actual parameter failure. No rerun, process poll, project imports, producer/test edits or repeated361 audit. Final H4 credit requires manual exact causal review/root ledger acceptance; planning overlap is never accepted execution.", "helper_sha256": digest(Path(__file__).read_bytes())}
    assert terminal, "Final output requires completed host/source/private proof"
    output["strict_call_candidates"] = sum(row["strict_primary_call_valid"] for row in row_reviews)
    output["semantic_exception_holds"] = semantic_holds
    name = "handoff-runtime-review.json"
    (PACK / name).write_bytes((json.dumps(output, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps({"receipt": name, "sha256": digest((PACK / name).read_bytes()), "status": status, "rows": len(row_reviews), "baselines": len(baseline_rows), "summary": output["observed_summary"], "alias_holds": [a["alias"] for a in aliases if a["witness_status"] == "ALIAS_NO_ACTUAL_NAMED_FAILURE_HOLD"]}))


if __name__ == "__main__":
    audit()
