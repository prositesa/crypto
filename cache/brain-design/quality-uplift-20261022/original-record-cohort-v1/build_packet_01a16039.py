"""Pin the pure original-record audit and preserved evidence; stdlib only."""
from pathlib import Path
import ast
import base64
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
quality = here.parent
project = here.parents[3]
source = here / "source"
name = "src/trader_domain/brain_calibration_cohort.py"
tests = "tests/unit/brain/test_calibration_cohort.py"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
base = json.loads((here / "base-pins.json").read_bytes())
assert len(base) == 27 and len(pins) == 29 and set(pins) - set(base) == {name, tests}
assert pins[name] == "4b68cf9bbb6e94bb8338ead592ab479d2b474337ce5554a6fd44b10d7e529a1c"
assert pins[tests] == "2d5f3186e9a4356de800424530aa2d911d975d3831d3975da6244cf4f866f177"
for relative, digest in base.items():
    assert pins[relative] == digest == sha(project / relative)
assert not any("conftest" in n or "record_builders" in n or "test_calibration.py" in n or "test_records" in n or "test_pack.py" in n for n in pins)
assert not any(n.startswith("src/trader/") or "trader_harness" in n for n in pins)

def tree_at(run, relative):
    return ast.parse((here / "runs" / run / "source" / relative).read_bytes())

old = tree_at("run0007", name)
new = ast.parse((source / name).read_bytes())
oldnodes = {n.name: n for n in old.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
newnodes = {n.name: n for n in new.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
assert set(newnodes) - set(oldnodes) == {"_known_cell_flags"}
assert {n for n in oldnodes if dump(oldnodes[n]) != dump(newnodes[n])} == {"_Join", "_observation"}
oldjoin = oldnodes["_Join"]
newjoin = newnodes["_Join"]
assert isinstance(oldjoin, ast.ClassDef) and isinstance(newjoin, ast.ClassDef)
oldmethods = {n.name: n for n in oldjoin.body if isinstance(n, ast.FunctionDef)}
newmethods = {n.name: n for n in newjoin.body if isinstance(n, ast.FunctionDef)}
assert set(oldmethods) == set(newmethods) == {"__init__"}
newjoin.body = [copy.deepcopy(oldmethods["__init__"]) if isinstance(n, ast.FunctionDef) and n.name == "__init__" else n for n in newjoin.body]
new.body = [copy.deepcopy(oldnodes["_observation"]) if isinstance(n, ast.FunctionDef) and n.name == "_observation" else n for n in new.body if not (isinstance(n, ast.FunctionDef) and n.name == "_known_cell_flags")]
assert dump(old) == dump(new)
known = newnodes["_known_cell_flags"]
expected = ast.parse('''def _known_cell_flags(cell: ScoreCell) -> set[str]:
    flags = set(_BASE)
    if cell.target_version != TARGET_VERSION:
        flags.add("UNSUPPORTED_TARGET_VERSION")
    if cell.horizon_s not in (_H1, _H4):
        flags.add("UNSUPPORTED_FORECAST_HORIZON")
    return flags
''').body[0]
assert dump(known) == dump(expected)

test72 = tree_at("run0007", tests)
test74 = ast.parse((source / tests).read_bytes())
assert isinstance(test74.body[-1], ast.FunctionDef) and test74.body[-1].name == "test_known_cell_scope_flags_survive_ambiguous_prediction"
assert len(test74.body[-1].decorator_list[0].args[1].elts) == 2
test74.body.pop()
assert dump(test72) == dump(test74)
test65 = tree_at("run0005", tests)
oldnames = {n.name for n in test65.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
newfunctions = [n.name for n in test72.body if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name not in oldnames]
assert newfunctions == ["test_original_ai_abstain_has_no_probability_or_direction_donation", "test_pending_is_refused_by_original_record_schema_not_invented", "test_other_declared_cell_dimensions_remain_diagnostics", "test_no_trade_is_decision_metadata_never_calibration_prediction"]
def imports(tree):
    result = {}
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            result.setdefault(n.module if isinstance(n, ast.ImportFrom) else "", set()).update((a.name, a.asname) for a in n.names)
    return result
imports65, imports72 = imports(test65), imports(test72)
for module, names in imports65.items():
    assert names <= imports72[module]
without_imports = lambda tree: [dump(n) for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
test72.body = [n for n in test72.body if not (isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in newfunctions)]
assert without_imports(test65) == without_imports(test72)
reuse = {
    "base": {"raw_exact": 27, "total_candidate": 29, "new_files": [name, tests], "origin": "Original tracked L0/config/package-marker closure plus original pack_builders, raw byte exact at build. No harness/runtime/old record_builders or conftest required. Imports of existing calibration/scoring definitions do not call their fitting/scoring functions."},
    "closure_count_note": "Earlier root wording minimal31 was descriptive; actual AST-selected closure is27base+2new=29files. The reused format helper's copied29 text is total, notbase. No unused dependency added to satisfy a count.",
    "early_statics": "run0001 initial source f7dabd39 was staticRED (ruff union-None ordering); run0002 corrected59b9 staticGREEN. run0003 newtest typing/hygiene staticRED; correctedtest65 run0004 GREEN. All raw epochs retained, no outcome transferred.",
    "test65_to72": "All old65 module non-import AST including every helper/function/assert exact. Existing imported names retained; added original types and4new testfunctions produce7newcases: AI ABSTAIN, original-schema PENDING rejection,4othercell/target cases, NO_TRADE decision metadata.",
    "test72_to74": "Final74 module minus appended one2-case parametrized ambiguity-scope regression is complete72 module AST exact, including imports. Test hash2d5f is identical in oldsourceRED run0009 and allfinal74 runs.",
    "specific_source_correction": "Selfreview found ambiguousPrediction earlyreturn omitted provable unsupportedhorizon/target flags. Old59b9 with appended2new tests first failed2 functionally (run0009). Final4b68 centralizes BASE+knowncell flags in one exact helper used by both normal and ambiguous paths; probabilities still only originalh1/h4. Replacing only _Join.__init__ and _observation with59b9 nodes and removing helper reconstructs ENTIRE old sourceAST exactly. All other production AST exact.",
    "historical_evidence": "65x64 and72x64/ARM source59b9 and12oldmutants are historical only. Fresh74x64/ARM/statics3 and14causal mutants pin source4b68/test2d5f; no historical result is represented as execution of changed assertions/source.",
    "packet_builder_audit": "Firstbuilder incorrectly expected a filename in pytest item.nodeid; raw collected nodeIDs are ::test_* because explicit singlefile config sets nodeprefix. Preservedfirstbuilder, corrected audit to check capturedhook's exact modulepath+bytehash and ::test_* nodeIDs. No source/test/harness/raw change or rerun.",
}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def read_run(number):
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"]
    assert r["network"] == "none" and not r["account_mounts"] and not r["root_repo_mount"]
    snapshot = {p.relative_to(folder / "source").as_posix(): sha(p) for p in sorted((folder / "source").rglob("*")) if p.is_file()}
    assert snapshot == r["source_before"]
    for row in r["results"]:
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        proof = row["proof"]
        assert proof["source_pins"] == snapshot and proof["uid"] == 1000 and proof["home"] == "/home/tester"
        assert not proof["external_account_network_or_model_access"] and not proof["old_suite_rerun"]
    inner = (folder / "run_inner.py").read_text(encoding="utf-8")
    assert "assert path==root/'tests/unit/brain/test_calibration_cohort.py'" in inner
    assert "assert hashlib.sha256(path.read_bytes()).hexdigest()==pins['tests/unit/brain/test_calibration_cohort.py']" in inner
    return folder, r

runtime = []
for number in [10, 11, 12]:
    folder, r = read_run(number)
    assert r["source_before"] == pins
    for row in r["results"]:
        p = row["proof"]
        assert row["exit"] == 0
        if p["kind"] == "pytest":
            assert p["cases"] == len(p["collected"]) == 74
            assert p["failures"] == p["errors"] == p["skips"] == 0
            assert all(node.startswith("::test_") for node in p["collected"])
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})

notes = {
    1: "initialsource staticRED ruffunionordering; no runtimetest", 2: "59b9 staticGREEN placeholdertest only",
    3: "newtest staticRED typing/hygiene; source59b9", 4: "65test staticGREEN",
    5: "65Ax64/65Bx64 GREEN historical59b9", 6: "72test staticGREEN historical59b9",
    7: "72Ax64/72Bx64 GREEN historical59b9", 8: "72AARM/72BARM GREEN historical59b9",
    9: "old59b9 +final2d5f new2regressions:2functionalFAIL beforefix, noimporterror/skip",
}
history = []
for number, note in notes.items():
    folder, r = read_run(number)
    if number == 9:
        assert r["source_before"][name] == "59b9f58c420c7234445ab67bdca2a410a1c9dc8910ca32e5e304f771806f42dc"
        assert r["source_before"][tests] == pins[tests]
        assert len(r["results"]) == 1
        p = r["results"][0]["proof"]
        assert p["cases"] == p["failures"] == 2 and p["errors"] == p["skips"] == 0
    history.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "source": r["source_before"][name], "test": r["source_before"][tests], "exits": [row["exit"] for row in r["results"]], "note": note})

def check_mutants(folder, count, expected_pins):
    r = json.loads((folder / "receipt.json").read_bytes())
    plan = json.loads((folder / "plan.json").read_bytes())
    assert r["exit"] == 0 and r["source_before"] == r["source_after"] == expected_pins
    assert r["network"] == "none" and not r["account_mounts"] and not r["root_repo_mount"]
    assert r["proof"]["original_source_exact"]
    assert len(plan["mutants"]) == count
    rows = r["proof"]["rows"]
    assert len(rows) == count + 1
    for row in rows:
        assert row["errors"] == row["skips"] == 0
        if row["id"] == "BASELINE":
            assert row["cases"] == len(plan["baseline_tests"]) and row["failures"] == row["exit"] == 0
            assert row["source_sha256"] == expected_pins[name]
        else:
            assert row["cases"] == row["failures"] == row["exit"] == 1
            assert row["source_sha256"] != expected_pins[name]
        for stream in ("stdout", "stderr"):
            raw = base64.b64decode(row[stream + "_b64"], validate=True)
            assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(folder / (row["id"] + "." + stream + ".txt"))
    for stream in ("stdout", "stderr"):
        assert sha(folder / (stream + ".txt")) == r[stream + "_sha256"]
    return {"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "baseline_cases": rows[0]["cases"], "mutants": count, "ids": [row["id"] for row in rows[1:]]}

fresh = check_mutants(here / "mutation-run0002", 14, pins)
oldpins = json.loads((here / "runs/run0007/receipt.json").read_bytes())["source_before"]
oldmutants = check_mutants(here / "mutation-run0001", 12, oldpins)
scope = quality / "original-record-cohort-root-cache-scope.json"
assert sha(scope) == "bea6576380d528ffa107cbb39cba010deb7c021b1d67197015952749db756a48"
externalpaths = [scope, quality / "offline-original-record-calibration-cohort-proposal-r11-v1.json", quality / "offline-original-record-cohort-independent-review-linux-01a16039-v1.json", quality / "prepare_original_record_cohort_linux_01a16039.py"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in externalpaths}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_ORIGINAL_RECORD_CHAIN_JOIN_COVERAGE_74X4_GREEN_PENDING_ROOT_REVIEW",
    "source": name, "tests": tests, "source_pins": pins, "runtime": runtime, "history": history,
    "api": "reduce_original_calibration_records(lines:tuple[bytes,...],packs:tuple[EvidencePack,...],*,expected_head_sha256:str,cell:ScoreCell,cutoff_utc_ns:int)->immutableCohortAudit",
    "scope": "Exactly2new cachefiles on27rawexact original closure=29. Audit recorded chain/join/coverage only. No cadence/time/version owner or qualification/scoring/fitting/evaluate/compare/prior/n_eff/activation APIs; no actual edits/docs/memory/grants/git/router/network/account/vendor/model action. No old provider/B2/calibration/records suites rerun.",
    "duties": {
        "chain": "Existing verify_chain verifies COMPLETE submitted canonical GENESIS stream before anygroup/cutoff/filter; suppliedexpected finalhash exact, includingemptyGENESIS. Preserve sourcepositions/hash/kind/UTC/backsteps/aftercut. Cutoff is declared recordedUTC diagnostic only; no real-time historical availability/prefix/DayAnchor continuity attestation.",
        "grouping": "All cycle/call/prediction/label logicalIDs grouped globally beforekind/cell/cutoff selection. Compare COMPLETE canonical bodybytes including at_utc_ns; exactrepeats onegroup/allrefs, anybodyconflict ambiguous/no first/latest/favorable winner. labelID omitskind, predictionID omitsaccount/attempt; neither can doublecount.",
        "joins": "Use recorded Prediction.request_id accepted attempt; check storedPARSED/OK/DECISION/ForecastSchema, role/provider/account/model/cycle/fullmarketpack/shortref/symbol/asof/deadline. Everytechnical/rejected/unreferenced callgroup/orphan label kept separately, no Cartesian failure rows. Requestedproviders/symbols are metadata, not completecycle/systemavailability proof.",
        "packs": "Exactnative EvidencePack inputs dump warnings=error thenstrictrevalidate to detach nesteddomains; fullcanonicalcontenthash sorted/deduped. All variants sharing marketSHA/ref retained/permutation deterministic; marketSHA excludesSelfReview/sections byoriginalpolicy, so exactrolevisible input remainsUNQUALIFIED. Missingclimatology remainsmissing; onlyoriginalh1/h4 percenttriplet/climcounts recordedfacts, no uniform/current-store donor.",
        "time_and_cli": "EVERY observation TIMING_UNQUALIFIED andCLI_MAJOR_UNQUALIFIED evenalignedintegerfixtures. ready_ms is configuredembargo endpoint, not labelknowledge; at_utc_ns vs exchange_ms remainseparate originalnamedfacts. GenericVersionText neverSemVer/currentSPECS/default0. ScoreCell900 explicitUNSUPPORTED_FORECAST_HORIZON/probabilitiesabsent, plus unsupportedtarget diagnostics, includingambiguousprediction earlyreturn.",
        "labels": "Original DIRECTIONkind/subject/horizon/target/status/outcome/ready/ref/end retained; allconflictingvariants remaindiagnostic. StoredRESOLVED is originalrecordassertion, not rederivedbartruth. Missinglabel MISSING_LABEL, neverinventPENDING/VOID/FLAT. NO_TRADE Decision staysdecisionmetadata/nonprediction coverage.",
        "coverage": "Explicit raw_lines/logical_groups/prediction_groups/call_attempt_groups/label_groups/repeated_record_refs/pack_inputs/pack_variants units andoverlappingflagunits. Report observedrows, not inferredsystemopportunities/completion. Anchors/checkpoints retainownfields/rawkindcounts asMETADATA_NOT_QUALIFICATION, no fabricatedcontinuity.",
        "privacy": "Frozenprivate reportdataclasses/tuple/primitivefacts, nooriginalmutablemodels. Freshview onlycopiedprimitives. NoAiCall output/check_message inreport/repr/fixedownerror; cleanupbeforeownrefusal outsideforeignhandler, closedCHAINfault+numericpositiononly. Nativeinputs andstrictdetachedcell/pack domains, ownertrustedgraph; noarbitraryPythonisolation orforgedunboundedallocation claim.",
    },
    "verification": "New74focused cases A/Bx64 andA/BARM64 each0fail/error/skip; 3statics0 onfinal29fileclosure. ExistingimmutablePython3.14.8 devimages/networknone/sourceRO/privatecopy/user1000/defaultHOME/no account/rootrepomounts, exact loadedsource andcollectednewtest pins. No historical65/72execution transferred; exactold59b9 firstfails2new ambiguityscope regressions beforefix.",
    "causal": {**fresh, "result": "13unique focusedbaselinePASS;14fresh mutantcontrols each1functionalFAIL/0error/skip onfinal4b68/test2d5f. Smallselected controls, not exhaustivemutationcoverage.", "notes": "J04 nowerases900flag at sharedhelper, noth4substitution; historicalJ04 oldsource anchor differed. J13/J14 remove helperuse fromambiguousreturn; bothnewregressionbranches killed. Otherduties: mandatorytime/CLIflags/globalprecutconflict/allpackvariants/acceptedrequest/orphanlabel/no rawtext/fullchain/foreigncontext/no uniformfallback/cleanup."},
    "historical_causal": {**oldmutants, "result": "12controls on59b9/test72 are preserved historical only; nofinalsource claim."},
    "limits": [
        "No observation is timing/version qualified, no CalibrationRow/ScoredForecast/fit/walkforward/calibrate/cellscore/confidence/evaluate/prior/neff/metrics/activation. Original clock-origin/label-known-at owner and historicalCLI provenance remain absent; no new timingmanifest created.",
        "Stored checkPARSED, Prediction probabilities andlabelRESOLVED are recorded assertions. This audit checks originalschema/IDs/chain/joins, not reparse rawmodelanswer intoPrediction or relabelsourcebars. Chainhash/order is contentintegrity, not semantictruth/authorship/marketavailability.",
        "WholeGENESISstream andhead required; no selectivesalvage/hiddenstart/splitday support. UTCcut compares recordedfieldonly; anchors/checkpoints/backsteps do not grant UTCexchangebinding, verifiedcalendarcontinuity or realhistoricalknowledge.",
        "All fullpackvariants retained; marketcontenthash doesnot bind originalrolevisibleSelfReview/sections. Report doesnot recover whichvariant wasactuallysent. Packgraphs nativeownertrust/warningssuppression are not arbitrarycallbackfree or unboundedforgedmodelallocation isolation.",
        "Only synthetic typedcanonicalfixtures exercised; no actualrealrow dataset/model/provider/account/marketcall. Requestedcycleproviders/symbols andobservedattemptcoverage cannot prove completeavailability. DSH remainsinstalledfalse/failed; nocurrentREADY/health claim.",
        "CACHE prototype only, notactualadoption/phasegatecompletion or futureplacement/grant permission. B3/B4/LE/runtimeownership and productlimits remainunchanged.",
    ],
    "external_pins": external, "evidence_pins": evidence,
    "next": "Root independently review complete4b68/2d5f/base27/29allpins/74x4/statics3/old2RED/correctionAST/fresh14controls. No actualadoption or nextimplementation inferred.",
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence), len(external))
