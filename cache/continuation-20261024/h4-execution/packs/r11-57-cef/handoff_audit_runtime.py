"""Cache-only raw artifact audit; never imports project code or runs subprocesses."""
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
H4 = ROOT / ".cache/continuation-20261024/h4-execution"
PACK = H4 / "packs/r11-57-cef"
RUN = H4 / "runs/R11-57-CEF"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"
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



def expected_mutant_sha(row):
    # Bind actual child bytes to the frozen catalogue; this is not a new semantic review.
    raw = (ARCHIVE / "source" / row["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == row["base_sha256"]
    text = raw.decode("utf-8")
    app = row["application"]
    if app["scope"] is None:
        scoped, prefix, suffix = text, "", ""
    else:
        import ast
        found = []
        def walk(nodes, parents=()):
            for node in nodes:
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = (*parents, node.name)
                    if ".".join(name) == app["scope"]:
                        found.append(node)
                    walk(node.body, name)
        walk(ast.parse(text).body)
        assert len(found) == 1, (row["id"], app["scope"])
        node = found[0]
        lines = text.splitlines(keepends=True)
        first = min([node.lineno, *[d.lineno for d in node.decorator_list]]) - 1
        prefix = "".join(lines[:first])
        scoped = "".join(lines[first:node.end_lineno])
        suffix = "".join(lines[node.end_lineno:])
    assert scoped.count(app["old"]) == app["expected_matches"] == 1, row["id"]
    mutated = prefix + scoped.replace(app["old"], app["new"], 1) + suffix
    return hashlib.sha256(mutated.encode("utf-8")).hexdigest()


def audit():
    # Running this helper before terminal artifacts exist is refused without output mutation.
    launcher = H4 / "launchers/R11-57-CEF-result.json"
    if not launcher.exists() or not (RUN / "results.json").exists():
        raise SystemExit("Terminal R11-57 artifacts not yet available; no receipt written.")
    cat = load(PACK / "catalogue.json")
    manifest = load(ARCHIVE / "manifest.json")
    result = load(RUN / "results.json")
    host = load(RUN / "host-result.json")
    request = load(RUN / "host-request.json")
    launched = load(launcher)
    inv = manifest["files"]
    assert cat["source_head"] == result["source_head"] == manifest["head"]
    assert manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
    assert sha(ARCHIVE / "manifest.json") == cat["source_manifest_sha256"]
    assert manifest["archive_sha256"] == cat["source_archive_sha256"]
    assert sha(PACK / "catalogue.json") == result["catalogue_sha256"] == "8aebe3045a9d8b10c6a937688cfd57fa07adf5d2db3979b97aa9184d18644e87"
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
    blocked = {k: v for k, v in by_id.items() if v["status"] == "BLOCKED"}
    assert len(by_id) == len(ready) == 57 and len(equivalent) == len(blocked) == 0
    assert {k.split("-")[2] for k in ready} == {"C2", "C3", "C4"}
    assert set(result["selected_ids"]) == set(ready)
    assert len(result["results"]) == 57 and {x["id"] for x in result["results"]} == set(ready)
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
        assert item["mutant_sha256"] == expected_mutant_sha(catrow)
        reqfile = RUN / item["command"][2].split("/")[-1]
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
        baseline_entry = result["baselines"][item["baseline"]]
        baseline_request = load(RUN / baseline_entry["command"][2].split("/")[-1])
        assert baseline_request["expected_private_inventory"] == inv
        assert proof["effective_test_settings"] == baseline_entry["proof"]["effective_test_settings"]
        selector_start = next(i for i, value in enumerate(item["command"]) if value.startswith("--junitxml=")) + 1
        assert sorted(item["command"][selector_start:]) == sorted(ready[item["id"]]["tests"])
        base_selector_start = next(i for i, value in enumerate(baseline_entry["command"]) if value.startswith("--junitxml=")) + 1
        assert sorted(baseline_entry["command"][base_selector_start:]) == sorted(ready[item["id"]]["tests"])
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
        if item["status"] == "INFRA":
            assert item["id"] in {"H4-R11-C2-M11", "H4-R11-C2-M13", "H4-R11-C2-M18"}
            assert good and same_collection and xml["errors"] == xml["skips"] == 0
            assert len(failures) == 1 and failures[0]["when"] == "call"
            assert not failures[0]["actual_assertion"] and failures[0]["exception_type"] == "InvalidCommit"
            assert failures[0]["message"] == "invalid original H1 ledger"
            assert "accepted event has no matching prior dispatch" in failures[0]["longrepr"]
        rows.append({"id": item["id"], "status": item["status"], "exit": item["exit"], "pid": item["pid"], "baseline": item["baseline"], "same_collection": same_collection, "origins": len(proof.get("module_origins", {})), "xml": xml, "primary_nodes": primary, "causal_primary_failures": [{k: f.get(k) for k in ["nodeid", "when", "exception_type", "actual_assertion", "message"]} for f in causal], "all_failures": [{k: f.get(k) for k in ["nodeid", "when", "exception_type", "actual_assertion", "message"]} for f in failures], "integrity_errors": proof.get("integrity_errors", []), "restored": True})
    restored_checks = []
    assert all("restored_recheck" not in row for row in result["results"])
    assert all(not ready[row["id"]].get("recheck_restored", False) for row in result["results"])
    bundle_path = H4 / "bundles/R11-57-CEF"
    assert sha(bundle_path / "bundle.json") == result["bundle_sha256"]
    bundle = load(bundle_path / "bundle.json")
    for name, digest in bundle["harness_sha256"].items():
        assert sha(bundle_path / name) == digest
    v2 = load(H4 / "harness-v2/source-review.json")
    assert all(bundle["harness_sha256"][name] == value["sha256"] for name, value in v2["scripts"].items())
    assert 'type(exception) is pytest.fail.Exception' in (bundle_path / "fresh_pytest.py").read_text()
    assert len(process_ids) == 108 and len(baselines) == 51
    assert len(process_ids) == len(set(process_ids)), "Fresh process PID reused"
    assert dict(Counter(x["status"] for x in rows)) == result["summary"] == {"KILLED_CANDIDATE": 54, "INFRA": 3}
    assert launched["exit"] == 3 and host["exit"] == 0
    assert launched["log_sha256"] == "5da64fb8a59a030297a196acb29937c460870bcbf9afc952c07837e2aff77d91"
    assert launched["source_unchanged"] and launched["private_fully_restored"] and launched["completed_selected_rows"]
    first302 = load(H4 / "acceptance/first302.json")
    assert not set(ready) & {entry["id"] for entry in first302["kill_table"]}
    old = ROOT / ".cache/p4-impl/R11/mutations.json"
    oldrows = load(old)
    for row in ready.values():
        assert sha(old) == row["origin"]["sha256"]
        origin = oldrows[row["origin"]["row_index"]]
        assert origin["id"] == row["origin"]["id"]
        assert row["path"] == origin["path"]
        assert row["application"]["old"] == origin["old"] and row["application"]["new"] == origin["new"]
    execution = Counter()
    distinct = set()
    for item in [*result["baselines"].values(), *result["results"]]:
        distinct.update(item["proof"]["collected_nodeids"])
        xml = junit(RUN / item["junit_file"])
        execution["cases"] += xml["cases"]
        execution["failed"] += xml["failures"]
        execution["errors"] += xml["errors"]
        execution["skipped"] += xml["skips"]
        execution["passed"] += xml["cases"] - xml["failures"] - xml["errors"] - xml["skips"]

    output = {"status": "RAW_AUDIT_COMPLETE_MANUAL_CAUSAL_REVIEW_PENDING", "issues": [], "source_head": result["source_head"], "source_files": 1257, "bundle_sha256": result["bundle_sha256"], "catalogue_sha256": result["catalogue_sha256"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "launcher": launched, "eligible_attempted": 57, "distinct_case_ids": len(distinct), "execution_counts": dict(execution), "all57_byte_exact_original_payloads": True, "no_overlap_prior302_ids": True, "blocked_zero_credit": list(blocked), "original_equivalent_zero_credit": list(equivalent), "baselines": baselines, "fresh_pids": process_ids, "rows": rows, "summary": result["summary"], "restored_rechecks": restored_checks, "exact_native_pytest_fail_classifier_bundle_verified": True, "source_unchanged_and_fully_restored": True, "H4_credit": 0, "phase_acceptance": False, "acceptance_limits": "Only54 strict call-assertion candidates eligible after manual causal review; three actual call-phase semantic exceptions retain raw INFRA and zero credit pending row-specific policy review. No repeated302 or whole H4/Phase4 acceptance; no restored pytest rechecks were requested in this pack, exact byte/full inventory restoration is verified.", "raw_artifact_sha256": {p.name: sha(p) for p in sorted(RUN.iterdir()) if p.is_file()}, "reviewer_execution": "Read-only standard-library audit of retained artifacts; no project imports, test/mutant reruns, Docker or source/Git edits."}
    OUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": output["status"], "summary": output["summary"], "baseline_groups": len(baselines)}))


if __name__ == "__main__":
    audit()
