"""Cache-only raw artifact audit; never imports project code or runs subprocesses."""
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
H4 = ROOT / ".cache/continuation-20261024/h4-execution"
PACK = H4 / "packs/r10-reviewed"
RUN = H4 / "runs/R10-0431127"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE"
OUT = PACK / "handoff-runtime-review.json"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def primary_matches(node, primary):
    return node == primary or node.startswith(primary + "[")


def junit(path):
    tree = ET.parse(path).getroot()
    cases = list(tree.iter("testcase"))
    return {
        "cases": len(cases),
        "failures": sum(t.find("failure") is not None for t in cases),
        "errors": sum(t.find("error") is not None for t in cases),
        "skips": sum(t.find("skipped") is not None for t in cases),
        "identities": [t.attrib["classname"] + "::" + t.attrib["name"] for t in cases],
    }


def audit():
    # Running this helper before terminal artifacts exist is refused without output mutation.
    launcher = H4 / "launchers/R10-0431127-result.json"
    if not launcher.exists() or not (RUN / "results.json").exists():
        raise SystemExit("Terminal R10 artifacts not yet available; no receipt written.")
    cat = load(PACK / "catalogue.json")
    manifest = load(ARCHIVE / "manifest.json")
    result = load(RUN / "results.json")
    host = load(RUN / "host-result.json")
    request = load(RUN / "host-request.json")
    launched = load(launcher)
    inv = manifest["files"]
    assert cat["source_head"] == result["source_head"] == manifest["head"]
    assert manifest["head"] == "0431127aa1b6b7889d03898bb63f9b39ac77c50a"
    assert sha(ARCHIVE / "manifest.json") == cat["source_manifest_sha256"]
    assert manifest["archive_sha256"] == cat["source_archive_sha256"]
    assert sha(PACK / "catalogue.json") == result["catalogue_sha256"]
    assert result["bundle_sha256"] == request["bundle_sha256"]
    assert inv == request["source_files_before"] == host["source_files_after"]
    assert inv == result["private_postinstall_inventory"] and len(inv) == 1257
    assert result["private_fully_restored"] and result["source_unchanged"]
    assert host["source_unchanged"] and not host["timed_out"] and host["error"] is None
    assert host["inner"] == result and result["completed_selected_rows"]
    assert result["H4_credit"] == "candidate-only-needs-independent-primary-review" and not result["mutation_acceptance_complete"]
    assert request["network"] == "none" and request["pull"] == "never"
    assert result["native_runtime"]["platform"] == "linux"
    assert result["native_runtime"]["machine"] == "x86_64"
    assert result["native_runtime"]["python"].startswith("3.14.8")
    assert result["environment"]["HYPOTHESIS_PROFILE"] == "gate"
    assert result["environment"]["PYTHONDONTWRITEBYTECODE"] == "1"
    assert result["locks"] == {k: inv[k] for k in result["locks"]}
    assert all(x["exit"] == 0 and not x["unexpected_live_processes"] for x in result["preparation"])
    by_id = {x["id"]: x for x in cat["mutations"]}
    ready = {k: v for k, v in by_id.items() if v["status"] == "READY"}
    equivalent = {k: v for k, v in by_id.items() if v["status"] == "EQUIVALENT"}
    assert len(by_id) == 58 and len(ready) == 56 and len(equivalent) == 2
    assert set(equivalent) == {"H4-R10-R10-SESSION-NS-E", "H4-R10-R10-SESSION-NS-V"}
    assert set(result["selected_ids"]) == set(ready)
    assert len(result["results"]) == 56 and {x["id"] for x in result["results"]} == set(ready)
    process_ids = []
    baselines = {}
    rows = []
    profile = {"database_is_none": True, "deadline_is_none": True, "derandomize": True, "max_examples": 500, "name": "gate"}

    def child(item, expected, target_sha, baseline=False):
        proof = load(RUN / item["import_proof"])
        assert proof == item["proof"]
        assert proof["pid"] == item["pid"] and proof["cwd"] == "/work"
        assert proof["executable"] == "/opt/venv/bin/python"
        assert proof["profile"] == profile and proof["platform"] == "linux"
        assert proof["hash_seed"] == "1" and proof["utf8_mode"] == 1
        assert not item["unexpected_live_processes"]
        assert proof["bytecode_before_imports"] == []
        process_ids.append(item["pid"])
        good_import = proof.get("configured") and proof.get("finished") and not proof.get("integrity_errors")
        if good_import:
            assert proof["bytecode_after_tests"] == []
            for group in [proof["module_origins_before"], proof["module_origins"]]:
                for entry in group.values():
                    assert entry["path"].startswith("/work/")
                    assert entry["sha256"] == expected[entry["path"][6:]]
            assert proof["target_before"] == proof["target_after"]
            assert proof["target_before"]["sha256"] == target_sha
        xmlfile = RUN / item["junit_file"]
        xml = junit(xmlfile) if xmlfile.exists() else None
        return proof, xml, bool(good_import)

    for key, item in result["baselines"].items():
        proof, xml, good = child(item, inv, inv[item["proof"]["source_target"]["path"]], True)
        assert good and item["exit"] == 0 and proof["failures"] == []
        assert xml and xml["cases"] == len(proof["collected_nodeids"])
        assert xml["failures"] == xml["errors"] == xml["skips"] == 0
        assert len(set(proof["collected_nodeids"])) == len(proof["collected_nodeids"])
        baselines[key] = {"pid": item["pid"], "passed": xml["cases"], "collected_nodeids": proof["collected_nodeids"], "origins": len(proof["module_origins"])}

    for item in result["results"]:
        catrow = ready[item["id"]]
        expected = dict(inv)
        expected[item["path"]] = item["mutant_sha256"]
        assert item["base_sha256"] == catrow["base_sha256"] == inv[item["path"]]
        assert item["mutant_sha256"] == catrow["candidate_mutant_sha256"]
        reqfile = next(RUN.glob("row-" + item["id"] + "-*.request.json"))
        req = load(reqfile)
        assert req["expected_private_inventory"] == expected
        recoveryfile = next(RUN.glob("row-" + item["id"] + "-*.recovery.json"))
        recovery = load(recoveryfile)
        assert recovery["original_sha256"] == item["base_sha256"]
        assert recovery["mutant_sha256"] == item["mutant_sha256"]
        assert recovery["restored"] and recovery["whole_inventory_restored"]
        assert item["byte_exact_restored"] and item["whole_private_inventory_restored"]
        assert sha(RUN / recovery["backup"]) == item["base_sha256"]
        assert sha(ARCHIVE / "source" / item["path"]) == item["base_sha256"]
        proof, xml, good = child(item, expected, item["mutant_sha256"])
        base = baselines[item["baseline"]]
        same_collection = proof.get("collected_nodeids") == base["collected_nodeids"]
        primary = catrow["primary_nodes"]
        failures = proof.get("failures", [])
        causal = [f for f in failures if f.get("when") == "call" and f.get("actual_assertion") and any(primary_matches(f["nodeid"], n) for n in primary)]
        markers = catrow["expected_assertion"]["any_message_contains"]
        marker_ok = not markers or any(any(m in f.get("message", "") for m in markers) for f in causal)
        candidate_valid = good and same_collection and xml is not None and xml["errors"] == xml["skips"] == 0 and causal and marker_ok and item["exit"] == 1
        if item["status"] == "KILLED_CANDIDATE":
            assert candidate_valid, item["id"]
            assert all(f.get("when") == "call" and f.get("actual_assertion") for f in failures), item["id"]
        rows.append({"id": item["id"], "status": item["status"], "exit": item["exit"], "pid": item["pid"], "baseline": item["baseline"], "same_collection": same_collection, "origins": len(proof.get("module_origins", {})), "xml": xml, "primary_nodes": primary, "causal_primary_failures": [{k: f.get(k) for k in ["nodeid", "when", "exception_type", "actual_assertion", "message"]} for f in causal], "all_failures": [{k: f.get(k) for k in ["nodeid", "when", "exception_type", "actual_assertion", "message"]} for f in failures], "integrity_errors": proof.get("integrity_errors", []), "restored": True})
    assert len(process_ids) == len(set(process_ids)), "Fresh process PID reused"
    assert dict(Counter(x["status"] for x in rows)) == result["summary"]
    output = {"status": "RAW_AUDIT_COMPLETE_MANUAL_CAUSAL_REVIEW_PENDING", "issues": [], "source_head": result["source_head"], "source_files": 1257, "bundle_sha256": result["bundle_sha256"], "catalogue_sha256": result["catalogue_sha256"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "launcher": launched, "eligible_attempted": 56, "original_equivalent_zero_credit": list(equivalent), "baselines": baselines, "fresh_pids": process_ids, "rows": rows, "summary": result["summary"], "source_unchanged_and_fully_restored": True, "H4_credit": 0, "phase_acceptance": False, "acceptance_limits": "Raw candidates await independent manual named assertion review; normal-form-only and original equivalent dispositions must remain explicit. This receipt does not establish whole H4 or Phase4 acceptance.", "raw_artifact_sha256": {p.name: sha(p) for p in sorted(RUN.iterdir()) if p.is_file()}, "reviewer_execution": "Read-only standard-library audit of retained artifacts; no project imports, test/mutant reruns, Docker or source/Git edits."}
    OUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": output["status"], "summary": output["summary"], "baseline_groups": len(baselines)}))


if __name__ == "__main__":
    audit()
