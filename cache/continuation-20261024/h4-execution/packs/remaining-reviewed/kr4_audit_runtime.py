"""Audit terminal retained artifacts only; no project imports or subprocesses."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import traceback
import xml.etree.ElementTree as ET


ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
H4 = CACHE / "h4-execution"
PACK = H4 / "packs/remaining-reviewed"
LEGACY = H4 / "packs/remaining-legacy"
RUN = H4 / "runs/REMAINING-0431127"
BUNDLE = H4 / "bundles/REMAINING-0431127"
ARCHIVE = CACHE / "linux-archives/P4-RESIDUAL-CLOSURE"
OUT = PACK / "kr4-runtime-review.json"
EXPECTED_CATALOGUE = "6a5951d745a71eadf23b3747c92f248e91fa563ffd276fb83bc7db59cd040622"
EXPECTED_BUNDLE = "1640eb0122b8c22f66c30119934da260ba77c8e0e20cfa13e6d4d74c4779a618"
PROFILE = {
    "name": "gate",
    "max_examples": 500,
    "derandomize": True,
    "database_is_none": True,
    "deadline_is_none": True,
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def match(node, selector):
    return node == selector or node.startswith(selector + "[")


def label(ident):
    return re.sub(r"[^A-Za-z0-9_-]", "_", ident)[:64] + "-" + digest(ident.encode())[:12]


def xml_identity(node):
    pieces = node.split("::")
    module = pieces[0][:-3].replace("/", ".")
    return module + ("." + ".".join(pieces[1:-1]) if len(pieces) > 2 else "") + "::" + pieces[-1]


def xml_report(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    return {
        "missing": False,
        "cases": len(cases),
        "failures": sum(len(case.findall("failure")) for case in cases),
        "errors": max(
            sum(len(case.findall("error")) for case in cases),
            sum(int(suite.get("errors", 0)) for suite in root.iter("testsuite")),
        ),
        "skipped": sum(len(case.findall("skipped")) for case in cases),
    }, {
        case.attrib["classname"] + "::" + case.attrib["name"]: {
            "failure": case.find("failure") is not None,
            "error": case.find("error") is not None,
            "skipped": case.find("skipped") is not None,
        }
        for case in cases
    }


def brief_failure(failure):
    return {
        key: failure.get(key)
        for key in ("nodeid", "when", "actual_assertion", "exception_type", "message")
    } | {"longrepr_sha256": digest(failure.get("longrepr", "").encode())}


def audit():
    # Root notification plus this explicit argument are required. No polling is used.
    correction = sys.argv[1:] == ["--terminal-confirmed", "--correct-reader-only"]
    if sys.argv[1:] != ["--terminal-confirmed"] and not correction:
        raise SystemExit("Waiting for root terminal notification; no artifacts audited or receipt written.")
    launcher_path = H4 / "launchers/REMAINING-0431127-result.json"
    if not launcher_path.is_file() or not (RUN / "host-result.json").is_file():
        raise SystemExit("Terminal launcher/host artifacts unavailable; no receipt written.")
    previous_receipt_text = None
    if OUT.exists() and correction:
        if sha(OUT) != "dc8295b29ed17b981656214e37998cff0e84b6b1d9e0241e1a671eb6db5b1e41":
            raise SystemExit("Reader correction requires the exact preserved initial receipt.")
        previous_receipt_text = OUT.read_text(encoding="utf-8")
    elif OUT.exists():
        raise SystemExit("Refusing to overwrite the independent runtime receipt.")

    cat = load(PACK / "catalogue.json")
    bundle = load(BUNDLE / "bundle.json")
    manifest = load(ARCHIVE / "manifest.json")
    result = load(RUN / "results.json")
    host = load(RUN / "host-result.json")
    request = load(RUN / "host-request.json")
    launcher = load(launcher_path)
    inv = manifest["files"]
    issues = []

    def check(condition, obligation, detail=None):
        if not condition:
            issues.append({"obligation": obligation, "detail": detail})
        return bool(condition)

    check(sha(PACK / "catalogue.json") == sha(BUNDLE / "catalogue.json") == EXPECTED_CATALOGUE, "frozen catalogue pin")
    check(sha(BUNDLE / "bundle.json") == EXPECTED_BUNDLE, "frozen bundle pin")
    check(cat["source_head"] == bundle["source_head"] == manifest["head"] == result["source_head"] == "0431127aa1b6b7889d03898bb63f9b39ac77c50a", "corrected source head")
    check(sha(ARCHIVE / "manifest.json") == cat["source_manifest_sha256"] == bundle["source_manifest_sha256"] == "efd6797be804bd34b48c1dc3e067d61d723ac0d56acfd7f2e7fcdff0d914ac12", "source manifest pin")
    check(cat["source_archive_sha256"] == manifest["archive_sha256"] == bundle["source_archive_sha256"], "source archive binding")
    check(result["bundle_sha256"] == request["bundle_sha256"] == EXPECTED_BUNDLE, "actual run bundle")
    check(result["catalogue_sha256"] == request["catalogue_sha256"] == EXPECTED_CATALOGUE, "actual run catalogue")
    check(inv == request["source_files_before"] == host["source_files_after"] == result.get("private_postinstall_inventory") == bundle["source_files"] and len(inv) == 1257, "full source/private1257 saved inventories")
    check(all(sha(ARCHIVE / "source" / path) == expected for path, expected in inv.items()), "current immutable1257 source byte pins")
    check(all(sha(BUNDLE / name) == expected for name, expected in bundle["harness_sha256"].items()), "all frozen harness pins")
    check(host["inner"] == result, "host and inner terminal artifact agreement")
    check(host.get("source_unchanged") and result.get("source_unchanged") and result.get("private_fully_restored"), "full restoration/source result")
    check(not host.get("timed_out") and host.get("error") is None and host.get("exit") == 0 and launcher.get("exit") in (0, 3), "terminal host completed; launcher reflects candidates or rejected row")
    check(result.get("completed_selected_rows") and result.get("status") == launcher.get("status") == "COMPLETED_NEEDS_PRIMARY_REVIEW", "all selected rows terminal")
    check(request["network"] == "none" and request["pull"] == "never" and request["image_id"] == bundle["image_id"], "offline pinned native image")
    check(result.get("native_runtime", {}).get("platform") == "linux" and result["native_runtime"]["machine"] == "x86_64" and result["native_runtime"]["python"].startswith("3.14.8"), "native Python/Linux architecture")
    check(result["environment"].get("HYPOTHESIS_PROFILE") == "gate" and result["environment"].get("PYTHONDONTWRITEBYTECODE") == "1", "preserved profile/no bytecode environment")
    check(result["locks"] == {name: inv[name] for name in ("requirements.lock", "requirements-dev.lock")}, "exact two image/work lock pins")
    check(all(item["exit"] == 0 and not item["unexpected_live_processes"] for item in result.get("preparation", [])) and len(result.get("preparation", [])) == 4, "four successful offline setup commands")
    check(not (RUN / "active-mutation.json").exists(), "no active mutation journal remains")
    check(not result["mutation_acceptance_complete"] and not host["acceptance_complete"], "automatic candidates not silently accepted")

    by_id = {row["id"]: row for row in cat["mutations"]}
    ready = {ident: row for ident, row in by_id.items() if row["status"] == "READY"}
    equivalent = {ident: row for ident, row in by_id.items() if row["status"] == "EQUIVALENT"}
    blocked = [ident for ident, row in by_id.items() if row["status"] == "BLOCKED"]
    check(len(by_id) == 110 and len(ready) == 94 and len(equivalent) == 12 and len(blocked) == 4, "preserved110 and94/12/4 dispositions")
    check(blocked == [f"H4-KR1-second-CTX-{i}" for i in range(1, 5)], "CTX1..4 remain blocked")
    check(set(result["selected_ids"]) == set(request["selected_ids"]) == set(ready) and len(result["selected_ids"]) == 94, "exact94 trial selection")
    check(not result["ready_unselected"] and not request["ready_unselected"], "no ready row silently omitted")
    check(len(result["results"]) == 94 and {row["id"] for row in result["results"]} == set(ready), "exact94 completed trial identities")
    process_ids = []
    child_checks = []

    def child(item, expected, target, targets):
        before_issues = len(issues)
        proof = load(RUN / item["import_proof"])
        gate = load(RUN / item["gate_report"])
        xml, identities = xml_report(RUN / item["junit_file"])
        prefix = item.get("id", item["import_proof"])
        check(proof == item["proof"] and gate == item["gate"] and xml == item["junit"], "raw proof/gate/XML agree with saved result", prefix)
        request_path = RUN / (item["import_proof"].removesuffix(".imports.json") + ".request.json")
        trial_request = load(request_path)
        check(trial_request["expected_private_inventory"] == expected and trial_request["target"] == target and trial_request["targets"] == targets, "exact full expected private inventory/target/selectors", prefix)
        check(proof.get("pid") == item["pid"] and proof.get("cwd") == "/work" and proof.get("executable") == "/opt/venv/bin/python", "fresh child process private root", prefix)
        process_ids.append(item["pid"])
        check(proof.get("profile") == PROFILE and proof.get("platform") == "linux" and proof.get("version") == "3.14.8" and proof.get("machine") == "x86_64" and proof.get("hash_seed") == "1" and proof.get("utf8_mode") == 1, "exact child runtime/profile", prefix)
        integrity = bool(proof.get("configured") and proof.get("finished") and not proof.get("integrity_errors"))
        check(integrity, "configured/finished child with no integrity errors", {"row": prefix, "errors": proof.get("integrity_errors", [])})
        check(not item.get("unexpected_live_processes") and proof.get("bytecode_before_imports") == [] and proof.get("bytecode_after_tests") == [], "no live leaks/stale or produced bytecode", prefix)
        check(proof.get("target_before") == proof.get("target_after") and (proof.get("target_before") or {}).get("sha256") == target["sha256"] and proof.get("source_target") == target, "exact target before/after byte pin", prefix)
        origins = 0
        for group in (proof.get("module_origins_before", {}), proof.get("module_origins", {})):
            for name, entry in group.items():
                origins += 1
                if "namespace_paths" in entry:
                    check(bool(entry["namespace_paths"]) and all(path == "/work" or path.startswith("/work/") for path in entry["namespace_paths"]), "project namespace remains private", [prefix, name])
                else:
                    path = entry.get("path", "")
                    check(path.startswith("/work/") and expected.get(path[6:]) == entry.get("sha256"), "all source/test module origins exact pinned private bytes", [prefix, name])
        nodes = proof.get("collected_nodeids", [])
        check(nodes and len(nodes) == len(set(nodes)) == xml["cases"], "unique exact collected case inventory", prefix)
        check(Counter(identities.keys()) == Counter(xml_identity(node) for node in nodes), "XML identities equal raw collected node identities", prefix)
        check(not xml["errors"] and not xml["skipped"] and not gate.get("deselected") and not any(gate.get("outcomes", {}).get(name, 0) for name in ("collect", "error", "skipped", "xfailed", "xpassed")), "no collection/setup errors/skips/deselection", prefix)
        failures = proof.get("failures", [])
        check(proof.get("pytest_exit") == gate.get("exit_status") == item["exit"], "actual child exit agreement", prefix)
        check(xml["failures"] == len(failures) == gate.get("outcomes", {}).get("failed", 0), "actual raw failure counts", prefix)
        check(all(identities.get(xml_identity(failure["nodeid"]), {}).get("failure") for failure in failures), "XML matches all raw failure identities", prefix)
        check(sha(RUN / item["log"]) and (RUN / item["log"]).stat().st_size > 0, "saved raw child log", prefix)
        child_checks.append({"label": prefix, "pid": item["pid"], "origins_before_and_after": origins, "cases": xml["cases"], "failures": xml["failures"], "integrity_ok": len(issues) == before_issues})
        return proof, gate, xml, integrity

    baselines = {}
    for key, item in result["baselines"].items():
        target = item["proof"]["source_target"]
        group_rows = [row for row in ready.values() if row["path"] == target["path"] and digest((json.dumps({"tests": sorted(row["tests"]), "path": row["path"], "kind": row["target_kind"]}, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii"))[:24] == key]
        check(bool(group_rows), "baseline group belongs to frozen trial selectors", key)
        selectors = sorted(group_rows[0]["tests"]) if group_rows else []
        proof, gate, xml, integrity = child(item, inv, target, selectors)
        check(integrity and item["exit"] == 0 and not proof["failures"] and xml["failures"] == 0 and gate["outcomes"].get("passed") == xml["cases"] and item["status"] == "BASELINE_PASS", "genuine current GREEN baseline", key)
        for row in group_rows:
            check(all(any(match(node, primary) for node in proof["collected_nodeids"]) for primary in row["primary_nodes"]), "every union primary actually collected in baseline", row["id"])
        baselines[key] = {"pid": item["pid"], "passed": xml["cases"], "selectors": selectors, "collected_nodeids": proof["collected_nodeids"], "effective_test_settings": proof["effective_test_settings"]}

    rows = []
    raw_by_id = {}
    for item in result["results"]:
        row = ready[item["id"]]
        base = result["baselines"][item["baseline"]]
        prepared = bundle["prepared_ready_rows"][item["id"]]
        expected = dict(inv)
        expected[item["path"]] = item["mutant_sha256"]
        check(item["path"] == row["path"] and item["base_sha256"] == row["base_sha256"] == prepared["original_sha256"] == inv[item["path"]], "trial original source byte pin", item["id"])
        check(item["mutant_sha256"] == prepared["mutant_sha256"] == row["static_syntax"]["candidate_text_sha256"], "exact frozen mutant target bytes", item["id"])
        check(item["primary_nodes"] == row["primary_nodes"], "actual trial canonical union primaries", item["id"])
        target = {"path": item["path"], "kind": row["target_kind"], "sha256": item["mutant_sha256"]}
        proof, gate, xml, integrity = child(item, expected, target, sorted(row["tests"]))
        same_collection = sorted(proof["collected_nodeids"]) == sorted(base["proof"]["collected_nodeids"])
        check(same_collection and proof["profile"] == base["proof"]["profile"] and proof["effective_test_settings"] == base["proof"]["effective_test_settings"], "same baseline/mutant collection and effective profile/settings", item["id"])
        check(all(any(match(node, primary) for node in proof["collected_nodeids"]) for primary in row["primary_nodes"]), "every union primary actually collected in mutant", item["id"])
        failures = proof["failures"]
        causal = [failure for failure in failures if failure.get("when") == "call" and failure.get("actual_assertion") and any(match(failure["nodeid"], primary) for primary in row["primary_nodes"])]
        markers = row["expected_assertion"]["any_message_contains"]
        marker_ok = not markers or any(marker in failure["longrepr"] for failure in causal for marker in markers)
        forbidden = ("ModuleNotFoundError", "ImportError:", "SyntaxError:", "INTERNALERROR", "Error collecting")
        all_call_assertions = all(failure.get("when") == "call" and failure.get("actual_assertion") for failure in failures)
        no_wrapped_import = not any(token in failure["longrepr"] for failure in failures for token in forbidden)
        candidate = bool(integrity and same_collection and item["exit"] == 1 and causal and marker_ok and all_call_assertions and no_wrapped_import and not xml["errors"] and not xml["skipped"])
        if item["status"] == "KILLED_CANDIDATE":
            check(candidate, "claimed candidate has a genuine designated primary actual call assertion", item["id"])
        else:
            issues.append({"obligation": "non-killed trial remains explicit", "detail": {"id": item["id"], "status": item["status"], "exit": item["exit"]}})
        recovery = load(RUN / ("row-" + label(item["id"]) + ".recovery.json"))
        check(recovery["id"] == item["id"] and recovery["path"] == item["path"] and recovery["bundle_sha256"] == EXPECTED_BUNDLE and recovery["original_sha256"] == item["base_sha256"] and recovery["mutant_sha256"] == item["mutant_sha256"], "exact trial recovery record", item["id"])
        check(recovery["restored"] and recovery["whole_inventory_restored"] and item["byte_exact_restored"] and item["whole_private_inventory_restored"], "per-trial target/full private restoration", item["id"])
        check(sha(RUN / recovery["backup"]) == item["base_sha256"], "native original backup bytes", item["id"])
        raw_by_id[item["id"]] = item
        rows.append({"id": item["id"], "status": item["status"], "exit": item["exit"], "pid": item["pid"], "baseline": item["baseline"], "path": row["path"], "scope": row["application"]["scope"], "description": row["description"], "same_collection": same_collection, "raw_candidate_valid": candidate, "canonical_primary_nodes": row["primary_nodes"], "causal_primary_failures": [brief_failure(failure) for failure in causal], "all_failures": [brief_failure(failure) for failure in failures], "raw_proof": item["import_proof"], "raw_xml": item["junit_file"], "raw_log": item["log"], "integrity_errors": proof.get("integrity_errors", []), "restoration_verified": True})

    check(len(process_ids) == len(set(process_ids)), "fresh child PID identities distinct across baselines and trials")
    check(dict(Counter(row["status"] for row in rows)) == result["summary"] == launcher["summary"], "actual terminal94 summary")
    check(launcher["exit"] == (0 if all(row["status"] == "KILLED_CANDIDATE" for row in rows) else 3), "launcher exit matches explicit noncandidate disposition")
    summary = load(LEGACY / "mapping-summary.json")
    originals = {row["id"]: row for table in summary["tables"] for row in load(Path(table["path"]))["mutations"]}

    def original_outcome(original_id, executed_id, category):
        original = originals[original_id]
        trial = raw_by_id[executed_id]
        base = result["baselines"][trial["baseline"]]
        failures = trial["proof"]["failures"]
        witnesses = []
        for primary in original["primary_nodes"]:
            collected = [node for node in trial["proof"]["collected_nodeids"] if match(node, primary)]
            prior = [node for node in base["proof"]["collected_nodeids"] if match(node, primary)]
            actual = [failure for failure in failures if match(failure["nodeid"], primary) and failure.get("when") == "call" and failure.get("actual_assertion")]
            check(collected and sorted(collected) == sorted(prior), "original alias witness collected in GREEN baseline and exact mutant", original_id + ":" + primary)
            witnesses.append({"primary": primary, "baseline_and_mutant_collected": collected, "actual_call_assertion_failures": [brief_failure(failure) for failure in actual], "merely_collected_no_actual_call_assertion_failure": not bool(actual)})
        return {"original_id": original_id, "execution_id": executed_id, "category": category, "original_witnesses": witnesses, "any_original_primary_actual_assertion_failure": any(witness["actual_call_assertion_failures"] for witness in witnesses), "all_original_named_primaries_have_actual_assertion_failures": all(witness["actual_call_assertion_failures"] for witness in witnesses), "additional_unique_kill_credit": 0}

    alias_outcomes = []
    shared_original_outcomes = []
    for row in by_id.values():
        if row.get("shared_execution_id"):
            alias_outcomes.append(original_outcome(row["id"], row["shared_execution_id"], "SHARED_COMPLETE_TARGET_BYTES_ALIAS"))
        elif row.get("equivalent_to"):
            alias_outcomes.append(original_outcome(row["id"], row["equivalent_to"], "EXACT_REPORT_DUPLICATE"))
        if row.get("shared_original_row_ids"):
            shared_original_outcomes.extend(original_outcome(ident, row["id"], "COALESCED_ORIGINAL_ORACLE") for ident in row["shared_original_row_ids"])
    check(len(alias_outcomes) == 12 and len(shared_original_outcomes) == 8, "all twelve alias and eight shared original outcomes reported")
    noncandidate_diagnosis = []
    for item in result["results"]:
        if item["status"] == "KILLED_CANDIDATE":
            continue
        if item["id"] == "H4-MV14b-COLLECT-VENUES":
            failures = item["proof"]["failures"]
            domain = next(failure for failure in failures if failure["exception_type"] == "CollectorUnavailable")
            oracle = next(failure for failure in failures if failure["actual_assertion"])
            noncandidate_diagnosis.append({
                "id": item["id"],
                "actual_raw_status_preserved": item["status"],
                "new_credit": 0,
                "strict_classifier_cause": "inner.py:107 rejects the entire trial if any failed call is not an actual assertion, even when another designated primary is an actual assertion.",
                "exception_type": domain["exception_type"],
                "exception_message": domain["message"],
                "domain_exception_node": domain["nodeid"],
                "domain_exception_trace": domain["longrepr"],
                "causal_chain": "The exact mutation narrows AggregateContext.venues to the first venue while the unchanged native pause_cleared facts still contain BYBIT. AggregateContext.__post_init__ at risk_evaluate.py:571 raises ValueError('only a connected venue is cleared'); RiskCollector._aggregate_scope at inputs.py:1595 wraps it in CollectorUnavailable('the AGGREGATE facts do not form a scope'), observed at test_collector.py:2261 during call.",
                "independent_named_contract_assertion": {
                    "node": oracle["nodeid"],
                    "line": 2303,
                    "assertion": "assert refused.verdict.reason_codes == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)",
                    "actual_difference": "Mutated preview adds CALC_FAILURE before UNDERLYING_HELD_ON_OTHER_VENUE; actual_assertion=true/AssertionError/call.",
                    "raw_trace": oracle["longrepr"],
                },
                "semantic_diagnosis": "A causal fail-closed domain-constructor rejection plus a real designated financial-contract assertion. No stale import, collection/setup/runtime infrastructure error or source-integrity issue is present. Existing assertion-only policy still rejects this mixed trial, so preserve INFRA/zero credit until root makes any explicit policy/selection decision.",
                "raw_log": item["log"],
                "raw_proof": item["import_proof"],
                "xml_cases_failures_errors_skips": item["junit"],
            })
    output = {
        "status": "RAW_RUNTIME_ARTIFACT_AUDIT_COMPLETE" if not issues else "RAW_RUNTIME_ARTIFACT_AUDIT_FINDINGS",
        "issues": issues,
        "source_head": manifest["head"],
        "source_files": 1257,
        "source_manifest_sha256": sha(ARCHIVE / "manifest.json"),
        "source_archive_sha256": manifest["archive_sha256"],
        "bundle_sha256": EXPECTED_BUNDLE,
        "catalogue_sha256": EXPECTED_CATALOGUE,
        "launcher": launcher,
        "counts": {"original_rows": 110, "eligible_attempted": len(rows), "actual_statuses": dict(Counter(row["status"] for row in rows)), "baseline_groups": len(baselines), "baseline_cases": sum(value["passed"] for value in baselines.values()), "independently_validated_actual_primary_candidates": sum(row["raw_candidate_valid"] for row in rows), "exact_report_aliases_zero_credit": 8, "shared_payload_aliases_zero_credit": 4, "CTX_blocked_zero_credit": 4},
        "baselines": baselines,
        "trials": rows,
        "alias_original_oracle_outcomes": alias_outcomes,
        "coalesced_original_oracle_outcomes": shared_original_outcomes,
        "noncandidate_diagnosis": noncandidate_diagnosis,
        "child_integrity_checks": child_checks,
        "blocked": blocked,
        "H4_credit": 0,
        "whole_phase_acceptance": False,
        "acceptance_limits": "Actual collected-only original witnesses are explicitly separate from actual failing original witnesses. One complete changed target is one unique trial/credit at most; no report/shared alias adds distinct credit. Raw candidate validation is not whole H4 or Phase4 acceptance. Manual source/assertion causal review remains separately required.",
        "raw_artifact_sha256": {path.name: sha(path) for path in sorted(RUN.iterdir()) if path.is_file()},
        "helper_sha256": sha(Path(__file__)),
        "reader_correction": {
            "applied": correction,
            "reason": "The initial saved-artifact reader used Counter(mapping) instead of Counter(mapping.keys()) for XML identities, producing false reader findings although the raw XML/collected identities match. It also incorrectly required launcher exit0 despite the documented terminal candidate-rejection exit3 with host exit0. These are cache-reader corrections only; no native artifact/test/mutant was changed or repeated.",
            "preserved_previous_receipt_sha256": None if previous_receipt_text is None else digest(previous_receipt_text.encode("utf-8")),
            "preserved_previous_receipt_exact_utf8_text": previous_receipt_text,
        },
        "reviewer_activity": {"stdlib_saved_artifact_audit_only": True, "project_imports": 0, "tests": 0, "mutants": 0, "process_polls": 0, "docker": 0, "source_git_handoff_edits": 0},
    }
    OUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": output["status"], "sha256": sha(OUT), "counts": output["counts"], "issues": issues}))


if __name__ == "__main__":
    try:
        audit()
    except Exception as error:
        failure = {
            "status": "RAW_RUNTIME_AUDIT_ABORTED_ZERO_ACCEPTANCE_CREDIT",
            "error": repr(error),
            "traceback": traceback.format_exc(),
            "H4_credit": 0,
            "whole_phase_acceptance": False,
            "helper_sha256": sha(Path(__file__)),
            "reviewer_activity": "Saved-artifact reader only; no project imports/tests/mutants/process polling/Docker/source/Git/HANDOFF edits.",
        }
        if not OUT.exists():
            OUT.write_text(json.dumps(failure, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(failure))
        raise
