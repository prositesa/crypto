"""Close exact new pure B2 seam and new focused isolated evidence only."""
from pathlib import Path
import ast
import base64
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
audit = here.parent
project = here.parents[3]
source = here / "source"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
name = "src/trader_harness/providers/grounding.py"
tests = "tests/test_grounded_transport.py"
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
base = json.loads((here / "base-pins.json").read_bytes())
assert len(base) == 29 and len(pins) == 31 and set(pins) - set(base) == {name, tests}
assert pins[name] == "bb382cd398a6f7d32b4da8a34e6307f384b0753dfd897dc98d6efdca853feeb0"
assert pins[tests] == "eec1fc334c09cd440fbee8d2990b3ec93f8d43db6e5629c47f308b2f6701ee0b"
dispatch_name = "src/trader_harness/providers/dispatch.py"
for relative, digest in base.items():
    origin = audit / "provider-dispatch-v2/source" / relative if relative == dispatch_name else project / relative
    assert pins[relative] == digest == sha(origin)
assert not any("test_provider_dispatch" in r or "test_outputs" in r or "conftest" in r for r in pins)

oldtree, newtree = ast.parse((here / "runs/run0001/source" / name).read_bytes()), ast.parse((source / name).read_bytes())
oldfunc = next(n for n in oldtree.body if isinstance(n, ast.FunctionDef) and n.name == "validate_transport_output")
newfunc = next(n for n in newtree.body if isinstance(n, ast.FunctionDef) and n.name == "validate_transport_output")
assert isinstance(newfunc.body[1], ast.AnnAssign) and isinstance(newfunc.body[2], ast.Assign)
newfunc.body[1:3] = [copy.deepcopy(oldfunc.body[1])]
assert dump(oldtree) == dump(newtree)

oldtest, newtest = ast.parse((here / "runs/run0004/source" / tests).read_bytes()), ast.parse((source / tests).read_bytes())
oldprice = next(n for n in oldtest.body if isinstance(n, ast.FunctionDef) and n.name == "test_real_b2_grounding_is_used")
newprice = next(n for n in newtest.body if isinstance(n, ast.FunctionDef) and n.name == "test_real_b2_grounding_is_used")
assert dump(newprice.body[0]) == dump(oldprice.body[0])
assert [dump(n) for n in newprice.body[5:]] == [dump(n) for n in oldprice.body[2:]]
expected_fixture = ast.parse('''fixture = changed(valid_answer(pack, schema), path, value)
if path == "forecasts.0.plan.entry":
    fixture = changed(fixture, "forecasts.0.plan.take_profit", "72000")
if path == "entry.price_high":
    fixture = changed(fixture, "take_profits.0.price", "69500")
    fixture = changed(fixture, "take_profits.1.price", "70000")
raw = text(fixture)
''').body
assert [dump(n) for n in newprice.body[1:5]] == [dump(n) for n in expected_fixture]
newrows, oldrows = newprice.decorator_list[0].args[1], oldprice.decorator_list[0].args[1]
assert dump(newrows.elts[-1]) == dump(ast.parse('(DECISION,"entry.price_high","69100")', mode="eval").body)
assert dump(oldrows.elts[-1]) == dump(ast.parse('(DECISION,"entry.price","70000")', mode="eval").body)
newrows.elts[-1] = copy.deepcopy(oldrows.elts[-1])
newprice.body = copy.deepcopy(oldprice.body)
assert dump(newtest) == dump(oldtest)
reuse = {
    "base29": "25 actual source/config/marker closure files + exact accepted dispatchv2 + exact original pack_builders and2package markers. 29 raw exact, no old87test/old B2test/conftest included or rerun. Only grounding.py and focused newtest added.",
    "production_static_correction": "InitialstaticRED1 mypy inferred answer as Abstain-only from earlyassignment. Explicit Parsed|Abstain|None annotation plus separate heldref initialization only; restoring initial firstassignment yields entire old/new source AST exactly. Finalbb382 source unchanged since earlyroot read and every75 runtime epoch.",
    "fixture_only_correction": "Old75A/B RED4 had2new price fixtures whose entry70000 violated schema geometry, so originalB2 correctly refused INVALID beforegrounding. Final test keeps everyassert and all remaining function/module AST exact. Only new fixture preparation raises forecastTP72000; decisiontests price_high69100 with TPs69500/70000. Geometry remainsvalid; original UNGROUNDED assertion now reaches markdeviation. Restoring functionfixtureblock and lastparam tuple reconstructs complete old75 testmoduleAST exactly.",
    "no_policy_or_oracle_relaxation": "No production/domain/priceband/deviation/risk/sizing/enum/hash/schema/default changed; expected UNGROUNDED and all75cases remain. Existing B2 files/fixtures rawexact.",
}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def read_run(number):
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"]
    for row in r["results"]:
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
    return folder, r

runtime = []
for number in [5, 6, 7]:
    folder, r = read_run(number)
    assert r["source_before"] == pins and r["network"] == "none"
    assert not r["account_mounts"] and not r["root_repo_mount"]
    for row in r["results"]:
        p = row["proof"]
        assert row["exit"] == 0 and p["source_pins"] == pins
        assert p["uid"] == 1000 and p["home"] == "/home/tester"
        if p["kind"] == "pytest":
            assert p["cases"] == len(p["collected"]) == 75
            assert p["failures"] == p["errors"] == p["skips"] == 0
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})
history = []
for number in [1, 2, 3, 4]:
    folder, r = read_run(number)
    if number == 4:
        assert all(row["proof"]["cases"] == 75 and row["proof"]["failures"] == 2 and row["proof"]["errors"] == row["proof"]["skips"] == 0 for row in r["results"])
    history.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "exits": [row["exit"] for row in r["results"]], "note": "staticRED sourceannotation" if number == 1 else ("staticRED newtesthygiene" if number == 2 else ("staticGREEN before pricefixturecorrection" if number == 3 else "historical75A/B73PASS+2functionalRED fixturegeometry only"))})

mf = here / "mutation-run0001"
m = json.loads((mf / "receipt.json").read_bytes())
plan = json.loads((mf / "plan.json").read_bytes())
assert m["exit"] == 0 and m["source_before"] == m["source_after"] == pins
rows = m["proof"]["rows"]
assert len(rows) == 11
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == len(plan["baseline_tests"]) == 10 and row["failures"] == row["exit"] == 0
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(mf / (row["id"] + "." + stream + ".txt"))
for stream in ("stdout", "stderr"):
    assert sha(mf / (stream + ".txt")) == m[stream + "_sha256"]
scope = audit / "grounded-transport-root-scope-01a16039.json"
assert sha(scope) == "fef64291bb24198d844ba7aa3f114763341e2a9d7b92eed389f975e84fd6fe8c"
externalpaths = [scope, audit / "grounded-transport-next-scope-01a16039.json", audit / "pack-snapshot-api-assessment-01a16039.json", audit / "pack-snapshot-api-run0001/receipt.json", audit / "pack-snapshot-error-phase-run0001/receipt.json", audit / "provider-dispatch-v2/packet.json", audit / "provider-dispatch-v2/root-review-01a16039.json", audit / "prepare_grounded_transport_01a16039.py"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in externalpaths}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_PURE_B1_TO_EXISTING_B2_COMPOSITION_75_FOCUSED_GREEN_PENDING_ROOT_REVIEW",
    "source": name, "tests": tests, "source_pins": pins, "runtime": runtime, "history": history,
    "api": "validate_transport_output(bound_provider,request,result,pack,*,mode,symbol,policy=DEFAULT_GROUNDING)->existingParsed|Abstain",
    "scope": "Only2new implementation/test files on rawexactbase29. No productpackbuilder/JSONparser/schema/routing/registry/threshold/clock or actualtrackedsource/docs/memory/grants/git/router/account/network/CLI/model action. No old87 or B2 suites rerun.",
    "duties": {
        "snapshot": "Exact native selected ProviderId/request/result/pack/mode/policy/symbol guard, exact Decimal and fresh inherited GroundingPolicy. B1 knownfield strict reconstruction including nested CallUsage. Pack dump warnings='error' to native nested tree THEN strict EvidencePack validation to detach and revalidate nested domains. Never render or log foreignserialization exception.",
        "identity_and_time": "Held provider/request/account/model match and received<=held deadline. Original B1 also start<=received. No now/hostclock lowerbound in this purewrapper; dispatch's explicitnow owner still required. Identity or chronology failure rejects before existingB2 parser.",
        "candidate": "Explicit native mode/candidate; nonforecast request requires nonNone candidate before ABSTAIN/parse. RealB2 contextchecks role/schema/DECISION purpose/fullSHA+shortref/candidateexistence; ValueError becomes closed CONTEXT rather than modelbadanswer.",
        "transport_abstain": "Existing closed transportreason preserved in existing Abstain with constant internal 'transport abstained', parse0/retry0, no invented answer/NO_TRADE. No B2 contextcertification when noanswer existed.",
        "ok": "Actual unmodified parse_output exactly once on held output/schema/request/pack and explicitmode/symbol/policy. Return existing Parsed or Abstain unchanged. No alternate schema/deviation/geometry/citation/packhash arithmetic or parser.",
        "privacy": "Fresh fixed cache-private errors only after finally deletes all inputparams and clears held_request/result/pack/policy/tree/parsed refs. Exact stageclosed context/input/identity/chronology/unavailable codes, no foreigncontext/cause/renderedtext. Existing returnedAbstain.message remains bounded INTERNALrepairdata with possible answer samples; no publiclogsecretprivacy claim.",
    },
    "verification": "New75 cases each A/Bx64 andA/BARM64 all0fail/error/skip; statics3all0 on final31source snapshot. Immutable existing devimages, networknone/sourceRO/privatecopy/defaultHOME/user1000/no rootrepo/accountmounts, exact loadedmodule+collectednewtestpins. Existing unmodified synthetic pack_builders only; no actualprovider/model/market/account/READY check.",
    "integration_proofs": ["B1 OK '{}' proper hash becomes B2 INVALID_OUTPUT, while all3 supported original validtyped fixtures are Parsed in bothmodes; valid NO_TRADE remains nonentry.", "Wrongecho/citation/symbol/markdeviation return realUNGROUNDED, advisorwrongrole realINVALID, originalcallercontext errors fixedCONTEXT. Explicit candidate mismatch cannot widen toanysymbol.", "Actual nestedpack mutation -1/90000/bool/canary refuses beforeparse with emittedwarnings0 and fixedprivateerror; serializationdomainrevalidation/detachednestedrefs tested. Nested B1 usage likewise revalidated.", "One owner-captured original request/pack before fake dispatch survives calleroriginal mutation; this demonstrates owner action only, not a pre-call capture mechanism in purewrapper.", "MarketpackSHA excludes SelfReview/sections byexistingdesign: differentrolevisible selfreview still samehash and canvalidate. This wrapper therefore doesnot establish exact inputprovenance.", "Existing returned parsermessages remain bounded repair samples; free-text injection changes no structured numeric/enum fields. Parsed grants no risk/provenance/quality/trading authority."],
    "causal": {"path": "mutation-run0001/receipt.json", "sha256": sha(mf / "receipt.json"), "result": "10new focused baselinePASS;10fresh source mutants each1functionalFAIL/0error/skip, samefinalsource/testpins. No oldmutants transferred.", "ids": [r["id"] for r in rows[1:]], "duties": "realB2delegation, provideridentity, fullB1validation, nestedpackrevalidation, no emittedserializationwarning, requiredcandidate, helddeadline, ownpackrefcleanup, foreigncontext and candidateforwarding."},
    "limits": ["Post-call purefunction consumes caller's original captured context; futureowner must capture BEFORE externalcallback. No full applicationflow/ownership/attestation guarantee supplied.", "warnings=error suppresses emission but actualinstalled-package probe proves possibleforeignrepr duringdump and sensitiveexceptiontext construction. Typedgraph ownertrust remains; no arbitraryPythonisolation or forgedunboundedmodelallocation guarantee.", "Parsed is schema/grounding only, not currentmarket/modelsource/time/provenance/providerREADY/quorum/strong FINAL/RISK/semantictruth/economicOpportunity/calibration/CC/Lessons/risk/admission/ENTRY/LIVE.", "SelfReview/contentSHA distinction intentionally preserved, not a complete role-visible inputdigest. ActualSI/B6/B7/B8/P4/grant/placement/lifecycle/realproviders remain incomplete; DSHv6 failed/installedFalse and no currentaccounthealth claimed."],
    "external_pins": external, "evidence_pins": evidence,
    "next": "Root independently reviews completebb382/eec1/base29/raw4x75/statics3/final10causal and exact fixture-only correction/historicalRED. No actual adoption or nextimplementation inferred.",
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
