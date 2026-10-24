"""Independent terminal-artifact audit; no subprocess or project-module imports."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
H4 = ROOT / ".cache/continuation-20261024/h4-execution"
PACK = H4 / "packs/r11-semantic-42-observation"
RUN = H4 / "runs/R11-SEMANTIC-42-OBSERVATION"
BUNDLE = H4 / "bundles/R11-SEMANTIC-42-OBSERVATION"
ARCHIVE = H4.parent / "linux-archives/P4-H4-041-BOUNDARY"
OUT = PACK / "kr4-runtime-review.json"
EXPECTED_BUNDLE = "46835bd7ace42e074535a678a23b7006b51d44fdad501e8a41b04e6c77a3e77a"
EXPECTED_CAT = "93ce36b7d05936420ce3ec130c8f948462ea65a51a36e377d92640b0832c14dd"
PROFILE = {"name": "gate", "max_examples": 500, "derandomize": True, "database_is_none": True, "deadline_is_none": True}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def match(node, selector):
    return node == selector or node.startswith(selector + "[")


def xml_id(node):
    bits = node.split("::")
    return bits[0][:-3].replace("/", ".") + ("." + ".".join(bits[1:-1]) if len(bits) > 2 else "") + "::" + bits[-1]


def xml_report(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    identities = {n.attrib["classname"] + "::" + n.attrib["name"]: {"failure": n.find("failure") is not None, "error": n.find("error") is not None, "skipped": n.find("skipped") is not None} for n in cases}
    return {"missing": False, "cases": len(cases), "failures": sum(len(c.findall("failure")) for c in cases), "errors": max(sum(len(c.findall("error")) for c in cases), sum(int(s.get("errors", 0)) for s in root.iter("testsuite"))), "skipped": sum(len(c.findall("skipped")) for c in cases)}, identities


# Independent diagnoses written after reading actual proof longrepr, target edit,
# current CEF function bodies and the designated test call/fixture.
NOTES = {
    "C3-M13": ("NATIVE_BOUNDARY_CONTRACT", "The unchanged initialized account fixture steps its owned clock back1ms within tolerance. account must return None without publishing. Removing the before-genesis guard instead calls virtual_account_state with an earlier now; native _read_time raises ValueError. The account() operand raises before the isNone assertion completes."),
    "C3-M16": ("NATIVE_VALID_CONSTRUCTOR_CONTRACT", "The original test constructs a valid SHORT static position whose loss-side stop lies above entry. Forcing long=True in the native DTO rejects that valid row as a long stop. ValueError is inside the named test call, not collection/import/model startup; the later profit-stop refusal assertions are not reached."),
    "C3-M31": ("MIXED_API_ASSERTION_AND_OUTPUT_INDEX", "Replacing the native static rows by positions=() drops a real owned USD-M position. Derived guard open_count literal(1,0) actually fails as(0,0); the other original assertion's positions[0] operand raises IndexError because that same native result is empty. No completed equality assertion is claimed for the latter."),
    "C4-M13": ("NATIVE_BOUNDARY_CONTRACT", "Original negative input deliberately offers valid virtual facts from another book and requires UNKNOWN selection. Removing origin.book equality allows them into GuardSelection, whose own invariant raises ValueError('selected facts belong to this book and its ceiling view') instead. This is a changed public selection/refusal contract, not an invalid imported fixture."),
    "C4-M19": ("NATIVE_OPTIONAL_PORT_CONTRACT", "LIVE with ceilings and an absent optional facts source is an admitted boundary case that must return UNKNOWN. Removing the None guard dereferences live_facts.facts inside read_guard and leaks AttributeError. Actual baseline handles this exact absent source successfully."),
    "C4-M30": ("NATIVE_TYPED_BOUNDARY_CONTRACT", "The original untyped dict bound must be treated as unknown. Removing exact GuardLeverageBound filtering makes leverage_bound dereference dict.key and leaks AttributeError in the named isNone operand. This is the intended negative port-boundary input, not an injected import error."),
    "H5A-M4": ("MIXED_NATIVE_ASSERTIONS_AND_SOURCE_STRUCTURE", "Removing the independent lab-book gate makes resealed LAB_ASSUMED_ARMED approvals on PAPER/LIVE actually verifyTrue; both named behavioral assertions fail. The retained source-order test also raises list.index ValueError because its required lab-gate AST statement disappeared. Structural failure is distinct from the two actual native verifier assertion kills."),
    "H5A-M8": ("MIXED_NATIVE_ASSERTIONS_AND_SOURCE_STRUCTURE", "Guarding the independent lab-book check by policy.fast bypasses it in the original nonFAST case. Two behavioral verifier assertions actually accept LAB_ASSUMED_ARMED incorrectly. Wrapping the required top-level gate also removes the statement sought by the retained AST ordering test, causing exact list.index ValueError; preserve the mixed union."),
    "H5A-TSV1": ("MIXED_NATIVE_ASSERTIONS_AND_SOURCE_STRUCTURE", "Wrapping the lab-book native gate in ifFalse bypasses it; two actual resealed PAPER/LIVE behavioral assertions fail. The independent structural test cannot find the required top-level gate and raises list.index ValueError. No need to infer a behavioral result from that structural exception because native assertions are present."),
    "F1-M14": ("NATIVE_TYPED_BOUNDARY_CONTRACT", "Original rederived_native_amount deliberately passes a copied dict where only a checked OpeningCashRequirement is allowed, inside expected ValueError. Removing exact type refusal dereferences copied.expected_release_sha256 and leaks AttributeError. The public negative API boundary is valid in the GREEN baseline; no private malformed producer is substituted."),
    "F1-M18": ("MIXED_CURRENT_FRESHNESS_API_AND_ASSERTION", "The later epoch's book terms must judge freshness. Using original terms makes the valid looser epoch falsely stale and raises BookError on BTCUSDT last price; the tighter epoch incorrectly succeeds and gives actual DID NOT RAISE ValueError. Both original parameter directions ran; no freshness guard is relaxed or cost result invented."),
    "C5-M22": ("NATIVE_TYPED_CLOCK_REFUSAL_CONTRACT", "The original unavailable owned clock must produce CollectorUnavailable. Deleting _pin's native type/nonnegative check propagates None into guard selection, which instead raises ValueError('now_utc_ns and max_age_ns are nonnegative integers'). Exact public typed refusal changed in call phase; not a harness clock failure."),
    "R-M02": ("NATIVE_INV20_REDUCTION_AVAILABILITY", "The unchanged CLOSE fixture has a real held position and deliberately unusable owned clock. INV20 reduction needs the native reduction moment and must still complete. Replacing it with _pin leaks CollectorUnavailable instead of returning the reducing packet; the future result assertions never execute."),
    "F-M02": ("NATIVE_FEE_MODEL_ISOLATION_CONTRACT", "LIVE must never bind the available PAPER local fee model. Removing the book gate binds that local model alongside the live observation-age policy, so native EvaluationPolicy validation raises ValueError. The original LIVE packet is valid and returns safely without the local model in baseline."),
    "F-M03": ("NATIVE_FEE_MODEL_ISOLATION_CONTRACT", "CLOSED and UNAVAILABLE owner configurations must not provide a local fee model. Removing availability filtering binds it into the captured observation-age policy and raises native EvaluationPolicy ValueError for both unchanged parameters. This is mutant-produced policy incoherence, not fixture setup failure."),
    "F-M06": ("NATIVE_FEE_MODEL_ISOLATION_CONTRACT", "An active local configuration of another book must not bind its fees. Deleting view.book filtering creates the same local-model/observation-age contradiction at native EvaluationPolicy construction. The original negative cross-book case is handled in GREEN baseline."),
    "C6-M26": ("NATIVE_RUNTIME_SETTINGS_IDENTITY_CONTRACT", "A valid unrelated non-limit row must leave REGISTRY_DEFAULT limit status. Inspecting every settings version instead of LIMIT_KEYS falsely selects USER_SET, and the real composition identity fence rejects the otherwise same runtime/settings as other settings. This demonstrates the native limit-status source contract, not a preexisting mismatch."),
    "C6-M34": ("NATIVE_RUNTIME_SETTINGS_IDENTITY_CONTRACT", "The original valid runtime and settings share the same explicit risk-limit row. Hardcoding max_risk_per_trade_fraction to.005 changes the assembled limit numbers; the existing native identity fence rejects that changed composition before the later collector assertions. No source root is donated."),
    "C5-M23": ("NATIVE_UNAVAILABLE_PRODUCER_HANDLING", "The original StageA fixture deliberately raises NativeStageAUnavailable and requires the collector to fall back to its owned clock. Reraising instead of returning None leaks that exact intentionally injected producer exception into _collect. The real baseline handles it successfully; not a missing installed dependency."),
    "C6-M12": ("NATIVE_RUNTIME_SETTINGS_IDENTITY_CONTRACT", "The exact USER_SET runtime/settings row must compose. Replacing USER_SET by REGISTRY_DEFAULT changes the assembled native status, causing the existing identity check to reject it as other settings. This is the mutant's incorrect status on valid original settings, not original fixture incompatibility."),
    "C6-M20": ("NATIVE_PUBLIC_COMPOSITION_CONTRACT", "Original PAPER and SIMULATION compositions omit an injected instrument source and rely on OwnedInstruments over the runtime's own hub. Replacing the default by instruments=None reaches the actual collector port validator and raises TypeError in both valid build_risk_engine calls. No native engine verdict is claimed past that construction failure."),
    "C6-M22": ("MIXED_RELEASE_ASSERTION_AND_MUTANT_DEPENDENT_FIXTURE_IO", "Dropping trader/risk from the release sources changes the running-tree release hash, and its independent oracle assertion actually fails. The other original test copies sources using the altered list, so it no longer creates trader/risk before writing notes.txt: exact FileNotFoundError occurs in the TEST CALL, not tmp_path/setup. That helper-IO consequence is recorded separately and is not advertised as a native filesystem defect."),
    "C7-M06": ("NATIVE_INV20_DETERMINISTIC_LOCK_TIMEOUT", "Original native collector starts an entry and waits until its depth read actually holds admission; it then requires CLOSE to complete while the entry remains stalled. Mutant adds admission to the reduction branch. The actual traceback blocks inside asyncio.Lock.__aenter__ in RiskEngine.evaluate and the test's10s wait_for cancels it; this is a deterministic deadlock at the edited branch, not driver/test-install timeout."),
    "C7-M15": ("NATIVE_TYPED_AUDIT_FAILURE_CONTRACT", "The original tap intentionally raises OSError('disk full') and requires repository.commit to wrap it as AuditWriteError without swapping. Removing the wrapper leaks the injected OSError through MemoryRiskRepository._write_tap. No real disk exhaustion is alleged; no later swap/equality assertion is fabricated."),
    "C8-REDUCTION-LOCK": ("NATIVE_INV20_DETERMINISTIC_LOCK_TIMEOUT", "The test holds admission itself and supplies a widening that now tightens, requiring recheck to publish reduction without taking the entry lock. Mutant disables the early reduction path; raw recheck frame waits at asyncio.Lock.__aenter__ until the test's5s wait_for cancels it. Original prior approval and source collection succeed before this deliberate lock boundary."),
    "C9A-G3-UNAVAILABLE": ("NATIVE_TYPED_STATISTICS_REFUSAL", "The original whole-book statistics producer deliberately signals NativeStageAUnavailable. Removing its CollectorUnavailable translation leaks the fixture's exact producer exception during collect_book. The original expected typed refusal works in the GREEN baseline; no module import is unavailable."),
    "C9A-G3-MOMENT": ("MIXED_NATIVE_MOMENT_ASSERTION_AND_CLOCK_REFUSAL", "Book statistics own the captured moment. Replacing stage_a.now by _pin gives an actual (earlier,1read) vs(later,0reads) assertion failure. In the independent native virtual static-book portfolio case the otherwise unused clock is deliberately unusable, so the same wrong new read leaks CollectorUnavailable. No forged timestamp or input is introduced."),
    "C9A-P-UNCONFIGURED": ("NATIVE_UNCONFIGURED_BOOK_REFUSAL", "The original negative SIMULATION book is unconfigured and must be refused through the portfolio's typed API. Removing snapshotNone handling dereferences None.stamp when calling the real exact collector. Actual valid baseline handles the same API input; the leaked AttributeError is not a missing fixture file."),
    "C9A-P-TYPES": ("NATIVE_TYPED_SCOPE_REFUSAL", "The original negative scope tuple is deliberately passed through the public Portfolio boundary and must get its defined typed refusal. Removing exact book/scope type validation lets it reach equity_for_sizing, which dereferences tuple.venues and leaks AttributeError. This is an intended negative API-boundary test, not malformed module state."),
    "RV-P-BOOK-CONST": ("NATIVE_EXACT_BOOK_STAMP_CONTRACT", "The recovered original named metrics-read-asked-book test genuinely runs on this source and passes baseline for SIMULATION. Hardcoding PAPER passes the SIMULATION snapshot stamp to the real collector, which correctly rejects the mismatched book with CollectorUnavailable('the book moved since its stamp'). It is not an actual concurrent source movement or historical-node donation."),
    "P415-POLICY": ("NATIVE_RESUME_RESULT_CARDINALITY", "The original transient/market-loss rigs advance exactly to the injected policy's cool-off. Replacing that policy by None makes the real ResumeDriver return zero resumed results instead of exactly one; direct unpack of .resumed raises ValueError. This is actual API result cardinality failure, not a native financial exception nor a completed later equality assertion."),
    "P415-GUARD-FACTS": ("STRICT_NAMED_NATIVE_ASSERTION", "Removing guard facts changes the native safe-box resume refusal from no matching unconsumed safe-box resume in this scope to human-only trip requires safe-box record. Seven original human-only trip cases actually fail their pytest.raises regex assertion; proof actual_assertion=True. Raw candidate is strict and independently meaningful; this does not claim a successful later unsafe resume."),
    "P415-ATTEMPTS": ("NATIVE_RESUME_RESULT_CARDINALITY", "The real repository deliberately loses1 or3 publication races; original bounded retry rereads latest state and returns one resume. Mutating attempts to1 instead returns empty .resumed, observed by exact tuple unpack ValueError in both unchanged cases. The race is injected inside the original test call after valid setup, not a harness race."),
    "P415-AUDIT-RAISES": ("NATIVE_UNAUDITED_RESUME_FAILURE_HANDLING", "The original spy intentionally refuses tap append, repository wraps it as AuditTapRefused, and driver must keep the trip/journal rather than raise. Removing the driver's catch leaks AuditTapRefused through run. Actual chain includes the intended tap-spy AuditWriteError; it is not real disk or install IO."),
    "P415-JOURNAL-RAISES": ("NATIVE_FAILING_JOURNAL_HANDLING", "After the intentional tap refusal, the original test journal also deliberately raises RuntimeError('the journal refused the failure'). Removing suppression leaks that exact call-time test journal exception instead of returning the held trip and counting it. Original baseline survives both injected failures; no actual journal-storage incident is claimed."),
    "P415-STORE-TAP": ("MIXED_NATIVE_AUDIT_ASSERTION_AND_MISSING_OUTPUT_INDEX", "Inverting tapped-is-notNone skips the real audit tap while still publishing. The unaudited-resume held-list assertion actually fails empty vs3held; seven other original resume cases index missing rig.tap.records[0] and raise IndexError. Record-array absence is the intended missing native audit output, not an incomplete test-install fixture."),
    "P415-STORE-REFUSE-ENGAGE": ("NATIVE_AUDITED_ENGAGEMENT_CARDINALITY", "Original commit units have one correct audited engagement per trip and must publish. Doubling engaged[event.trip_id] makes the native event cardinality check reject those otherwise valid units with AuditWriteError for engage and engage-and-release. No completed committed-state assertion follows the raised call."),
    "P415-STORE-PER-SLOT": ("NATIVE_SCOPE_SPECIFIC_RESUME_CONTRACT", "Original one safe-box act legitimately clears a stop in two distinct venue states. Replacing(scope,trip_id) by(None,trip_id) collapses the slot cardinality, and the driver rejects the resulting native store inconsistency as ResumeRefusedError. This is the exact multi-slot contract regression on a valid original act."),
    "P415-STORE-STALE": ("NATIVE_STATE_UNIT_REPLAY_CONTRACT", "Original first audited transition publishes once and the exact replay must return Stale. Removing the epoch fence reprocesses it against the changed trip set and leaks AuditWriteError instead. The original first commit succeeds; the exception arises in the replay operand of the Stale assertion, not an initial invalid unit."),
    "G1-W01": ("MIXED_NATIVE_WIRING_ASSERTIONS_AND_E2E_LOOKUP", "Disabling the default bound leaves collector.virtual_leverage empty. Both PAPER/SIMULATION direct wiring list(bounds)==[book] assertions actually fail; both original E2E functions also actually fail at dict(...)[book] with exact RiskBook KeyError. E2E reaches no evaluate/approval/reservation assertion after that missing-source lookup. Both original IDs' named witnesses fail, but one complete payload yields at most one distinct credit; E2E alias adds0."),
    "G1-W06": ("NATIVE_CLOSED_ENGINE_COMPOSITION", "The original runtime deliberately has no registered guard; a closed engine must still build. Removing guard-is-notNone tries to build PaperLeverageBound over None, and its actual native constructor raises TypeError. Baseline composes the same unavailable-guard runtime without opening entry."),
    "G1-M20": ("NATIVE_BOUND_RANGE_REFUSAL_CONTRACT", "The original derived bound moment is deliberately one beyond signed-int64 and must be translated to PaperLeverageUnavailable. Catching ZeroDivisionError instead of ValueError leaks actual pydantic ValidationError at GuardLeverageBound.as_of_utc_ns less_than_equal with input9223372036854775808. That exact original negative clock-bound test succeeds in baseline."),
}


def audit():
    if sys.argv[1:] != ["--terminal-confirmed"]:
        raise SystemExit("Root terminal notification and explicit --terminal-confirmed are required.")
    if OUT.exists():
        raise SystemExit("Independent receipt already exists; refusing silent overwrite.")
    cat = read(PACK / "catalogue.json")
    bundle = read(BUNDLE / "bundle.json")
    manifest = read(ARCHIVE / "manifest.json")
    result = read(RUN / "results.json")
    host = read(RUN / "host-result.json")
    request = read(RUN / "host-request.json")
    launcher_path = H4 / "launchers/R11-SEMANTIC-42-OBSERVATION-result.json"
    launcher = read(launcher_path)
    inv = manifest["files"]
    issues = []

    def check(condition, obligation, detail=None):
        if not condition:
            issues.append({"obligation": obligation, "detail": detail})
        return bool(condition)

    check(sha(PACK / "catalogue.json") == sha(BUNDLE / "catalogue.json") == EXPECTED_CAT, "actual frozen observation catalogue")
    check(sha(BUNDLE / "bundle.json") == result["bundle_sha256"] == request["bundle_sha256"] == EXPECTED_BUNDLE, "actual frozen bundle")
    check(result["catalogue_sha256"] == request["catalogue_sha256"] == EXPECTED_CAT, "actual run catalogue identity")
    check(cat["source_head"] == bundle["source_head"] == manifest["head"] == result["source_head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79", "exact current CEF source head")
    check(sha(ARCHIVE / "manifest.json") == cat["source_manifest_sha256"] == bundle["source_manifest_sha256"] == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630", "immutable CEF manifest")
    check(cat["source_archive_sha256"] == manifest["archive_sha256"] == bundle["source_archive_sha256"], "immutable source ZIP identity")
    check(inv == request["source_files_before"] == host["source_files_after"] == result["private_postinstall_inventory"] == bundle["source_files"] and len(inv) == 1257, "full1257 original/installed/restored inventories")
    check(all(sha(ARCHIVE / "source" / path) == expected for path, expected in inv.items()), "full1257 current immutable source hashes")
    check(all(sha(BUNDLE / p) == expected for p, expected in bundle["harness_sha256"].items()), "frozen complete harness byte pins")
    check(host["inner"] == result and host.get("exit") == 0 and not host.get("timed_out") and host.get("error") is None, "terminal host success/artifact identity")
    check(host["source_unchanged"] and result["source_unchanged"] and result["private_fully_restored"] and result["completed_selected_rows"], "all selected trials terminal and source restored")
    check(result["status"] == launcher["status"] == "COMPLETED_NEEDS_PRIMARY_REVIEW" and launcher["exit"] == 3, "terminal strict classifier result preserved")
    check(result["summary"] == launcher["summary"] == {"INFRA": 41, "KILLED_CANDIDATE": 1}, "raw41infra/1candidate unchanged")
    check(request["network"] == "none" and request["pull"] == "never" and request["image_id"] == bundle["image_id"], "offline fixed native image")
    check(result["native_runtime"]["platform"] == "linux" and result["native_runtime"]["machine"] == "x86_64" and result["native_runtime"]["python"].startswith("3.14.8"), "native Linux Python3.14.8")
    check(result["environment"]["HYPOTHESIS_PROFILE"] == "gate" and result["environment"]["PYTHONDONTWRITEBYTECODE"] == "1", "profile/environment retained")
    check(result["locks"] == {p: inv[p] for p in ("requirements.lock", "requirements-dev.lock")}, "both exact dependency locks")
    check(len(result["preparation"]) == 4 and all(x["exit"] == 0 and not x["unexpected_live_processes"] for x in result["preparation"]), "four successful offline preparation commands")
    check(not (RUN / "active-mutation.json").exists() and not result["mutation_acceptance_complete"] and not host["acceptance_complete"], "no pending mutation journal/automatic acceptance")
    by_id = {r["id"]: r for r in cat["mutations"]}
    check(len(by_id) == 42 and {i.removeprefix("H4-R11-") for i in by_id} == set(NOTES), "exact42 reviewed original faults")
    check(cat["observation_only"] and cat["original_semantic_obligations"] == 43, "explicit original43 observation-only obligations")
    check(set(request["selected_ids"]) == set(result["selected_ids"]) == set(by_id) and len(result["results"]) == 42 and not result["ready_unselected"], "all42 selected exactly once")
    artifact_pins = {p.name: sha(p) for p in RUN.iterdir() if p.is_file()}
    child_checks = []
    fresh_pids = []

    def child(item, expected, target, selectors, reused=False):
        start = len(issues)
        proof = read(RUN / item["import_proof"])
        gate = read(RUN / item["gate_report"])
        xml, identities = xml_report(RUN / item["junit_file"])
        label = item.get("id", item["import_proof"])
        reqname = item["import_proof"].removesuffix(".imports.json") + ".request.json"
        req = read(RUN / reqname)
        check(proof == item["proof"] and gate == item["gate"] and xml == item["junit"], "rawproof/gate/XML independently match saved result", label)
        check(req["expected_private_inventory"] == expected and req["target"] == target and req["targets"] == selectors, "complete child inventory/target/original selectors", label)
        check(proof["pid"] == item["pid"] and proof["cwd"] == "/work" and proof["executable"] == "/opt/venv/bin/python", "fresh native child root", label)
        if not reused:
            fresh_pids.append(item["pid"])
        check(proof["profile"] == PROFILE and proof["version"] == "3.14.8" and proof["platform"] == "linux" and proof["machine"] == "x86_64" and proof["hash_seed"] == "1" and proof["utf8_mode"] == 1, "actual gate profile/runtime", label)
        check(proof["configured"] and proof["finished"] and not proof["integrity_errors"] and not item["unexpected_live_processes"] and proof["bytecode_before_imports"] == proof["bytecode_after_tests"] == [], "no integrity/bytecode/process leaks", label)
        check(proof["source_target"] == target and proof["target_before"] == proof["target_after"] and proof["target_before"]["sha256"] == target["sha256"], "actual target bytes retained across child", label)
        origins = 0
        target_imported = False
        for group in (proof["module_origins_before"], proof["module_origins"]):
            for name, origin in group.items():
                origins += 1
                if "namespace_paths" in origin:
                    check(bool(origin["namespace_paths"]) and all(p == "/work" or p.startswith("/work/") for p in origin["namespace_paths"]), "private project namespace roots", [label, name])
                else:
                    p = origin.get("path", "")
                    check(p.startswith("/work/") and expected.get(p[6:]) == origin.get("sha256"), "every actual project module origin hash", [label, name])
                    target_imported |= p == "/work/" + target["path"] and origin["sha256"] == target["sha256"]
        check(target_imported, "actual edited producer imported from correct native bytes", label)
        nodes = proof["collected_nodeids"]
        check(nodes and len(nodes) == len(set(nodes)) == xml["cases"] and Counter(identities.keys()) == Counter(xml_id(n) for n in nodes), "actual unique collection/XML identities", label)
        check(xml["errors"] == xml["skipped"] == 0 and not gate["deselected"] and not any(gate.get("outcomes", {}).get(k, 0) for k in ("error", "collect", "skipped", "xfailed", "xpassed")), "zero setup/collection/import errors/skips", label)
        failures = proof["failures"]
        check(proof["pytest_exit"] == gate["exit_status"] == item["exit"] and xml["failures"] == len(failures) == gate["outcomes"].get("failed", 0), "actual exits/failure counts", label)
        check(all(f["when"] == "call" and identities.get(xml_id(f["nodeid"]), {}).get("failure") for f in failures), "all observed failures are actual test calls", label)
        check((RUN / item["log"]).stat().st_size > 0, "saved actual raw child log", label)
        child_checks.append({"label": label, "pid": item["pid"], "reused_baseline": reused, "origins_before_and_after": origins, "cases": xml["cases"], "failures": xml["failures"], "all_integrity_checks_pass": len(issues) == start})
        return proof, gate, xml

    baselines = {}
    for key, item in result["baselines"].items():
        used = [by_id[r["id"]] for r in result["results"] if r["baseline"] == key]
        check(bool(used), "baseline group actually supports selected faults", key)
        selectors = sorted(used[0]["tests"])
        check(all(sorted(r["tests"]) == selectors and r["path"] == used[0]["path"] for r in used), "exact baseline grouping", key)
        target = {"path": used[0]["path"], "kind": used[0]["target_kind"], "sha256": inv[used[0]["path"]]}
        reused = not item.get("fresh_execution", True)
        proof, gate, xml = child(item, inv, target, selectors, reused)
        check(item["status"] == "BASELINE_PASS" and item["exit"] == 0 and not proof["failures"] and xml["failures"] == 0 and gate["outcomes"].get("passed") == xml["cases"], "genuine GREEN unchanged valid original fixtures", key)
        if reused:
            reuse = item["reuse_origin"]
            prior = H4 / "runs" / reuse["run_id"]
            check(sha(prior / "results.json") == reuse["prior_results_sha256"], "reused baseline original result pin", key)
            check(read(prior / "results.json")["baselines"][key]["proof"] == proof, "copied baseline proof equals its original native proof", key)
            for field, pin in reuse["artifact_sha256"].items():
                name = reqname = item["import_proof"].removesuffix(".imports.json") + ".request.json" if field == "request" else item[field]
                check(sha(RUN / name) == sha(prior / name) == pin, "all five reused raw baseline artifacts identical", [key, field])
            check(sha(BUNDLE / bundle["baseline_reuse_index"]["file"]) == reuse["index_sha256"] == bundle["baseline_reuse_index"]["sha256"], "frozen reuse registry pin", key)
        baselines[key] = {"fresh_execution": not reused, "passed": xml["cases"], "selectors": selectors, "pid": item["pid"], "reuse_origin": item.get("reuse_origin"), "raw_files_sha256": {field: artifact_pins[item[field]] for field in ("import_proof", "gate_report", "junit_file", "log")}}

    # Reconstruct only source text in memory, never compile/import/execute candidates.
    function_records = {}
    source_pins = {}

    def function(path, name):
        key = path + "::" + name
        if key in function_records:
            return key
        src = ARCHIVE / "source" / path
        source_pins[path] = sha(src)
        check(source_pins[path] == inv[path], "actual immutable source/oracle byte pin", path)
        text = src.read_text(encoding="utf-8")
        found = {}

        def walk(node, prefix=""):
            for n in ast.iter_child_nodes(node):
                if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    q = prefix + n.name
                    found[q] = n
                    walk(n, q + ".")

        walk(ast.parse(text))
        node = found[name]
        first = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        function_records[key] = {"path": path, "name": name, "file_sha256": inv[path], "first_line": first, "end_line": node.end_lineno, "source": "".join(text.splitlines(keepends=True)[first-1:node.end_lineno]), "ast_sha256": digest(ast.dump(node))}
        return key

    rows = []
    for item in result["results"]:
        start = len(issues)
        row = by_id[item["id"]]
        prepared = bundle["prepared_ready_rows"][item["id"]]
        base = result["baselines"][item["baseline"]]
        check(item["base_sha256"] == row["base_sha256"] == prepared["original_sha256"] == inv[item["path"]] and item["path"] == row["path"], "actual original target pin", item["id"])
        check(item["mutant_sha256"] == row["candidate_mutant_sha256"] == prepared["mutant_sha256"], "actual original scoped mutant byte identity", item["id"])
        text = (ARCHIVE / "source" / row["path"]).read_text(encoding="utf-8")
        app = row["application"]
        source_part = text
        begin, end = 0, len(text)
        if app["scope"] is not None:
            ref = function(row["path"], app["scope"])
            rec = function_records[ref]
            lines = text.splitlines(keepends=True)
            begin, end = sum(map(len, lines[:rec["first_line"]-1])), sum(map(len, lines[:rec["end_line"]]))
            source_part = text[begin:end]
        check(source_part.count(app["old"]) == 1, "exact1 current scoped original edit anchor", item["id"])
        altered = text[:begin] + source_part.replace(app["old"], app["new"], 1) + text[end:]
        check(digest(altered) == item["mutant_sha256"], "independent whole changed-source hash from original declared application", item["id"])
        expected = dict(inv)
        expected[item["path"]] = item["mutant_sha256"]
        target = {"path": row["path"], "kind": row["target_kind"], "sha256": item["mutant_sha256"]}
        proof, gate, xml = child(item, expected, target, sorted(row["tests"]))
        check(proof["profile"] == base["proof"]["profile"] and proof["effective_test_settings"] == base["proof"]["effective_test_settings"] and sorted(proof["collected_nodeids"]) == sorted(base["proof"]["collected_nodeids"]), "same exact baseline/mutant collection and effective settings", item["id"])
        check(item["primary_nodes"] == row["primary_nodes"], "actual original primary union preserved", item["id"])
        primary_outcomes = []
        for primary in row["primary_nodes"]:
            nodes = [n for n in proof["collected_nodeids"] if match(n, primary)]
            failed = [f for f in proof["failures"] if match(f["nodeid"], primary)]
            check(bool(nodes), "every original named primary collected", [item["id"], primary])
            path, name = primary.split("::", 1)
            ref = function(path, name.split("[", 1)[0])
            primary_outcomes.append({"primary": primary, "collected_nodes": nodes, "actually_failed_nodes": [f["nodeid"] for f in failed], "actual_assertion_failure_nodes": [f["nodeid"] for f in failed if f["actual_assertion"]], "actual_nonassertion_call_failure_nodes": [f["nodeid"] for f in failed if not f["actual_assertion"]], "merely_collected_no_failed_call": not failed, "source_function": ref})
        failures = proof["failures"]
        designated = [f for f in failures if any(match(f["nodeid"], p) for p in row["primary_nodes"])]
        check(item["exit"] == 1 and designated and all(f["when"] == "call" for f in failures), "actual designated original call failure on valid GREEN baseline", item["id"])
        strict = all(f["actual_assertion"] for f in failures)
        check((item["status"] == "KILLED_CANDIDATE") == strict, "original unchanged assertion-only classifier disposition", item["id"])
        recovery_name = item["import_proof"].removesuffix(".imports.json") + ".recovery.json"
        recovery = read(RUN / recovery_name)
        check(recovery["id"] == item["id"] and recovery["path"] == item["path"] and recovery["bundle_sha256"] == EXPECTED_BUNDLE and recovery["original_sha256"] == item["base_sha256"] and recovery["mutant_sha256"] == item["mutant_sha256"], "exact trial recovery manifest", item["id"])
        check(recovery["restored"] and recovery["whole_inventory_restored"] and item["byte_exact_restored"] and item["whole_private_inventory_restored"] and sha(RUN / recovery["backup"]) == item["base_sha256"], "actual whole source restoration and native backup bytes", item["id"])
        classification, reason = NOTES[item["id"].removeprefix("H4-R11-")]
        if "TIMEOUT" in classification:
            check(item["seconds"] < request["per_test_timeout"] and "in __aenter__" in failures[0]["longrepr"] and "TimeoutError" == failures[0]["exception_type"], "deterministic native lock/test-wait timeout distinct from driver timeout", item["id"])
        parsed_failures = []
        for failure in failures:
            trace = failure["longrepr"]
            parsed_failures.append({**failure, "longrepr_sha256": digest(trace), "actual_source_frames": [s for s in trace.splitlines() if re.search(r"(?:src/|tests/).*\.py:\d+", s)], "no_completed_assertion_claimed_when_actual_assertion_false": not failure["actual_assertion"], "exception_qualified_module_capture_limitation": "fresh proof records exact exception __name__ and str only; use full rendered traceback/source class for qualified identity where present, not an invented captured __module__"})
        rows.append({"id": item["id"], "origin": row["origin"], "raw_status_unchanged": item["status"], "raw_exit": item["exit"], "target": target, "original_base_sha256": item["base_sha256"], "application": app, "baseline": item["baseline"], "baseline_was_GREEN_and_identical_collection": True, "native_classification": classification, "independent_valid_fixture_causal_review": reason, "actual_failures": parsed_failures, "all_original_primary_outcomes": primary_outcomes, "strict_actual_assertion_candidate": strict, "manual_semantic_qualification_proposed": not strict and len(issues) == start, "manual_policy_bound_to_this_exact_row_original_fault_named_nodes_class_message_and_trace_only": True, "proposed_resolution": "INDEPENDENT_STRICT_CANDIDATE_VALIDATED" if strict and len(issues) == start else "MANUAL_ROW_SPECIFIC_CONTRACT_QUALIFICATION_PROPOSED" if len(issues) == start else "HELD_INTEGRITY_OR_AUTHORITY_FINDING", "root_acceptance_required": True, "raw_files_sha256": {field: artifact_pins[item[field]] for field in ("import_proof", "gate_report", "junit_file", "log")}, "recovery_file_sha256": artifact_pins[recovery_name], "restoration_verified": True, "native_credit_granted_by_reviewer": 0})

    check(len(fresh_pids) == len(set(fresh_pids)), "fresh current-run PIDs unique; reused prior-container PIDs explicitly separate")
    check(len(baselines) == 38 and sum(not b["fresh_execution"] for b in baselines.values()) == 2 and result["baseline_reuse"]["fresh_groups"] == 36, "38GREEN groups/36fresh+2reused")
    check(Counter(r["raw_status_unchanged"] for r in rows) == Counter(result["summary"]), "all42 original raw dispositions preserved")
    originals_path = ROOT / ".cache/p4-impl/R11/mutations.json"
    original_rows = read(originals_path)
    check(sha(originals_path) == "7bf7218d008aa3065872f9fc65c88fc21d697d29b15a3e68c70057e60d01290a", "original468 R11 authority")
    original_map = {r["id"]: r for r in original_rows}
    aliases = []
    for alias in cat["aliases"]:
        trial = next(r for r in result["results"] if r["id"] == alias["canonical"])
        members = []
        for ident in alias["original_ids"]:
            original = original_map[ident.removeprefix("H4-R11-")]
            outcomes = []
            for selector in original["tests"]:
                collected = [n for n in trial["proof"]["collected_nodeids"] if match(n, selector)]
                failed = [f for f in trial["proof"]["failures"] if match(f["nodeid"], selector)]
                check(collected and failed, "each original alias named witness actually fails, not merely collected", [ident, selector])
                outcomes.append({"selector": selector, "collected": collected, "actual_failed_nodes": [f["nodeid"] for f in failed], "actual_assertion_nodes": [f["nodeid"] for f in failed if f["actual_assertion"]], "actual_call_exception_nodes": [f["nodeid"] for f in failed if not f["actual_assertion"]]})
            members.append({"original_id": ident, "original_tests": original["tests"], "actual_named_witness_outcomes": outcomes})
        aliases.append({**alias, "actual_original_outcomes": members, "distinct_payload_trials": 1, "extra_distinct_credit": 0})
    check(len(aliases) == 1 and aliases[0]["original_ids"] == ["H4-R11-G1-W01", "H4-R11-G1-W01-E2E"], "one exact two-origin payload alias only")
    functions_path = PACK / "kr4-native-source-and-oracles.json"
    functions_path.write_text(json.dumps({"source_pins": source_pins, "functions": function_records}, indent=2) + "\n", encoding="utf-8")
    for p, expected in source_pins.items():
        check(sha(ARCHIVE / "source" / p) == expected, "reviewed sources remain unchanged", p)
    raw_pins_after = {p.name: sha(p) for p in RUN.iterdir() if p.is_file()}
    check(artifact_pins == raw_pins_after, "all raw terminal artifacts byte-unchanged throughout review")
    resolved = len(rows) if not issues else sum(r["proposed_resolution"] != "HELD_INTEGRITY_OR_AUTHORITY_FINDING" for r in rows)
    output = {"status": "INDEPENDENT42_RAW_REVIEW_CLOSED_ROW_SPECIFIC_MANUAL_QUALIFICATION_PROPOSED" if not issues else "RAW_REVIEW_FINDINGS_NO_ACCEPTANCE", "issues": issues, "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "bundle_sha256": EXPECTED_BUNDLE, "catalogue_sha256": EXPECTED_CAT, "counts": {"physical_trials": 42, "original_obligations": 43, "raw_statuses": result["summary"], "GREEN_baseline_groups": 38, "fresh_baselines": 36, "reused_baselines": 2, "baseline_case_executions_in_saved_groups": sum(b["passed"] for b in baselines.values()), "resolved_causal_contracts_proposed": resolved, "held": 42-resolved, "strict_actual_assertion_candidates": sum(r["strict_actual_assertion_candidate"] for r in rows), "manual_semantic_proposals": sum(r["manual_semantic_qualification_proposed"] for r in rows), "alias_extra_unique_credit": 0, "native_acceptance_credit_granted_by_reviewer": 0}, "baseline_groups": baselines, "rows": rows, "original_alias_outcomes": aliases, "child_integrity_checks": child_checks, "native_classification_counts": dict(Counter(r["native_classification"] for r in rows)), "raw_artifact_sha256": artifact_pins, "launcher_sha256": sha(launcher_path), "source_oracle_artifact_sha256": sha(functions_path), "helper_sha256": sha(Path(__file__)), "manual_policy_limits": ["Do not relabel the original41INFRA/actual_assertionfalse records; raw histories remain byte-exact.", "Only root may qualify this exact original fault on this exact GREEN baseline/named call/class/message/cause and byte-restored native source. No blanket exception-class acceptance.", "A test's assertion operand, tuple unpack or mapping/index lookup may raise before any later equality/verdict assertion. Those later assertions are NOT claimed executed.", "H5 structural ValueErrors, C6-M22 test-copy FileNotFoundError, output-cardinality/index errors and original negative API boundary errors are individually distinguished from native financial errors.", "Only the two actual10s/5s wait_for lock cycles qualify as deterministic reduction-lock regressions; unrelated TimeoutError or process timeout would not.", "G1-W01/E2E is one full-byte fault, every original named witness actually failed, and the alias adds no extra distinct credit. Its E2E failure occurs before evaluate/reservation assertions.", "No complete H4/Phase4 acceptance is inferred from this bounded independent review."], "reviewer_activity": {"saved_artifact_and_source_text_readers_only": True, "project_imports": 0, "tests_mutants_Docker_process_polls": 0, "source_tests_docs_Git_Handoff_edits": 0, "raw_results_or_classifier_edits": 0}}
    OUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": output["status"], "sha256": sha(OUT), "counts": output["counts"], "issues": issues}))


if __name__ == "__main__":
    audit()
