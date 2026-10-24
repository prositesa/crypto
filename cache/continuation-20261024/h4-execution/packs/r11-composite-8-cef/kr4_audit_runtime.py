"""Independent terminal composite8 artifact audit. No project/process execution."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
H4 = ROOT / ".cache/continuation-20261024/h4-execution"
PACK = H4 / "packs/r11-composite-8-cef"
RUN = H4 / "runs/R11-COMPOSITE-8-CEF"
BUNDLE = H4 / "bundles/R11-COMPOSITE-8-CEF"
ARCHIVE = H4.parent / "linux-archives/P4-H4-041-BOUNDARY"
OUT = PACK / "kr4-runtime-review.json"
PAYLOAD = "311d8562b8af8a854fa23138c5d224611a7aa0cc8ce32ba491df1b335c8e4cfc"
CAT = "7f917d389714b672b70bba98111fa11ad55de400a91c4a843ea212cfbedb6b30"
PROFILE = {"name": "gate", "max_examples": 500, "derandomize": True, "database_is_none": True, "deadline_is_none": True}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


def identity(targets):
    rows = sorted(({k: t[k] for k in ("path", "base_sha256", "mutant_sha256")} for t in targets), key=lambda t: t["path"])
    return hashlib.sha256(encoded(rows)).hexdigest()


def match(node, selector):
    return node == selector or node.startswith(selector + "[")


def xml_id(node):
    bits = node.split("::")
    return bits[0][:-3].replace("/", ".") + ("." + ".".join(bits[1:-1]) if len(bits) > 2 else "") + "::" + bits[-1]


def xml_report(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    return {"missing": False, "cases": len(cases), "failures": sum(len(c.findall("failure")) for c in cases), "errors": max(sum(len(c.findall("error")) for c in cases), sum(int(s.get("errors", 0)) for s in root.iter("testsuite"))), "skipped": sum(len(c.findall("skipped")) for c in cases)}, {c.attrib["classname"] + "::" + c.attrib["name"]: {"failure": c.find("failure") is not None, "error": c.find("error") is not None} for c in cases}


# Actual native failures read after the parent's explicit terminal notification.
MANUAL = {
    "H4-R11-D-ADD-held-leg": {"required_actual_marker": "'G6': False", "cause": "Both native evaluator and verifier omit the held ADD leg. Original add-held-leg edge and generated/explicit P9 native approval actually escape the separate Fraction G6 predicate; add-live-increment also escapes G9. Raw approval is present and binding checks pass before independent all(terms) fails, not a CALC_FAILURE surrogate."},
    "H4-R11-D-ADD-credit-twice": {"required_actual_marker": "'G9': False", "cause": "Both consumers credit existing loss twice. Native LIVE ADD approval survives its mutated verifier but fails original add-live-increment G9 edge and independent P9 Fraction headroom calculation. The real independent predicate deducts only one published held loss; both original primary functions actually fail."},
    "H4-R11-D-G9-coin-pool": {"required_actual_marker": "'G9': False", "cause": "Both consumers omit the collateral coin-pool reserve. Native inverse-long-coin-pool approval has no expected CEILING_HEADROOM binding (edge asserts None vs that code), while the P9 independent Fraction calculation directly finds G9False. Approval/quantity are genuinely computed; no absent-market or import failure explains it."},
    "H4-R11-D-G16-pause": {"required_actual_marker": "'G16p': False", "cause": "Both consumers bypass the canary PAUSE other-venue restriction. Original P9 produces an actual approval whose independent G16p predicate alone isFalse. The real test-side evidence-venue rule detects it even though both altered production checks agree."},
    "H4-R11-D-M98": {"required_actual_marker": "0000000000000000000000000000000000000000000000000000000000000000", "cause": "Evaluator cites a zero ceiling hash and verifier no longer compares the cited hash. Fifteen original edge cases plus P9 produce actual approvals; independent _assert_the_form immediately compares cited zero hash against captured ceiling/guard aaaa hash and fails. This is actual snapshot/provenance mismatch, not an inferred later gate or a CALC_FAILURE refusal."},
    "H4-R11-RV-D-G8-reserved-pairs": {"required_actual_marker": "'G8': False", "cause": "Ceiling sizing and independent production verifier both drop own undispatched reserved pairs. The original P9 reserved-pair-full case gets an actual approval beyond native open-position limit and the separate literal/Fraction G8 predicate alone fails. The reservation fixture is original and real; no donor count or rewritten test is used."},
    "H4-R11-RV-D-G16-count": {"required_actual_marker": "'G16': False", "cause": "Both sizing and verifier omit the canary position-count constraint. Original P9 with a pending position and max_positions1 gets an actual extra approval; independent G16False is observed while all other terms remainTrue. Actual pending and canary facts come from the unchanged original fixture."},
    "H4-R11-RV-D-G9-reserved-risk": {"required_actual_marker": "'G9': False", "cause": "Both consumers omit only the matching G9 reserved-risk deduction. Original g9-reserved edge and P9 each show an actual approval outside independent Fraction daily/headroom G9; the original reservation is undispatched and the other G6/G10 deductions remain native. Both original primary functions actually fail their independent term assertion."},
}


def audit():
    if sys.argv[1:] != ["--terminal-confirmed"]:
        raise SystemExit("Await root terminal notification; explicit flag required; no polling.")
    if OUT.exists():
        raise SystemExit("Refuse silent overwrite of independent review.")
    assert len(MANUAL) == 8, "Actual terminal original named failure causal review must be completed first"
    cat = read(BUNDLE / "catalogue.json")
    bundle = read(BUNDLE / "bundle.json")
    manifest = read(ARCHIVE / "manifest.json")
    result = read(RUN / "results.json")
    host = read(RUN / "host-result.json")
    request = read(RUN / "host-request.json")
    validation = read(RUN / "host-validation.json")
    launcher_path = H4 / "launchers/R11-COMPOSITE-8-CEF-result.json"
    launcher = read(launcher_path)
    files = manifest["files"]
    issues = []

    def check(condition, obligation, detail=None):
        if not condition:
            issues.append({"obligation": obligation, "detail": detail})
        return bool(condition)

    check(sha(BUNDLE / "bundle.json") == result["bundle_sha256"] == request["bundle_sha256"] == PAYLOAD, "exact released composite bundle")
    check(sha(BUNDLE / "catalogue.json") == result["catalogue_sha256"] == request["catalogue_sha256"] == CAT, "exact original complete8 catalogue")
    check(cat["source_head"] == bundle["source_head"] == manifest["head"] == result["source_head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79", "fixed CEF source identity")
    check(sha(ARCHIVE / "manifest.json") == cat["source_manifest_sha256"] == bundle["source_manifest_sha256"] == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630", "fixed CEF manifest")
    check(cat["source_archive_sha256"] == manifest["archive_sha256"] == bundle["source_archive_sha256"], "fixed source ZIP binding")
    check(files == bundle["source_files"] == request["source_files_before"] == host["source_files_after"] == result["private_postinstall_inventory"] and len(files) == 1257, "all1257 source/private/restored identities")
    check(all(sha(ARCHIVE / "source" / p) == pin for p, pin in files.items()), "current immutable1257 bytes")
    check(all(sha(BUNDLE / p) == pin for p, pin in bundle["harness_sha256"].items()), "all frozen composite harness pins")
    controls = H4 / "harness-composite-proposal"
    runtime_control = read(controls / "mv14-runtime-review.json")
    source_control = read(controls / "source-review.json")
    check(sha(controls / "mv14-runtime-review.json") == "6b87a8c448fa18afb74694473654e17a631f27a32bfe754c458050f42867a96e" and runtime_control["status"] == "CLOSED_HARMLESS_TWO_TARGET_NATIVE_SURVIVAL_RESTORED_AND_BAD_SECOND_PIN_REFUSAL", "independent harmless-both-target survival/restore plus wrong-second-pin refusal closed before genuine faults")
    check(all(bundle["harness_sha256"][name] == pin for name, pin in source_control["proposal_driver_pins"].items()), "genuine8 uses exactly the independently reviewed/controlled composite driver")
    check(result["schema"] == "h4-composite-result-v1" and host["schema"] == "h4-composite-host-result-v1" and host["inner"] == result, "schema isolation and exact host inner artifact")
    check(host["exit"] == 0 and not host["timed_out"] and host["error"] is None and result["status"] == "COMPLETED_NEEDS_PRIMARY_REVIEW", "genuine terminal native completion")
    check(result["source_unchanged"] and host["source_unchanged"] and result["private_fully_restored"] and result["completed_selected_rows"], "whole source restored and all rows terminal")
    check(not (RUN / "active-mutation.json").exists() and not result["mutation_acceptance_complete"] and not host["acceptance_complete"], "no active journal or automatic mutation acceptance")
    check(request["network"] == "none" and request["pull"] == "never" and request["actual_image"]["Id"] == request["image_id"] == bundle["image_id"] and request["actual_image"]["Os"] == "linux", "offline exact native image")
    check(result["locks"] == {p: files[p] for p in ("requirements.lock", "requirements-dev.lock")}, "both locked dependencies")
    check(len(result["preparation"]) == 4 and all(x["exit"] == 0 and not x["unexpected_live_processes"] for x in result["preparation"]), "four native offline setup commands GREEN")
    check(result["environment"]["HYPOTHESIS_PROFILE"] == "gate" and result["environment"]["PYTHONDONTWRITEBYTECODE"] == "1", "profile/no bytecode env unchanged")
    check(result["snapshot"]["files"] == 1257 and result["snapshot"]["skipped"] == 0, "no truncated source inventory")
    by_id = {r["id"]: r for r in cat["mutations"]}
    check(len(by_id) == len(result["results"]) == 8 and set(by_id) == set(MANUAL) == set(result["selected_ids"]) == set(request["selected_ids"]), "all exact original8 faults selected once")
    check(not result["ready_unselected"] and not request["ready_unselected"], "no silently omitted original composite")
    raw_pins = {p.name: sha(p) for p in RUN.iterdir() if p.is_file()}
    child_checks, process_ids = [], []

    def child(item, descriptors, selectors, mutant, label):
        start = len(issues)
        proof = read(RUN / item["import_proof"])
        gate = read(RUN / item["gate_report"])
        xml, nodes_xml = xml_report(RUN / item["junit_file"])
        req_path = RUN / (item["import_proof"].removesuffix(".imports.json") + ".request.json")
        req = read(req_path)
        check(proof == item["proof"] and gate == item["gate"] and xml == item["junit"], "independent raw proof/gate/XML agreement", label)
        check(item["complete_target_proof_valid"] and req["schema"] == "h4-composite-child-request-v1" and proof["schema"] == "h4-composite-child-proof-v1", "both-target native proof/schema valid", label)
        targets = [{"path": d["path"], "kind": d["target_kind"], "base_sha256": d["base_sha256"], "sha256": d["mutant_sha256"] if mutant else d["base_sha256"]} for d in descriptors]
        complete = identity([{**t, "mutant_sha256": t["sha256"]} for t in targets])
        expected = dict(files)
        expected.update({t["path"]: t["sha256"] for t in targets})
        check(len(targets) == 2 and len({t["path"] for t in targets}) == 2 and req["source_targets"] == proof["source_targets"] == targets, "exact two distinct actual targets", label)
        check(req["complete_payload_sha256"] == proof["expected_complete_payload_sha256"] == complete and req["expected_private_inventory"] == expected, "complete combined identity and1257 expected private bytes", label)
        check(req["targets"] == selectors and item["command"][-len(selectors):] == selectors, "actual original exact selector union", label)
        for phase in ("targets_before", "targets_after"):
            actual = proof[phase]
            check(actual["complete_payload_sha256"] == complete and set(actual["targets"]) == {t["path"] for t in targets}, "both targets before/after complete aggregate", [label, phase])
            for t in targets:
                observed = actual["targets"][t["path"]]
                check(observed["path"] == "/work/" + t["path"] and observed["sha256"] == t["sha256"] and observed["base_sha256"] == t["base_sha256"] and observed["kind"] == "python_module", "each target before/after correct base/mutant bytes", [label, phase, t["path"]])
                imported = proof["module_origins"].get(observed["module"], {})
                check(imported.get("path") == observed["path"] and imported.get("sha256") == t["sha256"], "both real producer modules imported; half-fault forbidden", [label, phase, t["path"]])
        origins = 0
        for phase in ("module_origins_before", "module_origins"):
            for name, entry in proof[phase].items():
                origins += 1
                if "path" in entry:
                    check(entry["path"].startswith("/work/") and expected.get(entry["path"][6:]) == entry["sha256"], "every project/test origin matches full private inventory", [label, name])
                else:
                    check(entry["namespace_paths"] and all(p == "/work" or p.startswith("/work/") for p in entry["namespace_paths"]), "private namespace origin", [label, name])
        check(proof["configured"] and proof["finished"] and not proof["integrity_errors"] and not item["unexpected_live_processes"] and proof["bytecode_before_imports"] == proof["bytecode_after_tests"] == [], "finished child/no stalebytecode or live leaks", label)
        check(proof["profile"] == PROFILE and proof["version"] == "3.14.8" and proof["platform"] == "linux" and proof["machine"] == "x86_64" and proof["hash_seed"] == "1" and proof["utf8_mode"] == 1 and proof["cwd"] == "/work" and proof["executable"] == "/opt/venv/bin/python", "exact native gate500 profile/runtime", label)
        check(proof["pid"] == item["pid"] and proof["parent_pid"] != proof["pid"], "fresh actual child PID", label)
        process_ids.append(proof["pid"])
        nodes = proof["collected_nodeids"]
        check(len(nodes) == len(set(nodes)) == xml["cases"] and Counter(nodes_xml.keys()) == Counter(xml_id(n) for n in nodes), "actual collection/XML identities", label)
        check(xml["errors"] == xml["skipped"] == 0 and not gate["deselected"] and not any(gate["outcomes"].get(k, 0) for k in ("collect", "error", "skipped", "xfailed", "xpassed")), "zero setup/collection/import errors/skips", label)
        fails = proof["failures"]
        check(proof["pytest_exit"] == gate["exit_status"] == item["exit"] and len(fails) == xml["failures"] == gate["outcomes"].get("failed", 0), "actual exits/failure counts", label)
        check(all(f["when"] == "call" and nodes_xml.get(xml_id(f["nodeid"]), {}).get("failure") for f in fails), "actual call-phase XML failures", label)
        child_checks.append({"label": label, "pid": proof["pid"], "cases": xml["cases"], "failures": xml["failures"], "module_origin_entries": origins, "both_modules_before_after_and_combined_payload_exact": True, "integrity_ok": len(issues) == start})
        return proof, gate, xml

    baselines = {}
    for key, baseline in result["baselines"].items():
        group = [by_id[r["id"]] for r in result["results"] if r["baseline"] == key]
        check(bool(group), "baseline supports selected original complete fault", key)
        descriptors = bundle["prepared_ready_rows"][group[0]["id"]]["targets"]
        tests = sorted(group[0]["tests"])
        check(all(sorted(r["tests"]) == tests and [t["path"] for t in r["targets"]] == [t["path"] for t in descriptors] for r in group), "valid complete baseline grouping", key)
        proof, gate, xml = child(baseline, descriptors, tests, False, "baseline:" + key)
        check(baseline["status"] == "BASELINE_PASS" and baseline["exit"] == 0 and not proof["failures"] and gate["outcomes"].get("passed") == xml["cases"], "GREEN exact current original selector baseline", key)
        baselines[key] = {"passed": xml["cases"], "tests": tests, "both_target_paths": [t["path"] for t in descriptors], "raw_pins": {field: raw_pins[baseline[field]] for field in ("import_proof", "gate_report", "junit_file", "log")}}

    rows = []
    for trial in result["results"]:
        before = len(issues)
        row = by_id[trial["id"]]
        prepared = bundle["prepared_ready_rows"][trial["id"]]
        descriptors = prepared["targets"]
        check(trial["targets"] == descriptors and trial["complete_payload_sha256"] == prepared["complete_payload_sha256"] == row["complete_payload_sha256"] == identity(descriptors), "actual full original2-target payload identity", trial["id"])
        check(trial["application_complete"] and len(trial["targets"]) == 2, "both writes completed before native test", trial["id"])
        for target in row["targets"]:
            desc = next(t for t in descriptors if t["path"] == target["path"])
            check(target["base_sha256"] == desc["base_sha256"] == files[target["path"]] and target["candidate_mutant_sha256"] == desc["mutant_sha256"], "exact individually reviewed target originals/mutants", [trial["id"], target["path"]])
            text = (ARCHIVE / "source" / target["path"]).read_text(encoding="utf-8")
            scope, app = target["application"]["scope"], target["application"]
            nodes = {}

            def walk(node, prefix=""):
                for n in ast.iter_child_nodes(node):
                    if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                        q = prefix + n.name
                        nodes[q] = n
                        walk(n, q + ".")

            walk(ast.parse(text))
            node = nodes[scope]
            lines = text.splitlines(keepends=True)
            first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
            start, stop = sum(map(len, lines[:first-1])), sum(map(len, lines[:node.end_lineno]))
            check(text[start:stop].count(app["old"]) == 1, "original exact scoped anchor unique", [trial["id"], target["path"]])
            altered = text[:start] + text[start:stop].replace(app["old"], app["new"], 1) + text[stop:]
            check(hashlib.sha256(altered.encode()).hexdigest() == desc["mutant_sha256"], "independent exact full-file target bytes from scoped original intent", [trial["id"], target["path"]])
        proof, gate, xml = child(trial, descriptors, sorted(row["tests"]), True, trial["id"])
        baseline = result["baselines"][trial["baseline"]]
        check(proof["collected_nodeids"] == baseline["proof"]["collected_nodeids"] and proof["profile"] == baseline["proof"]["profile"] and proof["effective_test_settings"] == baseline["proof"]["effective_test_settings"], "exact baseline/mutant node inventory/effective settings", trial["id"])
        check(trial["primary_nodes"] == row["primary_nodes"], "original named primary union preserved", trial["id"])
        primary = []
        for selector in row["primary_nodes"]:
            collected = [n for n in proof["collected_nodeids"] if match(n, selector)]
            failed = [f for f in proof["failures"] if match(f["nodeid"], selector)]
            check(collected, "every original named witness actually collected", [trial["id"], selector])
            primary.append({"selector": selector, "collected_nodes": collected, "actual_failed_nodes": [f["nodeid"] for f in failed], "actual_assertion_failure_nodes": [f["nodeid"] for f in failed if f["actual_assertion"]], "merely_collected_without_actual_failure": not failed})
        causal = [f for f in proof["failures"] if f["when"] == "call" and f["actual_assertion"] and any(match(f["nodeid"], p) for p in row["primary_nodes"])]
        markers = row["expected_assertion"]["any_message_contains"]
        strict = bool(trial["exit"] == 1 and causal and all(f["when"] == "call" and f["actual_assertion"] for f in proof["failures"]) and (not markers or any(m in f["longrepr"] for f in causal for m in markers)))
        check((trial["status"] == "KILLED_CANDIDATE") == strict, "strict actual named primary assertion candidate classification", trial["id"])
        check(any(MANUAL[trial["id"]]["required_actual_marker"] in f["message"] for f in causal), "actual independent original financial/provenance predicate detects this complete fault", trial["id"])
        recname = trial["import_proof"].removesuffix(".imports.json") + ".recovery.json"
        recovery = read(RUN / recname)
        check(recovery["schema"] == "h4-composite-journal-v1" and recovery["id"] == trial["id"] and recovery["bundle_sha256"] == PAYLOAD and recovery["complete_payload_sha256"] == row["complete_payload_sha256"], "complete original journal/recovery identity", trial["id"])
        check(len(recovery["targets"]) == len(recovery["target_restores"]) == len(trial["target_restores"]) == 2 and recovery["target_restores"] == trial["target_restores"], "both targets accounted in recovery", trial["id"])
        backups = []
        for desc in descriptors:
            rec = next(t for t in recovery["targets"] if t["path"] == desc["path"])
            restored = next(t for t in trial["target_restores"] if t["path"] == desc["path"])
            check(all(rec[k] == desc[k] for k in desc) and sha(RUN / rec["backup"]) == desc["base_sha256"], "both exact original backups", [trial["id"], desc["path"]])
            check(restored["byte_exact_restored"] and restored["restored_sha256"] == restored["base_sha256"] == desc["base_sha256"], "both exact target restores", [trial["id"], desc["path"]])
            backups.append({"path": desc["path"], "backup": rec["backup"], "backup_sha256": sha(RUN / rec["backup"])})
        check(recovery["restored"] and recovery["whole_inventory_restored"] and trial["byte_exact_restored"] and trial["whole_private_inventory_restored"], "per-row both-target/full1257 restore", trial["id"])
        rows.append({"id": trial["id"], "origin": row["origin"], "actual_status": trial["status"], "baseline": trial["baseline"], "targets": descriptors, "complete_payload_sha256": trial["complete_payload_sha256"], "both_actual_modules_before_after_and_complete_identity": True, "application_complete": trial["application_complete"], "original_named_primary_outcomes": primary, "actual_failure_details": proof["failures"], "strict_original_primary_assertion_candidate": strict, "independent_actual_causal_review": MANUAL[trial["id"]], "independent_proposed_disposition": "QUALIFIED_COMPLETE_COMPOSITE_CANDIDATE_ROOT_ACCEPTANCE_PENDING" if strict and len(issues) == before else "HELD_NEEDS_ORACLE_OR_SEMANTIC_REVIEW", "backup_pins": backups, "both_targets_and_full_private_source_restored": True, "recovery_sha256": raw_pins[recname], "raw_pins": {field: raw_pins[trial[field]] for field in ("import_proof", "gate_report", "junit_file", "log")}, "fresh_credit_granted_by_reviewer": 0})

    check(len(process_ids) == len(set(process_ids)), "every baseline/trial uses distinct fresh interpreter PID")
    check(all(t["byte_exact_restored"] and t["restored_sha256"] == files[t["path"]] for t in result["final_target_restores"]) and {t["path"] for t in result["final_target_restores"]} == {t["path"] for r in cat["mutations"] for t in r["targets"]}, "outer finally restores every native original target")
    check(dict(Counter(r["actual_status"] for r in rows)) == result["summary"] == validation["summary"] == launcher["summary"], "actual terminal8 trial summary agreement")
    check(raw_pins == {p.name: sha(p) for p in RUN.iterdir() if p.is_file()}, "all raw artifacts unchanged through independent review")
    output = {"status": "INDEPENDENT_COMPLETE8_RAW_REVIEW_CLOSED" if not issues else "INDEPENDENT_COMPOSITE_RAW_REVIEW_FINDINGS", "issues": issues, "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "bundle_sha256": PAYLOAD, "catalogue_sha256": CAT, "counts": {"original_physical_complete_faults": 8, "two_target_pairs": 8, "actual_target_applications": 16, "actual_raw_statuses": result["summary"], "GREEN_baseline_groups": len(baselines), "baseline_case_executions": sum(b["passed"] for b in baselines.values()), "strict_actual_primary_candidates": sum(r["strict_original_primary_assertion_candidate"] for r in rows), "independently_qualified_complete_candidates": sum(r["independent_proposed_disposition"].startswith("QUALIFIED") for r in rows) if not issues else 0, "half_faults_accepted": 0, "reviewer_native_credit_granted": 0}, "baselines": baselines, "rows": rows, "child_integrity_checks": child_checks, "raw_artifact_sha256": raw_pins, "launcher_sha256": sha(launcher_path), "helper_sha256": sha(Path(__file__)), "prior_control_review_sha256": sha(controls / "mv14-runtime-review.json"), "same_reviewed_driver_source_sha256": sha(controls / "source-review.json"), "resource_contract": {"network": request["network"], "image": request["image_id"], "per_test_timeout": request["per_test_timeout"], "profile": PROFILE}, "review_limits": ["Both actual target imports, both mutated full-file bytes and the exact complete payload are mandatory. No single-target result qualifies this original composite.", "Every original named witness collection and actual failing assertion are separately recorded. A collected passing primary is not represented as a failing one.", "P9 uses native evaluate plus independent test-side Fraction/ceiling predicates; actual raw failure reason must match the specified original gate obligation.", "Original historical secondary-site execution was unproven; only this exact current native two-target run can provide complete-payload evidence.", "Root alone grants acceptance after reviewing this independent receipt; no full H4 or Phase4 closure claimed."], "reviewer_activity": {"project_imports": 0, "tests_mutants_process_polls_Docker": 0, "source_Git_Handoff_edits": 0, "raw_or_classifier_changes": 0}}
    OUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": output["status"], "sha256": sha(OUT), "counts": output["counts"], "issues": issues}))


if __name__ == "__main__":
    audit()
