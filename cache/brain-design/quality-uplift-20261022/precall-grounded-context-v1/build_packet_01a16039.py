"""Close exact new supplied-context owner and its isolated focused evidence."""
from pathlib import Path
import ast
import base64
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
quality = here.parent
project = here.parents[3]
audit = project / ".cache/ai-tools/provider-subscription-audit-20261021"
parent = audit / "grounded-transport-v1"
source = here / "source"
name = "src/trader_harness/providers/context.py"
tests = "tests/test_grounded_context.py"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
base = json.loads((here / "base-pins.json").read_bytes())
assert len(base) == 30 and len(pins) == 32 and set(pins) - set(base) == {name, tests}
assert pins[name] == "61c74b7ccd2092b5fb5aa407e0a09f4c6de8db83516f8d0e18f4d7482f8ea262"
assert pins[tests] == "8b9c75f351d82127cedb58167cc12d649e38c16789cdc430c1f8d2df38e652e4"
parents = json.loads((parent / "packet.json").read_bytes())["source_pins"]
assert set(base) == set(parents) - {"tests/test_grounded_transport.py"}
for relative, digest in base.items():
    assert pins[relative] == digest == parents[relative] == sha(parent / "source" / relative)
    if relative not in {"src/trader_harness/providers/dispatch.py", "src/trader_harness/providers/grounding.py"}:
        assert digest == sha(project / relative)
assert not any("test_grounded_transport" in r or "test_provider_dispatch" in r or "conftest" in r or "brain_calibration_cohort" in r for r in pins)

oldsource = ast.parse((here / "runs/run0001/source" / name).read_bytes())
newsource = ast.parse((source / name).read_bytes())
oldfunc = next(n for n in oldsource.body if isinstance(n, ast.FunctionDef) and n.name == "_prepare_closed")
newfunc = next(n for n in newsource.body if isinstance(n, ast.FunctionDef) and n.name == "_prepare_closed")
oldtry = next(n for n in oldfunc.body if isinstance(n, ast.Try))
newtry = next(n for n in newfunc.body if isinstance(n, ast.Try))
oldtreeclear = next(n for n in oldtry.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "tree" and isinstance(n.value, ast.Constant) and n.value.value is None)
assert sum(isinstance(n, ast.Delete) for n in newtry.body) == 1
newtry.body = [copy.deepcopy(oldtreeclear) if isinstance(n, ast.Delete) else n for n in newtry.body]
assert dump(oldsource) == dump(newsource)

oldtest = ast.parse((here / "runs/run0004/source" / tests).read_bytes())
newtest = ast.parse((source / tests).read_bytes())
oldtestfunc = next(n for n in oldtest.body if isinstance(n, ast.FunctionDef) and n.name == "test_invalid_context_refuses_before_any_parser_or_transport")
newtestfunc = next(n for n in newtest.body if isinstance(n, ast.FunctionDef) and n.name == oldtestfunc.name)
def unknown_branch(function):
    return next(n for n in ast.walk(function) if isinstance(n, ast.If) and isinstance(n.test, ast.Compare) and any(isinstance(c, ast.Constant) and c.value == "candidate_unknown" for c in n.test.comparators))
before, after = unknown_branch(oldtestfunc), unknown_branch(newtestfunc)
assert len(before.body) == 1 and len(after.body) == 2
assert dump(before.body[0]) == dump(ast.parse('symbol = "ETHUSDT"').body[0])
assert dump(after.body[0]) == dump(ast.parse('symbol = "DOGEUSDT"').body[0])
assert dump(after.body[1]) == dump(ast.parse('assert symbol not in pack.symbol_names()').body[0])
after.body = copy.deepcopy(before.body)
assert dump(oldtest) == dump(newtest)

currenttree = ast.parse((source / name).read_bytes())
requestcopy = next(n for n in currenttree.body if isinstance(n, ast.FunctionDef) and n.name == "_copy_request")
parenttree = ast.parse((parent / "source/src/trader_harness/providers/grounding.py").read_bytes())
originalcopy = next(n for n in parenttree.body if isinstance(n, ast.FunctionDef) and n.name == "_request")
requestcopy.name = originalcopy.name
assert dump(requestcopy) == dump(originalcopy)
reuse = {
    "base": "30 raw byte exact accepted parent files; only context.py and its new focused test added =32. Original domain/config/package markers/pack_builders and accepted dispatch8fa028/groundingbb382 are unchanged. No old75/87/cohort/domain suite or conftest copied or run.",
    "private_seam": "Explicit root-approved imports of actual _checked_call and GroundingContractError. Existing _checked_call/_ROLES/schema/parse/grounding arithmetic and productwire byte exact. _copy_request function AST equals accepted grounding._request after normalizing functionname only.",
    "static_history": "run0001 staticRED privatechecker access warnings/testtyping/fixturefield typos. Production only tree=None changed to deltree, with narrow source-localSLF001 exemption for approved same-module privateowner checker architecture and TRY300 return comment. Restoring just treeclear Assign reconstructs ENTIRE initialproduction AST. run0002 ruff/formatPASS,mypyRED invalid test ignorecomment; run0003 statics3GREEN. No initialstatic result is runtimeclaim.",
    "fixture_correction": "run0004 initial63 A/B each62PASS+1functionalRED: original pack containsETHUSDT, so unknowncandidateETH was valid. Finaltest changes ONLY that branch symbol toDOGEUSDT and adds explicit notinpack assertion; restoring exactly those2nodes reconstructs ENTIRE old63 testAST, everyotherassert/import/helper/param unchanged. All runtimeproduction bytes61c unchanged. run0005 statics3 andfresh63x4 usefinal8b9c bytes.",
    "unicode_fixtures": "Exact finaltest raw bytes and the actual strict strings they produce are pinned in every A/B snapshot. Original request fixture uses escaped Arabic text and suffix fixtures include literal multibyte/combining/newline forms. Text-hash tests compare actual UTF8 bytes without normalization; no external text/corpus/promptquality claim.",
    "host_causal_failure": "mutation-run0001 failed beforeDocker while reading a template from projectroot instead of .cache. Preserved source/pins/failure description and exactfailedhostrunner. Corrected only hostselector, then freshmutation-run0002; no product import/test/causal result fromfailedattempt claimed.",
}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def read_run(number):
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"]
    snapshot = {p.relative_to(folder / "source").as_posix(): sha(p) for p in sorted((folder / "source").rglob("*")) if p.is_file()}
    assert snapshot == r["source_before"] and len(snapshot) == 32
    assert r["network"] == "none" and not r["account_mounts"] and not r["root_repo_mount"]
    inner = (folder / "run_inner.py").read_bytes().decode()
    assert "assert path==root/'tests/test_grounded_context.py'" in inner
    assert "assert hashlib.sha256(path.read_bytes()).hexdigest()==pins['tests/test_grounded_context.py']" in inner
    for row in r["results"]:
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        proof = row["proof"]
        assert proof["source_pins"] == snapshot and proof["uid"] == 1000 and proof["home"] == "/home/tester"
        assert not proof["external_account_network_or_model_access"] and not proof["old_suite_rerun"]
    return folder, r

runtime = []
for number in [5, 6, 7]:
    folder, r = read_run(number)
    assert r["source_before"] == pins
    for row in r["results"]:
        p = row["proof"]
        assert row["exit"] == 0
        if p["kind"] == "pytest":
            assert p["cases"] == len(p["collected"]) == 63
            assert p["failures"] == p["errors"] == p["skips"] == 0
            assert all(n.startswith("::test_") for n in p["collected"])
            assert p["utf8_mode"] == (0 if p["leg"] == "A" else 1)
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})
history = []
for number in [1, 2, 3, 4]:
    folder, r = read_run(number)
    if number == 4:
        assert r["source_before"][name] == pins[name]
        assert all(row["proof"]["cases"] == 63 and row["proof"]["failures"] == 1 and row["proof"]["errors"] == row["proof"]["skips"] == 0 for row in r["results"])
    history.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "source": r["source_before"][name], "test": r["source_before"][tests], "exits": [row["exit"] for row in r["results"]], "note": {1: "staticRED firsttyping/privateaccess", 2: "ruffGREEN/mypyRED testcomment", 3: "statics3GREEN beforefixturecorrection", 4: "63A/B62PASS+1fixtureREDunknownETHactuallyinpack"}[number]})

mf = here / "mutation-run0002"
m = json.loads((mf / "receipt.json").read_bytes())
plan = json.loads((mf / "plan.json").read_bytes())
assert m["exit"] == 0 and m["source_before"] == m["source_after"] == pins and m["network"] == "none"
assert not m["account_mounts"] and not m["root_repo_mount"] and m["proof"]["original_source_exact"]
rows = m["proof"]["rows"]
assert len(rows) == 11 and len(plan["mutants"]) == 10
textsource = (source / name).read_bytes().decode()
byid = {row["id"]: row for row in plan["mutants"]}
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == len(plan["baseline_tests"]) and row["failures"] == row["exit"] == 0
        assert row["source_sha256"] == pins[name]
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
        mutant = byid[row["id"]]
        assert textsource.count(mutant["before"]) == 1
        expected = hashlib.sha256(textsource.replace(mutant["before"], mutant["after"]).encode()).hexdigest()
        assert expected == row["source_sha256"] != pins[name]
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(mf / (row["id"] + "." + stream + ".txt"))
for stream in ("stdout", "stderr"):
    assert sha(mf / (stream + ".txt")) == m[stream + "_sha256"]
scope = quality / "precall-grounded-context-root-cache-scope.json"
assert sha(scope) == "292f647fa414d663c70093e0623ff0810c3a0b461ced9461bfd45e5001275533"
externalpaths = [scope, quality / "precall-grounded-context-next-scope-root.json", quality / "precall-grounded-context-independent-review-linux-01a16039.json", quality / "precall-grounded-context-independent-review-r11-v1.json", quality / "precall-grounded-context-review-convergence-linux-01a16039.json", quality / "precall-context-lifetime-probe-linux-01a16039/receipt.json", quality / "prepare_precall_grounded_context_linux_01a16039.py", quality / "paired-prompt-evaluation-contract.json", parent / "packet.json", parent / "root-review-01a16039.json", audit / "provider-dispatch-v2/packet.json", audit / "provider-dispatch-v2/root-review-01a16039.json", audit / "pack-snapshot-api-assessment-01a16039.json"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in externalpaths}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_PRECALL_SUPPLIED_CONTEXT_OWNER_63X4_GREEN_PENDING_ROOT_REVIEW",
    "source": name, "tests": tests, "source_pins": pins, "runtime": runtime, "history": history,
    "api": "prepare_grounded_context(bound_provider,request,pack,*,mode,symbol,policy=DEFAULT_GROUNDING)->PreparedGroundedContext; outbound_request()->freshB1; validate_result(result)->existingParsed|Abstain; inspection()->freshfrozenprimitiveGroundedContextView",
    "scope": "Exactly2newcachefiles on30rawexactparentclosure=32. No transport/clock/routing/quota/status/promptassembly or resultcache; pure repeatable original-context owner. No actualsource/docs/memory/grants/MANIFEST/git/router/provider/model/account/network action. No old75/87/cohort/domain suites rerun.",
    "duties": {
        "capture": "Factory exactnative ProviderId/B1request/EvidencePack/SchemaMode/symbol/GroundingPolicy/nativeDecimal guards; strictknownfieldB1 copy and packdump(warnings=error) thenstrictnative nested revalidation, inherited GroundingPolicy range. Store only own detached originals and immutablefields, nevercaller models/maps/boundmethods. Actual Pythonprivateattrs are an ownershipconvention; no introspectionsecurity boundary.",
        "precall_context": "Actual unchanged _checked_call invoked once on heldinputs beforefactorysuccess; existing schema/DECISION/marketSHA+ref/roles/candidate semantics reused. Explicit nonFORECAST symbol required. No fabricatedresult/answer, no parse_output or validate_transport_output duringprepare, no providerID derivation. Explicit suppliedprovider only expected laterresultidentity.",
        "outbound_and_validation": "Everyoutboundrequest is a freshknownfield strictB1copy fromprivateoriginal, notoriginalcaller/previousoutbound/privateobject. Validate suppliedresult only through unchanged accepted validate_transport_output againstoriginalprivatecontext. Caller/nestedpack/outbound mutation cannot rebind identity/deadline/evidence/view. Repeatedvalidation allowed, no result/Parsed/Abstain cache andno realcall/quota counting.",
        "all_method_lifetime": "Factory andoutbound/validate/inspection are class/module shells with noprivatefreevars. Privateclosedcheckers catch/discard helper/context/wrapper Exceptions andreturn onlyowncode+optionalresult normally. Everypublicshell also catches unexpectedcheckerException, deletes self/allinputs, thenfreshfixedGroundingContractError raised outsideexcept. No boundchecker orclosure inraisingframe; no self/privategraph retained byfixedowntraceback. Ownerremainsusable afterbadresult/copyrefusal. Existing5closedcodes only/exactexistingcode revalidation, noforeigntext/cause/context.",
        "hashes": "Freshfrozenprimitiveview/fixedrepr returns separate existingmarketSHA+ref, SHA256(existingfullcanonicalpack_bytes includingSelfReview/sections), exactsystem/userUTF8texthashes, explicitmode/candidate/canonicalpolicyvalue andcallidentity. No wholewirehash/newwireformat. Viewisnew eachtime; no originalPydantic/privatecontext orrawprompt/pack/output/repair text returned.",
        "b2_semantics": "Real unchanged parse_output reached through acceptedB2validator onlyafteractualsuppliedB1result; validforecast/advisor/decision parsed inNATIVE/EXTRACT, invalid/ungrounded/transportABSTAIN preserved, NO_TRADE staysnonentry. Internal boundedAbstain.message may quoteansweredsamples andisnot public-log-safe. No result grantsrisk/ENTRY/quality/provenance/READY/STRONG/quorum authority.",
    },
    "verification": "New63cases eachA/Bx64 andA/BARM64 all0fail/error/skip, statics3all0 onfinal32fileclosure. Immutable existingPython3.14.8 images/networknone/sourceRO/privatecopy/user1000/defaultHOME/noaccount/rootrepomounts; exact loadedmodule/collectednewtestbytepins. Old63A/B62+1fixtureRED andinitialstaticsRED kept. Source61c unchanged throughoutall63runtime; finaltest8b9c all4passes.",
    "causal": {"path": "mutation-run0002/receipt.json", "sha256": sha(mf / "receipt.json"), "baseline_cases": rows[0]["cases"], "mutants": 10, "result": "FreshfocusedbaselinePASS;10freshsourcecontrols each1functionalFAIL/0error/skip with reconstructed exactmutanthashes andrawbytes. No oldmutation evidence transferred.", "ids": [r["id"] for r in rows[1:]], "duties": "requestalias, packalias, outboundalias, marketasfullpack, missingexistingcontextchecker, requiredcandidate omission, outbound/inspection/factory/validationownedframe retention."},
    "limits": [
        "Suppliedcontext ownership only. Fullpack/pertexthashes do not prove user_text encodessuppliedpack, modelreceivedbytes, actualCLI/API/LinkFrame framing, sourceorigin/currentness/nativeUTC orsemantictruth. Existingpairedcontract actualrolevisiblepayload/non-card bytecomparison remains futureB8 owner responsibility.",
        "Native typedgraphs areownertrusted; warnings=error prevents emittedserializationwarnings butforeignrepr mayoccur duringdump andforgedgraphs mayallocateunboundedbeforevalidation. No arbitraryPythoncallback/closureintrospection/object.__setattr__/monkeypatch or concurrent privateinternals isolation guarantee.",
        "Ownedframeprivacy only forfixedowncontracterrors fromcaughtException. No asynchronousBaseException/KeyboardInterrupt/SystemExit/callerframes/returnedmodelcontent/immutablememoryerasure guarantee. Privatecontext lives aslongascallerholdsowner; no lifecycleclose/wipe or resourceownership inferred.",
        "Preparedobject ordinaryprivateattributes have no cryptographic/unforgeablecapability meaning. Inspection islocalprimitivefact report, notnewB1wire/schema orauthenticatedsource token. Constructorprivateinternals andserialization are not publicsafe APIs.",
        "Synthetic typedfixtures/fakeinmemorytransport only; no actualmodel/vendorCLI/account/login/status/market/providerhealth. Dispatch suppliedreadyTrue only hypothetical; DSHinstallfailed/installedFalse remains, no currentREADY claimed.",
        "CACHEprototype/rootreviewpending, noactualadoption/B6/B8phasecompletion/placement/grant. No charter/card/routing/risk/economicOpportunity/calibration/prior/neff/policythreshold changed.",
    ],
    "external_pins": external, "evidence_pins": evidence,
    "next": "Root independent fullsource/tests/base30/allpins/63x4/statics3/historicalRED/fixtureAST/fresh10functionalcausal review. Noactualadoption ornextimplementation inferred.",
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence), len(external))
