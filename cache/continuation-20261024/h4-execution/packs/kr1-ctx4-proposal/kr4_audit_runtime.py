"""Audit terminal CTX4 saved artifacts only; no project/test/process execution."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
H4 = ROOT / ".cache/continuation-20261024/h4-execution"
PACK = H4 / "packs/kr1-ctx4-proposal"
RUN = H4 / "runs/KR1-CTX4-CEF"
BUNDLE = H4 / "bundles/KR1-CTX4-CEF"
ARCHIVE = H4.parent / "linux-archives/P4-H4-041-BOUNDARY"
OUT = PACK / "kr4-runtime-review.json"
PROFILE = {"name": "gate", "max_examples": 500, "derandomize": True, "database_is_none": True, "deadline_is_none": True}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def xml_report(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    summary = {"missing": False, "cases": len(cases), "failures": sum(len(c.findall("failure")) for c in cases), "errors": max(sum(len(c.findall("error")) for c in cases), sum(int(s.get("errors", 0)) for s in root.iter("testsuite"))), "skipped": sum(len(c.findall("skipped")) for c in cases)}
    return summary, {c.attrib["classname"] + "::" + c.attrib["name"]: c for c in cases}


def audit():
    assert sys.argv[1:] == ["--terminal-confirmed"]
    assert not OUT.exists(), "Never silently overwrite the independent receipt"
    proposal = read(PACK / "review.json")
    assert sha(PACK / "review.json") == "023119eabae1a80fbb3c0e09e46c0e3e444bd05e6a10bbbac439365efa40793c"
    assert sha(PACK / "catalogue.json") == sha(BUNDLE / "catalogue.json") == "de289f44b12d9b0eff881b0744ef816dc3789d5d8de4a1c805024a8b8303bcd3"
    assert sha(BUNDLE / "bundle.json") == "65f7b3bb3f4ac9b35e07b5fda4be72506c0bc5ff7ed4a9a3d4a1e1b87118db40"
    cat, bundle, manifest = read(PACK / "catalogue.json"), read(BUNDLE / "bundle.json"), read(ARCHIVE / "manifest.json")
    r, host, request = read(RUN / "results.json"), read(RUN / "host-result.json"), read(RUN / "host-request.json")
    launcher_path = H4 / "launchers/KR1-CTX4-CEF-result.json"
    launcher = read(launcher_path)
    inv = manifest["files"]
    assert r["bundle_sha256"] == request["bundle_sha256"] == sha(BUNDLE / "bundle.json")
    assert r["catalogue_sha256"] == request["catalogue_sha256"] == sha(PACK / "catalogue.json")
    assert r["source_head"] == cat["source_head"] == bundle["source_head"] == manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
    assert sha(ARCHIVE / "manifest.json") == cat["source_manifest_sha256"] == bundle["source_manifest_sha256"] == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
    assert cat["source_archive_sha256"] == bundle["source_archive_sha256"] == manifest["archive_sha256"]
    assert inv == request["source_files_before"] == host["source_files_after"] == r["private_postinstall_inventory"] == bundle["source_files"] and len(inv) == 1257
    assert all(sha(ARCHIVE / "source" / p) == pin for p, pin in inv.items())
    assert all(sha(BUNDLE / p) == pin for p, pin in bundle["harness_sha256"].items())
    assert host["inner"] == r and host["exit"] == 0 and host["error"] is None and not host["timed_out"]
    assert r["source_unchanged"] and host["source_unchanged"] and r["private_fully_restored"] and r["completed_selected_rows"]
    assert r["status"] == launcher["status"] == "COMPLETED_NEEDS_PRIMARY_REVIEW" and r["summary"] == launcher["summary"] == {"INFRA": 4} and launcher["exit"] == 3
    assert request["network"] == "none" and request["pull"] == "never" and request["image_id"] == bundle["image_id"]
    assert r["locks"] == {p: inv[p] for p in ("requirements.lock", "requirements-dev.lock")}
    assert len(r["preparation"]) == 4 and all(p["exit"] == 0 and not p["unexpected_live_processes"] for p in r["preparation"])
    assert r["environment"]["HYPOTHESIS_PROFILE"] == "gate" and r["environment"]["PYTHONDONTWRITEBYTECODE"] == "1"
    assert not (RUN / "active-mutation.json").exists() and not r["mutation_acceptance_complete"] and not host["acceptance_complete"]
    by_id = {row["id"]: row for row in cat["mutations"]}
    assert len(by_id) == len(r["results"]) == 4 and set(by_id) == set(r["selected_ids"]) == set(request["selected_ids"])
    assert not r["ready_unselected"] and len(r["baselines"]) == 2
    raw_pins = {p.name: sha(p) for p in RUN.iterdir() if p.is_file()}
    pids, children = [], []

    def child(item, target, expected, tests):
        proof, gate = read(RUN / item["import_proof"]), read(RUN / item["gate_report"])
        req = read(RUN / (item["import_proof"].removesuffix(".imports.json") + ".request.json"))
        xml, identities = xml_report(RUN / item["junit_file"])
        assert proof == item["proof"] and gate == item["gate"] and xml == item["junit"]
        assert req["expected_private_inventory"] == expected and req["target"] == target and req["targets"] == tests
        assert proof["configured"] and proof["finished"] and not proof["integrity_errors"] and not item["unexpected_live_processes"]
        assert proof["source_target"] == target and proof["target_before"] == proof["target_after"] and proof["target_before"]["sha256"] == target["sha256"]
        assert proof["profile"] == PROFILE and (proof["version"], proof["platform"], proof["machine"], proof["cwd"]) == ("3.14.8", "linux", "x86_64", "/work")
        assert proof["hash_seed"] == "1" and proof["utf8_mode"] == 1 and proof["bytecode_before_imports"] == proof["bytecode_after_tests"] == []
        assert proof["pid"] == item["pid"] and proof["executable"] == "/opt/venv/bin/python"
        pids.append(proof["pid"])
        origins = 0
        imported_target = False
        for group in (proof["module_origins_before"], proof["module_origins"]):
            for entry in group.values():
                origins += 1
                if "path" in entry:
                    assert entry["path"].startswith("/work/") and expected[entry["path"][6:]] == entry["sha256"]
                    imported_target |= entry["path"] == "/work/" + target["path"] and entry["sha256"] == target["sha256"]
                else:
                    assert entry["namespace_paths"] and all(p == "/work" or p.startswith("/work/") for p in entry["namespace_paths"])
        assert imported_target
        nodes = proof["collected_nodeids"]
        assert len(nodes) == len(set(nodes)) == xml["cases"] == 1
        assert Counter(identities.keys()) == Counter(n.split("::")[0][:-3].replace("/", ".") + "::" + n.split("::")[1] for n in nodes)
        assert not xml["errors"] and not xml["skipped"] and not gate["deselected"] and not any(gate["outcomes"].get(k, 0) for k in ("collect", "error", "skipped", "xfailed", "xpassed"))
        assert item["exit"] == proof["pytest_exit"] == gate["exit_status"] and len(proof["failures"]) == xml["failures"] == gate["outcomes"].get("failed", 0)
        assert all(f["when"] == "call" and identities[f["nodeid"].split("::")[0][:-3].replace("/", ".") + "::" + f["nodeid"].split("::")[1]].find("failure") is not None for f in proof["failures"])
        children.append({"proof": item["import_proof"], "pid": proof["pid"], "origins": origins, "cases": xml["cases"], "failures": xml["failures"], "all_integrity_checks": True})
        return proof

    for key, base in r["baselines"].items():
        use = next(x for x in r["results"] if x["baseline"] == key)
        row = by_id[use["id"]]
        proof = child(base, {"path": row["path"], "kind": "python_module", "sha256": inv[row["path"]]}, inv, sorted(row["tests"]))
        assert base["status"] == "BASELINE_PASS" and base["exit"] == 0 and not proof["failures"] and base["gate"]["outcomes"] == {"passed": 1}
    details = []
    expected_source_causes = {
        "CTX-1": ("FundingCaps.lower", "src/trader_domain/risk_money.py:1071: Inexact", "return -self.max_rate", "The second detailed-cap adverse-rate assertion calls FundingCaps.lower. Unary minus applies precision2 to .00123456789 and traps, whereas native copy_negate is exact. The first simpler-cap assertion passes beforehand."),
        "CTX-2": ("adverse_hourly_rate", "src/trader_domain/risk_money.py:1121: Inexact", "sign * capped_hourly_rate(rate, caps)", "The first adverse-rate assertion operand multiplies valid short sign by detailed Decimal rate under precision2 and traps. Native sign*Fraction avoids ambient rounding."),
        "CTX-3": ("venue_position_cap", "src/trader_domain/risk_money.py:1417: Inexact", "caps.max_open_interest_share * caps.open_interest", "Both funding assertions pass; the actual valid cap call traps on .123456789*987.654321 under precision2. Native Fraction product121.932631112635269 permits exact subsequent floor-to-step and independent oracle."),
        "CTX-4": ("ceiling_issues", "src/trader/config/consistency.py:165: Inexact", "fee_cap > ceiling * BPS_PER_UNIT", "The valid fee/view comparison traps while converting .001000000001 to bps under precision2. Native Fraction comparison observes cap10.000000011 above exact ceiling10.00000001 and returns one contradiction."),
    }
    for item in r["results"]:
        row = by_id[item["id"]]
        prepared = bundle["prepared_ready_rows"][item["id"]]
        assert item["base_sha256"] == row["base_sha256"] == prepared["original_sha256"] == inv[item["path"]]
        assert item["mutant_sha256"] == row["candidate_mutant_sha256"] == prepared["mutant_sha256"]
        expected = dict(inv)
        expected[item["path"]] = item["mutant_sha256"]
        proof = child(item, {"path": item["path"], "kind": "python_module", "sha256": item["mutant_sha256"]}, expected, sorted(row["tests"]))
        base = r["baselines"][item["baseline"]]["proof"]
        assert proof["collected_nodeids"] == base["collected_nodeids"] == row["primary_nodes"] == item["primary_nodes"]
        assert proof["profile"] == base["profile"] and proof["effective_test_settings"] == base["effective_test_settings"]
        assert item["exit"] == 1 and item["status"] == "INFRA" and len(proof["failures"]) == 1
        fail = proof["failures"][0]
        scope, frame, expression, cause = expected_source_causes[row["origin"]["id"]]
        assert fail["when"] == "call" and fail["exception_type"] == "Inexact" and fail["message"] == "[<class 'decimal.Inexact'>]" and fail["actual_assertion"] is False
        assert "decimal.Inexact" in fail["longrepr"] and frame in fail["longrepr"] and expression in fail["longrepr"]
        assert "context.prec = 2" in fail["longrepr"] and "context.traps[Inexact] = True" in fail["longrepr"]
        recovery_file = item["import_proof"].removesuffix(".imports.json") + ".recovery.json"
        recovery = read(RUN / recovery_file)
        assert recovery["id"] == item["id"] and recovery["bundle_sha256"] == r["bundle_sha256"] and recovery["path"] == item["path"]
        assert recovery["original_sha256"] == item["base_sha256"] and recovery["mutant_sha256"] == item["mutant_sha256"]
        assert recovery["restored"] and recovery["whole_inventory_restored"] and item["byte_exact_restored"] and item["whole_private_inventory_restored"] and sha(RUN / recovery["backup"]) == item["base_sha256"]
        details.append({"id": item["id"], "origin": row["origin"], "path": item["path"], "scope": scope, "base_sha256": item["base_sha256"], "mutant_sha256": item["mutant_sha256"], "pristine_GREEN_baseline_group": item["baseline"], "actual_original_named_node": fail["nodeid"], "actual_call_class": "decimal.Inexact", "actual_message": fail["message"], "actual_raw_failure": fail, "independent_precise_cause": cause, "valid_original_inputs": row["forecast"]["expected_precise_native_cause"]["valid_inputs"], "raw_status_preserved": "INFRA", "actual_assertion_preserved": False, "later_numeric_equality_assertion_not_claimed_completed": True, "manual_exact_row_semantic_qualification_proposed": True, "no_blanket_Inexact_qualification": True, "backup_sha256": sha(RUN / recovery["backup"]), "recovery_sha256": raw_pins[recovery_file], "raw_pins": {k: raw_pins[item[k]] for k in ("import_proof", "gate_report", "junit_file", "log")}, "root_qualification_and_acceptance_pending": True, "reviewer_acceptance_credit": 0})
    assert len(pids) == len(set(pids)) == 6
    assert raw_pins == {p.name: sha(p) for p in RUN.iterdir() if p.is_file()}
    receipt = {"status": "INDEPENDENT_CTX4_CURRENT_NATIVE_RAW_REVIEW_CLOSED_EXACT_CALL_CAUSES_PROPOSED", "issues": [], "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "source_proposal_sha256": sha(PACK / "review.json"), "catalogue_sha256": sha(PACK / "catalogue.json"), "bundle_sha256": sha(BUNDLE / "bundle.json"), "counts": {"physical_original_CTX_trials": 4, "GREEN_baselines": 2, "current_baseline_cases": 2, "actual_call_Inexact": 4, "strict_AssertionError_kills": 0, "exact_row_semantic_proposals": 4, "held_after_raw_review": 0, "source_files_restored": 1257, "accepted16_replayed": 0, "acceptance_credit_granted_by_reviewer": 0}, "trials": details, "child_integrity_checks": children, "raw_artifact_sha256": raw_pins, "launcher_sha256": sha(launcher_path), "helper_sha256": sha(Path(__file__)), "raw_classifier_policy_changed": False, "limits": "All4 original rawINFRA/actual_assertionfalse remain byte-exact. Only the exact valid original native financial context-independence calls, the pinned edits/inputs/frames and actual decimal.Inexact message are proposed for root manual qualification. No import/setup error or unrelated decimal signal qualifies. The raised operands prevent later equalities; no completed assertion is fabricated. No historical336f kill is donated; this is fresh current CEF raw proof, not whole H4/Phase4 acceptance.", "reviewer_activity": {"project_imports_tests_mutants_Docker_process_polls": 0, "source_Git_Handoff_or_raw_edits": 0}}
    OUT.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "sha256": sha(OUT), "counts": receipt["counts"]}))


if __name__ == "__main__":
    audit()
