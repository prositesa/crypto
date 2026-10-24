"""Independent saved OWN20 native artifacts audit; starts no source/test/container work."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import traceback
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024/h4-execution"
HERE = BASE / "packs/own20"
RUN = BASE / "runs/OWN20-0431127"
BUNDLE = BASE / "bundles/OWN20-0431127"
EXPECTED_HEAD = "0431127aa1b6b7889d03898bb63f9b39ac77c50a"
EXPECTED_BUNDLE = "d78496fecab2420bc5ea8797eb6ecdfaddf53233b8bb00248bc6daa89963a755"
# Populated only after independent read of actual terminal primary failures.
# Empty means the audit must explicitly retain pending causal review/zero credit.
MANUAL_PRIMARY_REVIEWS = {
    "H4-OWN-01": {"file": "test_hardening_bypass.py", "line": 253, "statement": "assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)", "witness": "CALC_FAILURE", "causality": "Removing evaluator working-entry exclusion loses the exact POSITION_CONFLICT admission contract; independent verifier still safely refuses as CALC_FAILURE. Contract kill only, not an unsafe-approval claim."},
    "H4-OWN-02": {"file": "test_hardening_bypass.py", "line": 253, "statement": "assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)", "witness": "CALC_FAILURE", "causality": "Removing evaluator reserved-leg exclusion loses the exact POSITION_CONFLICT admission contract; independent verifier still safely refuses as CALC_FAILURE. Contract kill only."},
    "H4-OWN-03": {"file": "test_hardening_bypass.py", "line": 271, "statement": "assert caught.verdict.decision is VerdictDecision.REJECTED", "witness": "APPROVED_CLIPPED", "causality": "The test deliberately bypasses evaluator target checks after an approved positive. Removing verifier reserved-leg check admits the split leg; actual decision becomes APPROVED_CLIPPED at the designated REJECTED assertion."},
    "H4-OWN-04": {"file": "test_hardening_bypass.py", "line": 271, "statement": "assert caught.verdict.decision is VerdictDecision.REJECTED", "witness": "APPROVED_CLIPPED", "causality": "Same independent-verifier control isolates the working-entry exclusion. Actual split working leg becomes APPROVED_CLIPPED when its verifier check is replaced by True."},
    "H4-OWN-05": {"file": "test_hardening_bypass.py", "line": 362, "statement": "assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)", "witness": "CALC_FAILURE", "causality": "Evaluator held-position replacement exclusion omission loses exact POSITION_CONFLICT while verifier retains safe CALC_FAILURE refusal. Exact admission-contract kill."},
    "H4-OWN-06": {"file": "test_hardening_bypass.py", "line": 373, "statement": "assert _codes(caught) == (RiskCode.CALC_FAILURE,)", "witness": "LIMIT_RISK_PER_TRADE", "causality": "With evaluator intentionally bypassed, removing only verifier held-is-None predicate loses its independent CALC_FAILURE refusal; actual reasons become sizing/limit codes. Direct verifier-boundary contract assertion."},
    "H4-OWN-07": {"file": "test_hardening_bypass.py", "line": 362, "statement": "assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)", "witness": "CALC_FAILURE", "causality": "Changing sole target equality to membership permits another resting entry through evaluator, losing its exact POSITION_CONFLICT contract; independent safe refusal remains. No unsafe-approval claim."},
    "H4-OWN-09": {"file": "test_hardening_bypass.py", "line": 362, "statement": "assert _codes(answer) == (RiskCode.POSITION_CONFLICT,)", "witness": "CALC_FAILURE", "causality": "Removing reserved replacement exclusion loses exact POSITION_CONFLICT for a second reserved replacement; verifier still safely refuses. Contract kill."},
    "H4-OWN-10": {"file": "test_hardening_arithmetic.py", "line": 521, "statement": "assert pool.pool_cost.use(D(2)) == expected", "witness": "Fraction(999999999901, 5000000000)", "causality": "Whole inverse margin floor undercharges the native quantum. Actual199.9999999802 differs from independent literal200.0000000102, before any audit formatting assertion."},
    "H4-OWN-11": {"file": "test_hardening_arithmetic.py", "line": 506, "statement": "assert pool.max_quantity == 3", "witness": "assert Decimal('2') == 3", "causality": "Ceiling each unit before multiplication overcharges three exactly funded inverse contracts; actual pool maximum2 instead of literal3. Precise resource accounting, not an unsafe-admission claim."},
    "H4-OWN-12": {"file": "test_hardening_arithmetic.py", "line": 521, "statement": "assert pool.pool_cost.use(D(2)) == expected", "witness": "Fraction(5000000001, 25000000)", "causality": "Rounding the fee together with native margin overcharges required cost; actual200.00000004 violates independently derived200.0000000102."},
    "H4-OWN-13": {"file": "test_hardening_arithmetic.py", "line": 521, "statement": "assert pool.pool_cost.use(D(2)) == expected", "witness": "Fraction(2000000000101, 10000000000)", "causality": "Charging the fee once instead of per amount undercharges two-contract cost by1e-10, caught by exact Fraction/literal cost assertion."},
    "H4-OWN-14": {"file": "test_hardening_arithmetic.py", "line": 521, "statement": "assert pool.pool_cost.use(D(2)) == expected", "witness": "Fraction(1000000000001, 5000000000)", "causality": "Omitting collateral index from USD native quantum changes exact whole-margin charge; source index3 and literal expected cost isolate this conversion fault."},
    "H4-OWN-15": {"file": "test_hardening_arithmetic.py", "line": 506, "statement": "assert pool.max_quantity == 3", "witness": "assert Decimal('9') == 3", "causality": "Omitting margin collateral-index conversion undercharges each inverse contract and reports maximum9 instead of exactly funded3."},
    "H4-OWN-16": {"file": "test_hardening_arithmetic.py", "line": 506, "statement": "assert pool.max_quantity == 3", "witness": "assert Decimal('2') == 3", "causality": "Strict affordability comparison excludes the exact equality at three contracts; direct maximum2 versus3 assertion isolates the search boundary."},
    "H4-OWN-17": {"file": "test_hardening_arithmetic.py", "line": 506, "statement": "assert pool.max_quantity == 3", "witness": "assert Decimal('4') == 3", "causality": "Returning one grid step beyond the affordable lower frontier reports4 instead of3; independent same test proves cost at4 exceeds300."},
    "H4-OWN-21": {"file": "test_hardening_arithmetic.py", "line": 504, "statement": "assert _third_coin_pool_oracle(case, D(3)) == 300", "witness": "Fraction(15000000003, 50000000)", "causality": "Independent approval cash helper is called by the test wrapper with raw inputs. Per-contract rather than whole-order ceiling returns300.00000006 instead of literal300."},
    "H4-OWN-22": {"file": "test_hardening_arithmetic.py", "line": 520, "statement": "assert _third_coin_pool_oracle(case, D(2)) == expected", "witness": "Fraction(5000000001, 25000000)", "causality": "Rounding fee into collateral quantum in the independent approval helper overcharges cost200.00000004 versus independent literal200.0000000102."},
    "H4-OWN-23": {"file": "test_cash_verifier_cost.py", "line": 191, "statement": "with pytest.raises((TypeError, ValueError), match=r\"exact|constraint\"):", "witness": "DID NOT RAISE any of (TypeError, ValueError)", "causality": "Removing original Fraction gcd canonicality check admits deliberately unreduced2/2 before copying. Actual call-phase DID NOT RAISE witnesses lost validation; no import/runtime exception credit."},
    "H4-OWN-24": {"file": "test_cash_verifier_cost.py", "line": 191, "statement": "with pytest.raises((TypeError, ValueError), match=r\"exact|constraint\"):", "witness": "DID NOT RAISE any of (TypeError, ValueError)", "causality": "Removing exact integer slot type check admits a deliberately bool numerator before copying. Actual call-phase DID NOT RAISE isolates strict original-field validation."},
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def matches(actual, expected):
    return actual == expected or actual.startswith(expected + "[")


def scopes(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + "." + child.name if prefix else child.name
            yield name, child
        yield from scopes(child, name)


def edit(original, row):
    text = original.decode("utf-8")
    application = row["application"]
    first, end = 0, len(text)
    if application["scope"] is not None:
        nodes = [node for name, node in scopes(ast.parse(text)) if name == application["scope"]]
        assert len(nodes) == 1
        node = nodes[0]
        lines = text.splitlines(keepends=True)
        start = min([node.lineno, *(item.lineno for item in getattr(node, "decorator_list", ()))])
        first, end = sum(map(len, lines[:start - 1])), sum(map(len, lines[:node.end_lineno]))
    body = text[first:end]
    assert body.count(application["old"]) == 1
    return (text[:first] + body.replace(application["old"], application["new"], 1) + text[end:]).encode("utf-8")


def main():
    terminal = RUN / "host-result.json"
    # The helper itself is not to be run until root reports terminal artifacts.
    if not terminal.is_file():
        raise SystemExit("No terminal artifact; audit not run and no receipt written")
    output = HERE / "mv14-runtime-review.json"
    if output.exists():
        raise SystemExit("Preserve existing independent receipt; never overwrite it")
    pins = {}

    def raw(path):
        value = path.read_bytes()
        pins[str(path)] = sha(value)
        return value

    def read(path):
        return json.loads(raw(path))

    def evidence(name):
        path = RUN / name
        assert isinstance(name, str) and not Path(name).is_absolute() and path.resolve().is_relative_to(RUN.resolve())
        return path

    report = {"schema": "own20-independent-native-audit-v1", "tests_started": 0, "project_imports": 0, "Docker_calls": 0, "mutant_executions": 0, "phase_acceptance": False, "fresh_accepted_kill_credit": 0, "manual_primary_reviews": MANUAL_PRIMARY_REVIEWS}
    try:
        bundle_raw = raw(BUNDLE / "bundle.json")
        assert sha(bundle_raw) == EXPECTED_BUNDLE
        bundle = json.loads(bundle_raw)
        assert bundle["source_head"] == EXPECTED_HEAD and bundle["purpose"] == "h4"
        for name, pin in bundle["harness_sha256"].items():
            assert Path(name).name == name and sha(raw(BUNDLE / name)) == pin
        manifest = read(BUNDLE / "source-manifest.json")
        pack = read(BUNDLE / "catalogue.json")
        host, request = read(terminal), read(RUN / "host-request.json")
        launch = read(RUN / "launch-spec.json")
        native = read(RUN / "results.json")
        assert host["inner"] == native
        assert host["source_head"] == native["source_head"] == manifest["head"] == pack["source_head"] == EXPECTED_HEAD
        assert host["source_unchanged"] is True and native["source_unchanged"] is True
        assert host["source_files_after"] == request["source_files_before"] == manifest["files"]
        assert len(manifest["files"]) == 1257
        assert native["bundle_sha256"] == request["bundle_sha256"] == EXPECTED_BUNDLE
        assert native["catalogue_sha256"] == request["catalogue_sha256"] == bundle["catalogue_sha256"]
        assert request["network"] == "none" and request["pull"] == "never"
        assert request["per_test_timeout"] <= 300 and request["pack_timeout"] <= 7200
        assert request["image_id"] == bundle["image_id"]
        assert launch["user"] == "1000:1000" and launch["memory_limit"] == "4g"
        assert launch["environment"]["PYTHONUTF8"] == "1" and launch["environment"]["PYTHONHASHSEED"] == "1" and launch["environment"]["HYPOTHESIS_PROFILE"] == "gate"
        assert all(any("target=" + target in mount and "readonly" in mount for mount in launch["mounts"]) for target in ("/src", "/harness"))
        assert native["native_runtime"]["platform"] == "linux" and native["native_runtime"]["machine"] == "x86_64"
        assert "3.14.8" in native["native_runtime"]["python"]
        ready = {row["id"]: row for row in pack["mutations"] if row["status"] == "READY"}
        blocked = [row for row in pack["mutations"] if row["status"] != "READY"]
        selected = request["selected_ids"]
        assert len(ready) == len(selected) == len(set(selected)) == 20
        assert set(ready) == set(selected) and native["selected_ids"] == selected
        report["selection"] = {"ready_selected": 20, "selected_ids": selected, "blocked_zero_credit": [{"id": row["id"], "status": row["status"], "disposition": row["disposition"]} for row in blocked]}
        private = native.get("private_postinstall_inventory", {})
        assert all(private.get(name) == pin for name, pin in manifest["files"].items())
        source = Path(bundle["source"])
        assert sha(raw(Path(bundle["source_archive"]))) == bundle["source_archive_sha256"]
        assert native["snapshot"]["files"] == 1257 and native["snapshot"]["skipped"] == 0
        assert native["locks"] == {name: manifest["files"][name] for name in ("requirements.lock", "requirements-dev.lock")}
        for setup in native["preparation"]:
            assert setup["exit"] == 0 and not setup["unexpected_live_processes"]
            raw(evidence(setup["log"]))
        assert len(native["preparation"]) == 4
        for name, pin in manifest["files"].items():
            assert sha((source / name).read_bytes()) == pin
        source_before = {name: sha((source / name).read_bytes()) for name in manifest["files"]}
        profile = {"name": "gate", "max_examples": 500, "derandomize": True, "database_is_none": True, "deadline_is_none": True}
        pids = []

        def trial(data, targets, target, expected_sha, baseline=None):
            proof = read(evidence(data["import_proof"]))
            gate = read(evidence(data["gate_report"]))
            xml_path = evidence(data["junit_file"])
            xml_raw = raw(xml_path)
            raw(evidence(data["log"]))
            assert proof == data["proof"] and gate == data["gate"]
            assert proof["configured"] and proof["finished"] and not proof["integrity_errors"]
            assert proof["version"] == "3.14.8" and proof["platform"] == "linux" and proof["machine"] == "x86_64"
            assert proof["ignore_environment"] == 0 and proof["utf8_mode"] == 1 and proof["hash_seed"] == "1"
            assert proof["profile"] == profile
            assert proof["pytest_exit"] == gate["exit_status"] == data["exit"]
            assert data["exit"] in {0, 1} and not data["unexpected_live_processes"]
            assert not proof["bytecode_before_imports"] and not proof["bytecode_after_tests"]
            assert proof["pid"] == data["pid"] == data["process_group"]
            pids.append(proof["pid"])
            nodes = proof["collected_nodeids"]
            assert nodes and len(nodes) == len(set(nodes)) and gate["deselected"] == 0
            expected_inventory = dict(private)
            expected_inventory[target["path"]] = expected_sha
            target_proofs = [proof["target_before"], proof["target_after"]]
            for item in target_proofs:
                assert item["path"] == "/work/" + target["path"] and item["sha256"] == expected_sha and item["kind"] == target["target_kind"]
            for field in ("module_origins_before", "module_origins"):
                for name, origin in proof[field].items():
                    if "path" not in origin:
                        assert origin["namespace_paths"] and all(value.startswith("/work/") for value in origin["namespace_paths"])
                        continue
                    path = origin["path"]
                    assert path.startswith("/work/")
                    assert expected_inventory[path.removeprefix("/work/")] == origin["sha256"]
                if target["target_kind"] == "python_module":
                    name = proof["target_before"]["module"]
                    assert proof[field][name] == {"path": "/work/" + target["path"], "sha256": expected_sha}
            xml = ET.fromstring(xml_raw)
            cases = list(xml.iter("testcase"))
            assert len(cases) == len(nodes)
            xml_nodes = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
            assert sorted(xml_nodes) == sorted(nodes)
            assert not any(case.findall("error") or case.findall("skipped") for case in cases)
            assert not any(gate["outcomes"].get(name, 0) for name in ("collect", "error", "skipped", "xfailed", "xpassed"))
            xml_failures = [(node, failure) for node, case in zip(xml_nodes, cases) for failure in case.findall("failure")]
            failures = proof["failures"]
            assert len(xml_failures) == len(failures) == gate["outcomes"].get("failed", 0)
            assert sorted(node for node, _ in xml_failures) == sorted(item["nodeid"] for item in failures)
            label = data["import_proof"].removesuffix(".imports.json")
            child = read(evidence(label + ".request.json"))
            assert child["expected_private_inventory"] == expected_inventory and child["targets"] == targets
            argv = data["command"]
            assert argv[:2] == ["/opt/venv/bin/python", "/harness/fresh_pytest.py"]
            assert argv[2:4] == ["/evidence/" + label + ".request.json", "/evidence/" + data["import_proof"]]
            assert argv[-len(targets):] == targets
            assert "--continue-on-collection-errors" in argv and "verbosity_assertions=2" in argv and "no:cacheprovider" in argv
            if baseline is not None:
                assert sorted(nodes) == sorted(baseline["nodes"])
                assert proof["effective_test_settings"] == baseline["settings"]
            result = {"nodes": nodes, "settings": proof["effective_test_settings"], "pid": proof["pid"], "failures": failures, "JUnit_failures": len(xml_failures), "outcomes": gate["outcomes"]}
            if data["exit"] == 0:
                assert not failures and gate["outcomes"] == {"passed": len(nodes)}
                result["classification"] = "GREEN_BASELINE" if baseline is None else "SURVIVED_ZERO_CREDIT"
            else:
                assert baseline is not None and failures
                valid = all(item["when"] == "call" and (item["exception_type"] == "AssertionError" or (item["exception_type"] == "Failed" and item["message"].startswith("DID NOT RAISE"))) for item in failures)
                primaries = [item for item in failures if any(matches(item["nodeid"], expected) for expected in target["primary_nodes"])]
                markers = target["expected_assertion"]["any_message_contains"]
                intended = bool(primaries) and (not markers or any(marker in item["longrepr"] for item in primaries for marker in markers))
                infra_tokens = ("ModuleNotFoundError", "ImportError:", "SyntaxError:", "INTERNALERROR", "Error collecting")
                infrastructure = any(token in item["longrepr"] for item in failures for token in infra_tokens)
                result["classification"] = "ASSERTION_CANDIDATE_MANUAL_REVIEW_REQUIRED" if valid and intended and not infrastructure else "INFRA_OR_UNRELATED_ZERO_CREDIT"
                result["primary_failures"] = [{"nodeid": item["nodeid"], "exception_type": item["exception_type"], "message": item["message"], "longrepr_sha256": sha(item["longrepr"].encode()), "longrepr": item["longrepr"]} for item in primaries]
            return result

        baselines = {}
        for key, baseline in native["baselines"].items():
            associated = [row for row in native["results"] if row["baseline"] == key]
            if not associated:
                raise ValueError("Baseline has no executed row; terminal run incomplete")
            row = ready[associated[0]["id"]]
            baselines[key] = trial(baseline, sorted(row["tests"]), row, row["base_sha256"])
            assert baselines[key]["classification"] == "GREEN_BASELINE"
        report["baselines"] = {key: {"collected": len(value["nodes"]), "pid": value["pid"], "outcomes": value["outcomes"]} for key, value in baselines.items()}
        results = []
        for entry in native["results"]:
            row = ready[entry["id"]]
            original = (source / row["path"]).read_bytes()
            changed = edit(original, row)
            expected_sha = sha(changed)
            assert sha(original) == row["base_sha256"] == entry["base_sha256"]
            assert expected_sha == entry["mutant_sha256"] == bundle["prepared_ready_rows"][row["id"]]["mutant_sha256"]
            actual = trial(entry, sorted(row["tests"]), row, expected_sha, baselines[entry["baseline"]])
            assert all(any(matches(node, primary) for node in baselines[entry["baseline"]]["nodes"]) for primary in row["primary_nodes"])
            recovery = read(evidence(entry["import_proof"].removesuffix(".imports.json") + ".recovery.json"))
            assert recovery["id"] == row["id"] and recovery["original_sha256"] == sha(original) and recovery["mutant_sha256"] == expected_sha
            assert raw(evidence(recovery["backup"])) == original
            assert recovery["restored"] and recovery["whole_inventory_restored"] and entry["byte_exact_restored"] and entry["whole_private_inventory_restored"]
            actual.update(id=row["id"], harness_classification=entry["status"], current_source_and_mutant_pins_match=True, original_backup_byte_exact=True, restore_proofs_valid=True, manual_primary_causal_review=MANUAL_PRIMARY_REVIEWS.get(row["id"], "PENDING_ZERO_ACCEPTED_CREDIT"))
            if row["id"] in MANUAL_PRIMARY_REVIEWS:
                manual = MANUAL_PRIMARY_REVIEWS[row["id"]]
                assert len(actual.get("primary_failures", [])) == 1
                failed = actual["primary_failures"][0]
                assert manual["statement"] in failed["longrepr"] and manual["witness"] in failed["message"]
                file = failed["nodeid"].split("::", 1)[0]
                assert file.endswith("/" + manual["file"])
                assert file + ":" + str(manual["line"]) + ":" in failed["longrepr"]
                assert (source / file).read_text(encoding="utf-8").splitlines()[manual["line"] - 1].strip() == manual["statement"]
            actual["independently_qualified_assertion_kill"] = actual["classification"] == "ASSERTION_CANDIDATE_MANUAL_REVIEW_REQUIRED" and row["id"] in MANUAL_PRIMARY_REVIEWS
            if actual["classification"] == "ASSERTION_CANDIDATE_MANUAL_REVIEW_REQUIRED":
                assert entry["status"] == "KILLED_CANDIDATE"
            elif actual["classification"] == "SURVIVED_ZERO_CREDIT":
                assert entry["status"] == "SURVIVED"
            actual["failures"] = [{"nodeid": item["nodeid"], "when": item["when"], "exception_type": item["exception_type"], "message_excerpt": item["message"][:800], "longrepr_sha256": sha(item["longrepr"].encode())} for item in actual["failures"]]
            actual["primary_failures"] = [{"nodeid": item["nodeid"], "exception_type": item["exception_type"], "message_excerpt": item["message"][:800], "longrepr_sha256": item["longrepr_sha256"], "actual_assertion_lines": [line for line in item["longrepr"].splitlines() if line.startswith(">")], "failure_location": item["longrepr"].splitlines()[-1]} for item in actual.get("primary_failures", [])]
            results.append(actual)
        assert len(results) == len(selected) and {row["id"] for row in results} == set(selected)
        assert len(pids) == len(set(pids))
        assert native["private_fully_restored"] and native["completed_selected_rows"] and not (RUN / "active-mutation.json").exists()
        assert native["status"] == "COMPLETED_NEEDS_PRIMARY_REVIEW" and host["exit"] == 0 and not host["timed_out"]
        assert {name: sha((source / name).read_bytes()) for name in manifest["files"]} == source_before
        assert all(sha(Path(name).read_bytes()) == pin for name, pin in pins.items())
        qualified = sum(row["independently_qualified_assertion_kill"] for row in results)
        status = "CLOSED_INDEPENDENT_NATIVE20_ASSERTION_KILLS_NO_PHASE_ACCEPTANCE" if qualified == 20 else "RAW_RUNTIME_INTEGRITY_AUDITED_MANUAL_PRIMARY_REVIEW_PENDING"
        report.update(status=status, source_head=EXPECTED_HEAD, source_files=1257, bundle_sha256=EXPECTED_BUNDLE, all_raw_artifacts_unchanged=True, all_source_pins_unchanged=True, fresh_distinct_pytest_processes=len(pids), full_restore_proofs_valid=True, results=results, independently_qualified_actual_assertion_kills=qualified, independent_classifications=dict(Counter(row["classification"] for row in results)), native_summary=native["summary"], artifact_pins=pins, limitations="Recorded fresh-process private module hashes and restoration witnesses were independently checked against immutable originals; private container files are gone after exit, so no claim of re-reading that vanished filesystem is made. Actual candidate kills still need the explicitly recorded independent primary causal review; ordinary pass/fail is not enough. Final H4 acceptance belongs to root's complete task-list/own20/gate review.")
    except BaseException as error:
        report.update(status="INDEPENDENT_RUNTIME_AUDIT_NOT_CLOSED_ZERO_CREDIT", error=repr(error), traceback=traceback.format_exc(), artifact_pins=pins)
    with output.open("xb") as handle:
        handle.write((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps({"status": report["status"], "path": str(output), "sha256": sha(output.read_bytes()), "accepted_kill_credit": report["fresh_accepted_kill_credit"]}))


if __name__ == "__main__":
    main()
