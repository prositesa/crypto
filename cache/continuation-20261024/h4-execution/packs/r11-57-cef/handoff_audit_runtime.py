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

    import ast
    refs_checked = []
    for row in ready.values():
        for ref in row["primary_causal_review"]["references"]:
            path = ARCHIVE / "source" / ref["path"]
            assert sha(path) == ref["file_sha256"] == inv[ref["path"]]
            name = ref["selector"].split("::")[-1].split("[", 1)[0]
            nodes = [n for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
            assert len(nodes) == 1
            assert hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest() == ref["definition_ast_sha256"]
            actual_assertions = [ast.unparse(n) for n in ast.walk(nodes[0]) if isinstance(n, ast.Assert)]
            assert [ast.dump(ast.parse(value), include_attributes=False) for value in actual_assertions] == [ast.dump(ast.parse(value if isinstance(value, str) else value["source"]), include_attributes=False) for value in ref["assertions"]]
            refs_checked.append({"id": row["id"], "selector": ref["selector"], "file_sha256": sha(path), "definition_ast_sha256": ref["definition_ast_sha256"]})
    notes = {
        "C2-M11": "Removing _ledger(stored) on the duplicate answer aliases the owned ledger. Native duplicate fill and prior equality succeed; mutation of the returned Fraction/binding is followed by _snapshot -> read -> _ledger, which raises InvalidCommit chained from ReservationInputError. Equality expression is never completed. This proves a semantic detachment failure, not an import/fixture failure; strict-driver zero credit retained.",
        "C2-M12": "Tuple expression still calls _fact (validation executes), but returns caller's Dispatch event. Deliberate graph mutation changes the subsequent owned snapshot and the designated equality assertion fails. This is a valid alias-detachment mutation rather than malformed input/constructor failure.",
        "C2-M13": "Terminal input bypasses _fact copying. Valid commit and initial snapshot succeed, then caller/answer graph mutation contaminates the internal binding. Next _snapshot fails in _ledger with InvalidCommit from mismatched prior dispatch; equality does not finish. Strict-driver zero credit retained.",
        "C2-M14": "Returning transition.faults without _conflict copies lets the caller change the stored conflict graph; the contradictory-fact preservation equality assertion fails.",
        "C2-M15": "CAS loser returns stale before stamp instead of the current winner root. Actual named stamp/root equality assertion fails.",
        "C2-M16": "Removing revoke time validation permits True and -1 in the selected already-expired paths; both original named pytest.raises controls report DID NOT RAISE ReservationInputError.",
        "C2-M17": "Dropping cash holds when retained units become zero violates both expired/revoked late-dispatch whole-hold assertions; actual expected native100USDT cash hold is missing.",
        "C2-M18": "Unknown input bypasses _fact copying. Valid dispatch/unknown commit and initial snapshot succeed; graph mutation pollutes the internal binding. _snapshot -> _ledger raises InvalidCommit chained from prior-dispatch mismatch before equality. Strict-driver zero credit retained.",
        "C2-M19": "Suppressing _raised faults removes the observed contradiction/late-dispatch faults. All three designated fault-tuple assertions fail; safe refusal/state facts are tested, not an unsafe approval claim.",
        "C2-M20": "Testing expired_at_ns instead of actual EXPIRED phase wrongly revokes the late-fact/revoked commitment. All four named controls report DID NOT RAISE the intended ReservationInputError/InvalidCommit.",
        "C2-M21": "Returning original conflict objects from _raised exposes the stored fault graph; contradictory-fact preservation equality assertion fails after caller mutation.",
        "C3-M2": "Zeroing projected revision makes current-root fact revision (0,0) differ from actual ledger (1,0); both designated revision assertions fail.",
        "C3-M3": "Dispatched-reservation projection ban is disabled; both native projection and owner derivation refusal controls report DID NOT RAISE ValueError/PaperGuardUnavailable.",
        "C3-M4": "Using genesis timestamp for a later account read fails both owned corrected-clock/current-root time inequalities; direct fake-clock oracle shows a missing exactly2-second advance.",
        "C3-M5": "Replacing certified corrected reading with raw clock now loses the supported usable-clock contract. Direct account positive returns None; expired-clock negative incorrectly returns AccountState. Actual named assertions fail on both routes.",
        "C3-M6": "Discarding configured static rows from VirtualAccount.account changes the actual returned native AccountState; direct expected static-book equality fails.",
        "C3-M7": "Truncating owner's immutable static configuration removes the expected held row; two named static-book fact/row assertions fail.",
        "C3-M8": "Reusing activation timestamp rather than certified current guard time produces stale facts and admits invalidated-clock snapshot; current-root timestamp assertion and expected PaperGuardUnavailable both fail.",
        "C3-M9": "Disabling available<0 funding check allows overspent static book; designated constructor control reports DID NOT RAISE TypeError/ValueError.",
        "C3-M10": "Setting whole_cover=True changes static USD-M/COIN-M exposure accounting; both independent Fraction cash/exposure numerical assertions fail.",
        "C3-M11": "Dropping static rows only during guard_snapshot projects zero held rows; native guard fact row-count assertion fails.",
        "C3-M12": "Dropping static rows during _check_guard_model makes the existing resealed forged guard acceptable; selected negative reports DID NOT RAISE InvalidCommit. No constructor/import failure.",
        "C3-M14": "Reporting original full capital as USD-M margin_balance after buying coin collateral fails both mixed-book and inverse-row native Fraction wallet assertions.",
        "C3-M15": "Replacing predicted funding by last funding under-reserves BTCUSDT/ETHUSDT; native exact Fraction per-symbol reserve map assertion fails.",
        "C3-M17": "Removing positive isolated-margin guard accepts zero/negative declarations; both named unsound-declaration controls report DID NOT RAISE TypeError/ValueError.",
        "C3-M18": "Using entry_price as declared stop makes short and long PositionFact stop/reference values wrong; both actual Decimal assertions fail.",
        "C3-M19": "Removing own-contract coin collateral validation accepts foreign COIN-M margin; designated negative reports DID NOT RAISE TypeError/ValueError.",
        "C3-M20": "Bypassing genesis scalar validation allows forged LIVE and negative-capital genesis projections; both selected explicit refusal controls report DID NOT RAISE TypeError/ValueError.",
        "C3-M21": "Discarding static book during activation preparation produces zero expected held rows; native static guard fact assertion fails.",
        "C3-M23": "Dropping both copied canary and scope makes PAPER selection unavailable and omits SIMULATION refusal. Actual named positive note equality and negative DID NOT RAISE independently fail.",
        "C3-M24": "Removing PAPER-only copied-canary rule admits SIMULATION/BACKTEST/LIVE sources; all four selected original refusals report DID NOT RAISE ValueError/PaperGuardUnavailable.",
        "C3-M25": "Removing original SBOX_LAST declaration guard accepts a foreign canary source; named direct source refusal reports DID NOT RAISE PaperGuardUnavailable.",
        "C3-M26": "Allowing a canary scope without copied canary admits invalid source/scope pairs; both direct and SIMULATION native controls report DID NOT RAISE PaperGuardUnavailable.",
        "C3-M27": "Reading arbitrary clock.now_utc_ns rather than original corrected-bracket authority accepts unsupported clock; named refusal reports DID NOT RAISE PaperGuardUnavailable.",
        "C3-M28": "Removing pre-genesis read refusal makes the -1ns read admissible; designated original time-boundary control reports DID NOT RAISE TypeError/ValueError.",
        "C3-M29": "Keeping full USD capital while also buying COIN-M collateral double counts it; mixed/inverse exact native Fraction wallet assertions fail.",
        "C3-M30": "Dropping all held rows from account projection fails native expected long and short position tuples.",
        "C4-M01": "Suppressing guard fact age bound selects future/+1ns-stale LIVE and stale virtual facts. All three original freshness refusal assertions fail on returned facts rather than import errors.",
        "C4-M02": "Suppressing ceiling hash binding admits mismatched LIVE/virtual facts; two named selected-facts refusal assertions fail.",
        "C4-M03": "Routing LIVE through virtual selection calls a deliberately forbidden ceiling provider. Both actual native call-phase AssertionErrors are intended source-separation oracles; neither is an import/setup error.",
        "C4-M04": "Skipping PAPER copied-safe-box canary read leaves facts_reads0 instead of1; named provider read-count assertion fails.",
        "C4-M05": "Allowing SIMULATION to read live canary raises facts_reads from0 to1; named book-source read-count assertion fails.",
        "C4-M07": "Ignoring over-ceiling working values returns RiskLimitSet instead of CLASS_VIOLATION for selected LIVE-risk/PAPER-daily cases; exact result-code assertions fail.",
        "C4-M08": "Changing > to >= wrongly refuses equality to the ceiling. Both selected boundary-positive controls fail expected exact RiskLimitSet type assertion.",
        "C4-M09": "Dropping pending daily/drawdown checks returns RiskLimitSet where CLASS_VIOLATION is required; both selected pending-limit assertions fail.",
        "C4-M10": "Returning offline limits when required guard unavailable makes LIVE missing-ceiling and virtual unavailable-facts return RiskLimitSet instead of intended refusal codes; native result assertions fail.",
        "C4-M11": "Returning None for selected-view entry cap loses exact7bps; named Decimal equality assertion fails.",
        "C4-M12": "Removing current age validation admits a future/stale leverage bound; original named bound-is-unknown assertion fails.",
        "C4-M14": "Removing exact copied-canary presence parity admits a virtual source falsely claiming SBOX canary; native no-selection assertion fails.",
        "C4-M15": "Removing LIVE native leverage source loses the expected exact injected provider and valid LIVE approval; both named source-identity/positive-approval assertions fail. This is conservative loss of availability, not invented unsafe permission.",
        "C4-M16": "Removing exact authority/ref validation accepts malformed injected registration; original named control reports DID NOT RAISE TypeError.",
        "C4-M17": "One-way canary parity check admits a source that drops the copied safe-box canary; native exact facts/source/scope rejection assertion fails.",
        "C4-M18": "Expanding PAPER source read to BACKTEST calls forbidden facts source and records facts_reads1 instead of0. Both intentional native source-boundary assertions fail.",
        "C4-M20": "Dropping virtual origin source validation admits SBOX-labeled virtual facts; named no-selection assertion fails.",
        "C4-M23": "Removing per-trade clamp makes a legitimate tighter ceiling produce CALC_FAILURE instead of RiskLimitSet; exact expected positive-result assertion fails before later numerical checks. No claim later checks executed.",
        "C4-M25": "Removing probe<=initial clamp makes legitimate tighter probe policy produce CALC_FAILURE; exact expected RiskLimitSet assertion fails before later numerical checks. No claim of unsafe approval.",
        "C4-M26": "Dropping canary cross-venue scope loses PAUSE/TRADE_AT_CAP facts; both selected exact scope-enum assertions fail.",
    }
    assert set(notes) == {row["id"].removeprefix("H4-R11-") for row in rows}
    for row in rows:
        row["independent_manual_cause"] = notes[row["id"].removeprefix("H4-R11-")]
        row["independently_eligible_strict_kill"] = row["status"] == "KILLED_CANDIDATE"
        row["raw_classification_unchanged"] = True
        if row["status"] == "INFRA":
            row["review_disposition"] = "SEMANTIC_EXCEPTION_REVIEW_ZERO_CREDIT"
            row["intended_exception_qualified_name"] = "trader.risk.memory_store.InvalidCommit"
            row["chained_cause_qualified_name"] = "trader_domain.risk_reservations.ReservationInputError"
            row["semantic_trace"] = ["valid commit/duplicate read and prior snapshot", "deliberate caller/answer graph mutation", "test equality operand _snapshot(repo)", "MemoryRiskRepository.read", "_ledger original ReservationLedger validation", "_validate_item_events binding mismatch", "InvalidCommit('invalid original H1 ledger')"]
            row["credit"] = 0
    output["status"] = "CLOSED_INDEPENDENT_R11_57_RUNTIME_REVIEW_54_STRICT_3_SEMANTIC_EXCEPTION_HOLDS"
    output["independently_eligible_strict_kills"] = 54
    output["semantic_exception_zero_credit_ids"] = [row["id"] for row in rows if row["status"] == "INFRA"]
    output["native_call_failure_types"] = dict(Counter(f["exception_type"] for row in rows for f in row["all_failures"]))
    output["original_named_oracle_source_ast_refs_verified"] = refs_checked
    output["helper_sha256"] = sha(Path(__file__))
    output["restore_scope"] = "All57 original backups match frozen source hashes and all1257 inventories restored; pack did not opt into restored pytest rechecks. No claim that such rechecks ran. Baseline51 groups precede57 fresh mutant children (108 unique PIDs total)."
    output["host_launcher_exit_distinction"] = "Host/container completed exit0, no timeout/error; outer launcher exit3 truthfully indicates three strict-classifier INFRA semantic exception rows, not a failed container or source restore."
    output["H4_credit"] = "54 independently recommended strict kills; final ledger acceptance belongs to root. Three semantic exception rows remain zero credit."
    output["manual_review_limits"] = "Read exact57 original scoped payloads, actual named call traces/messages, frozen witness ASTs and source detachment validators. Intentional native provider AssertionErrors and numeric/code/identity refusals qualify; actual first failing statements constrain claims. Prior302 unmodified/unreviewed; no H4/V/Phase4 closure claimed."

    OUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": output["status"], "summary": output["summary"], "baseline_groups": len(baselines)}))


if __name__ == "__main__":
    audit()
