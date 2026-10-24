"""Cache-only audit of completed R0-R8 children and explicitly reused baseline bytes."""
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

PACK = Path(__file__).resolve().parent
H4 = PACK.parent.parent
PROJECT = H4.parents[2]
RUN = H4 / "runs/R0-R8-205-ALL-CEF"
BUNDLE = H4 / "bundles/R0-R8-205-ALL-CEF"
ARCHIVE = PROJECT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def match(actual, primary):
    return actual == primary or actual.startswith(primary + "[")


def junit(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    return {"cases": len(cases), "failures": sum(len(c.findall("failure")) for c in cases), "errors": max(sum(len(c.findall("error")) for c in cases), sum(int(s.get("errors", 0)) for s in root.iter("testsuite"))), "skips": sum(len(c.findall("skipped")) for c in cases), "failed_identities": [c.get("classname") + "::" + c.get("name") for c in cases if c.find("failure") is not None]}


def xml_identity(node):
    parts = node.split("::")
    return parts[0].removesuffix(".py").replace("/", ".") + ("." + ".".join(parts[1:-1]) if len(parts) > 2 else "") + "::" + parts[-1]


def audit():
    terminal_path = H4 / "launchers/R0-R8-205-ALL-CEF-result.json"
    if not terminal_path.exists():
        raise SystemExit("Await root terminal notification; frozen38 child/170 baseline receipt remains unchanged.")
    prior_raw = (PACK / "handoff-incremental-review.json").read_bytes()
    assert sha(prior_raw) == "e797e6d8aea39fe6bd32a85e5c9954b0a781f74cc41b35182b970e261fd1501a"
    prior = json.loads(prior_raw)
    assert prior["completed_mutants_audited"] == 38 and prior["baseline_groups_audited"] == 170
    raw = (RUN / "results.json").read_bytes()
    result = json.loads(raw)
    cat_raw = (PACK / "catalogue.json").read_bytes()
    cat = json.loads(cat_raw)
    preparation = load(PACK / "preparation.json")
    bundle = load(BUNDLE / "bundle.json")
    request = load(RUN / "host-request.json")
    manifest_raw = (ARCHIVE / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    inv = manifest["files"]
    assert sha(cat_raw) == result["catalogue_sha256"] == bundle["catalogue_sha256"] == "da1fbf98ca2672cb427d5c7ba58a2d35fe437050b78714e8d0a6c3b35c99e6b6"
    assert sha((BUNDLE / "bundle.json").read_bytes()) == result["bundle_sha256"] == request["bundle_sha256"] == "f983e4d1e29f5711fc9ec9554609006cb939ca1bf1afad1cad3715ca0dae1f7b"
    assert result["source_head"] == cat["source_head"] == manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
    assert sha(manifest_raw) == cat["source_manifest_sha256"]
    assert len(inv) == 1257 and inv == request["source_files_before"] == result["private_postinstall_inventory"]
    assert manifest["archive_sha256"] == cat["source_archive_sha256"]
    assert result["native_runtime"]["python"].startswith("3.14.8") and result["native_runtime"]["platform"] == "linux" and result["native_runtime"]["machine"] == "x86_64"
    assert request["network"] == "none" and request["pull"] == "never" and request["per_test_timeout"] <= 300 and request["pack_timeout"] <= 7200
    assert result["environment"]["HYPOTHESIS_PROFILE"] == "gate" and result["environment"]["PYTHONDONTWRITEBYTECODE"] == "1"
    assert all(item["exit"] == 0 and not item["unexpected_live_processes"] for item in result["preparation"])
    assert result["locks"] == {name: inv[name] for name in result["locks"]}
    for name, expected in bundle["harness_sha256"].items():
        assert sha((BUNDLE / name).read_bytes()) == expected
    index = load(BUNDLE / bundle["baseline_reuse_index"]["file"])
    assert sha((BUNDLE / bundle["baseline_reuse_index"]["file"]).read_bytes()) == bundle["baseline_reuse_index"]["sha256"] == "2ec8ebbbbd097e253c2f099e2d6712627d7d4eac67382b6d7a6b583ce65b26fc"
    ready = {row["id"]: row for row in cat["mutations"] if row["status"] == "READY"}
    assert len(ready) == len(cat["mutations"]) == len(result["selected_ids"]) == 205
    assert set(ready) == set(result["selected_ids"])
    profile = {"database_is_none": True, "deadline_is_none": True, "derandomize": True, "max_examples": 500, "name": "gate"}
    pins, baselines, rows = dict(prior["raw_artifact_sha256"]), dict(prior["baselines"]), list(prior["rows"])
    process_keys = [tuple(item) for item in prior["process_identity_keys"]]
    executions, reuse_executions = Counter(prior["fresh_execution_counts"]), Counter(prior["reused_baseline_logical_counts_zero_fresh_credit"])
    distinct = {node for base in baselines.values() for node in base["nodes"]}
    distinct.update(node for row in rows for node in row["collection_difference"]["mutant_only"])
    reused_groups = list(prior["reused_group_ids"])
    prior_ids = {row["id"] for row in rows}
    for name, expected in pins.items():
        assert sha((H4 / name).read_bytes()) == expected, ("Previously reviewed raw bytes changed", name)
    assert set(baselines) == set(result["baselines"])
    for key, base in result["baselines"].items():
        assert base["status"] == "BASELINE_PASS" and base["pid"] == baselines[key]["pid"]
        assert base["proof"]["collected_nodeids"] == baselines[key]["nodes"]
    for item in result["results"]:
        if item["id"] in prior_ids:
            before = next(row for row in rows if row["id"] == item["id"])
            assert all(before[key] == item[key] for key in ("id", "status", "pid", "baseline", "path", "mutant_sha256"))
            assert before["all_failures"] == item["proof"]["failures"]

    def pinned(path):
        data = path.read_bytes()
        pins[str(path.relative_to(H4))] = sha(data)
        return data

    def child(item, expected, target_sha, baseline_key=None):
        files = {"import_proof": item["import_proof"], "gate_report": item["gate_report"], "junit_file": item["junit_file"], "log": item["log"], "request": item["command"][2].split("/")[-1]}
        data = {name: pinned(RUN / name_in_run) for name, name_in_run in files.items()}
        proof, gate, req = (json.loads(data[name]) for name in ("import_proof", "gate_report", "request"))
        xml = junit(RUN / files["junit_file"])
        assert proof == item["proof"] and gate == item["gate"] and req["expected_private_inventory"] == expected
        assert proof["pid"] == item["pid"] and proof["cwd"] == "/work" and proof["executable"] == "/opt/venv/bin/python"
        assert proof["profile"] == profile and proof["version"] == "3.14.8" and proof["platform"] == "linux" and proof["machine"] == "x86_64"
        assert proof["utf8_mode"] == 1 and proof["hash_seed"] == "1" and not proof["ignore_environment"]
        assert proof["configured"] and proof["finished"] and not proof["integrity_errors"] and not item["unexpected_live_processes"]
        assert proof["bytecode_before_imports"] == proof["bytecode_after_tests"] == []
        assert proof["source_target"] == req["target"] and proof["target_before"] == proof["target_after"]
        assert proof["target_before"]["sha256"] == proof["source_target"]["sha256"] == target_sha
        for origins in (proof["module_origins_before"], proof["module_origins"]):
            for origin in origins.values():
                if "namespace_paths" in origin:
                    assert origin["namespace_paths"] and all(path.startswith("/work/") for path in origin["namespace_paths"])
                else:
                    assert origin["path"].startswith("/work/") and origin["sha256"] == expected[origin["path"][6:]]
        nodes, failures = proof["collected_nodeids"], proof["failures"]
        assert nodes and len(nodes) == len(set(nodes)) == xml["cases"]
        assert xml["errors"] == xml["skips"] == 0 and not gate["deselected"]
        assert proof["pytest_exit"] == item["exit"] == gate["exit_status"]
        assert not any(gate["outcomes"].get(name, 0) for name in ("collect", "error", "skipped", "xfailed", "xpassed"))
        assert xml["failures"] == len(failures) == gate["outcomes"].get("failed", 0)
        assert sorted(xml["failed_identities"]) == sorted(xml_identity(f["nodeid"]) for f in failures)
        assert xml["cases"] - xml["failures"] == gate["outcomes"].get("passed", 0)
        reused = item.get("reused") is True
        origin = None
        if reused:
            assert baseline_key is not None and item["fresh_execution"] is False
            origin = item["reuse_origin"]
            group = index["groups"][baseline_key]
            assert origin["index_sha256"] == bundle["baseline_reuse_index"]["sha256"]
            assert origin["prior_pid"] == item["pid"] == group["prior_pid"] and origin["run_id"] == group["run_id"] == "R0-R8-169-CEF"
            assert group["profile"] == proof["profile"] and group["effective_test_settings"] == proof["effective_test_settings"]
            for name, value in data.items():
                assert sha(value) == origin["artifact_sha256"][name] == index["files"][group["artifacts"][name]]
                assert value == (BUNDLE / group["artifacts"][name]).read_bytes()
            reused_groups.append(baseline_key)
        run_id = origin["run_id"] if reused else "R0-R8-205-ALL-CEF"
        process_keys.append((run_id, item["pid"]))
        distinct.update(nodes)
        count = reuse_executions if reused else executions
        count.update(cases=xml["cases"], passed=xml["cases"] - xml["failures"], failed=xml["failures"], errors=xml["errors"], skips=xml["skips"])
        return proof, xml, req, origin

    for item in result["results"]:
        if item["id"] in prior_ids:
            continue
        row = ready[item["id"]]
        prepared = bundle["prepared_ready_rows"][item["id"]]
        assert row["path"] == item["path"] and row["base_sha256"] == item["base_sha256"] == prepared["original_sha256"] == inv[item["path"]]
        assert item["mutant_sha256"] == prepared["mutant_sha256"]
        expected = {**inv, item["path"]: item["mutant_sha256"]}
        proof, xml, req, origin = child(item, expected, item["mutant_sha256"])
        assert origin is None
        base = result["baselines"][item["baseline"]]
        same_collection = sorted(proof["collected_nodeids"]) == sorted(base["proof"]["collected_nodeids"])
        assert proof["effective_test_settings"] == base["proof"]["effective_test_settings"] and proof["profile"] == base["proof"]["profile"]
        assert sorted(req["targets"]) == sorted(row["tests"]) == sorted(baselines[item["baseline"]]["selectors"])
        failures = proof["failures"]
        causal = [f for f in failures if f["when"] == "call" and f["actual_assertion"] and any(match(f["nodeid"], primary) for primary in row["primary_nodes"])]
        strict = same_collection and item["exit"] == 1 and bool(causal) and all(f["when"] == "call" and f["actual_assertion"] for f in failures)
        markers = row["expected_assertion"]["any_message_contains"]
        strict = strict and (not markers or any(marker in f["longrepr"] for marker in markers for f in causal))
        strict = strict and not any(token in f["longrepr"] for f in failures for token in ("ModuleNotFoundError", "ImportError:", "SyntaxError:", "INTERNALERROR", "Error collecting"))
        if item["status"] == "KILLED_CANDIDATE":
            assert strict, item["id"]
        recovery = json.loads(pinned(RUN / (item["import_proof"].removesuffix(".imports.json") + ".recovery.json")))
        assert recovery["original_sha256"] == item["base_sha256"] and recovery["mutant_sha256"] == item["mutant_sha256"]
        assert recovery["restored"] and recovery["whole_inventory_restored"] and item["byte_exact_restored"] and item["whole_private_inventory_restored"]
        assert sha(pinned(RUN / recovery["backup"])) == item["base_sha256"]
        rows.append({"id": item["id"], "status": item["status"], "pid": item["pid"], "baseline": item["baseline"], "path": item["path"], "target_kind": row["target_kind"], "mutant_sha256": item["mutant_sha256"], "same_collection": same_collection, "collection_difference": {"baseline_only": sorted(set(base["proof"]["collected_nodeids"]) - set(proof["collected_nodeids"])), "mutant_only": sorted(set(proof["collected_nodeids"]) - set(base["proof"]["collected_nodeids"]))}, "strict_primary_call_valid": bool(strict), "causal_primary_failures": causal, "all_failures": failures, "xml": xml, "per_row_original_and_whole_private_restore": True, "raw_classification_unchanged": True})
    assert len(process_keys) == len(set(process_keys)), "PID repeated within the same native run"
    by_id = {row["id"]: row for row in rows}
    aliases = []
    for group in preparation["duplicate_aliases"]:
        actual = by_id.get(group["canonical"])
        for alias in group["originals"]:
            witnesses = []
            for primary in alias["primary_nodes"]:
                collected = [] if actual is None else [n for n in baselines[actual["baseline"]]["nodes"] if match(n, primary)]
                failed = [] if actual is None else [f for f in actual["all_failures"] if f["when"] == "call" and f["actual_assertion"] and match(f["nodeid"], primary)]
                witnesses.append({"primary": primary, "actual_collected_children": collected, "actual_named_call_failures": failed, "status": "PENDING_TRIAL" if actual is None else "DIRECT_CALL_FAILURE" if failed else "COLLECTED_POSITIVE_CONTROL_STILL_PASSING" if collected else "MISSING_WITNESS"})
            aliases.append({"canonical": group["canonical"], "original_alias": alias["id"], "witnesses": witnesses, "original_alias_has_actual_named_failure": any(w["actual_named_call_failures"] for w in witnesses), "extra_distinct_credit": 0})
    terminal = terminal_path.exists() and result.get("completed_selected_rows") is True and result.get("source_unchanged") is True and result.get("private_fully_restored") is True
    final = None
    if terminal:
        host, launched = load(RUN / "host-result.json"), load(terminal_path)
        assert host["inner"] == result and host["error"] is None and not host["timed_out"]
        assert host["source_unchanged"] and host["source_files_after"] == inv
        assert len(rows) == 205 and set(by_id) == set(ready) and not (RUN / "active-mutation.json").exists()
        assert launched["source_unchanged"] and launched["private_fully_restored"] and launched["completed_selected_rows"]
        final = {"host_exit": host["exit"], "launcher": launched, "all1257_source_private_restored": True, "host_inner_equals_raw": True, "no_active_journal": True}
    output = {"status": "RAW_TERMINAL205_REVIEW_MANUAL_CAUSAL_CLOSURE_PENDING" if terminal else "INCREMENTAL_SAVED_R0_R8_REVIEW_TERMINAL_AND_WHOLE_RESTORE_PENDING", "source_head": manifest["head"], "source_files": 1257, "bundle_sha256": result["bundle_sha256"], "catalogue_sha256": result["catalogue_sha256"], "result_snapshot_sha256": sha(raw), "original_rows": 206, "selected_payload_trials": 205, "baseline_groups_audited": len(baselines), "reused_baseline_groups": len(reused_groups), "fresh_baseline_groups": len(baselines) - len(reused_groups), "reused_group_ids": reused_groups, "fresh_execution_counts": dict(executions), "reused_baseline_logical_counts_zero_fresh_credit": dict(reuse_executions), "distinct_case_count_including_reused_evidence": len(distinct), "process_identity_keys": process_keys, "completed_mutants_audited": len(rows), "pending_ids": sorted(set(ready) - set(by_id)), "summary": dict(Counter(row["status"] for row in rows)), "baselines": baselines, "rows": rows, "canonical_json_original_witnesses": aliases, "source_sensitive_actual_failures": [row for row in rows if row["target_kind"] != "python_module"], "semantic_exception_holds_zero_automatic_credit": [row for row in rows if row["status"] == "INFRA"], "terminal_proof": final, "raw_artifact_sha256": pins, "helper_sha256": sha(Path(__file__).read_bytes()), "H4_credit": 0, "phase_acceptance": False, "limits": "Raw saved child evidence only;33 exact old GREEN baseline groups remain reused/not fresh execution. No prior mutants rerun. Source-text candidates need actual named scanner/graph assertions, not arbitrary compile/import failure. Original canonical_json aliases require their own named failures; passing controls remain explicitly passing. Semantic call exceptions remain raw INFRA/zero automatic credit pending narrow manual cause review. No source/static review replay, tests, process polling, project imports, Git or shared docs edits."}
    assert terminal, "Final receipt requires host terminal/full source/private restore"
    output["reused_frozen_review"] = {"path": "handoff-incremental-review.json", "sha256": sha(prior_raw), "children": 38, "baseline_groups": 170, "raw_pins_unchanged": True, "new_children_audited_here": len(rows) - 38}
    name = "handoff-runtime-review.json"
    (PACK / name).write_bytes((json.dumps(output, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps({"receipt": name, "sha256": sha((PACK / name).read_bytes()), "status": output["status"], "baselines": len(baselines), "reused": len(reused_groups), "mutants": len(rows), "summary": output["summary"]}))


if __name__ == "__main__":
    audit()
