"""Close exact cache fake-only dispatch source, reuse and local focused proof."""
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
name = "src/trader_harness/providers/dispatch.py"
tests = "tests/test_provider_dispatch.py"
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
base = json.loads((here / "closure-pins.json").read_bytes())
assert len(base) == 25 and len(pins) == 27 and set(pins) - set(base) == {name, tests}
for relative, digest in base.items():
    assert pins[relative] == digest == sha(project / relative)
assert pins[name] == "b39e84aad01f3c54fb277daaee1e84f7b7ea72291206b2f8e3cbd778ba613503"
assert pins[tests] == "117845481ebb9f931aa6166c8af5274ee1fbfd4b08d5b11955961a689af87424"

old = ast.parse((here / "runs/run0001/source" / name).read_bytes())
new = ast.parse((source / name).read_bytes())
new.body = [n for n in new.body if not isinstance(n, ast.FunctionDef) or n.name != "_native_bool"]
class RestoreBoolGuard(ast.NodeTransformer):
    def visit_UnaryOp(self, node):
        if isinstance(node.op, ast.Not) and isinstance(node.operand, ast.Call) and isinstance(node.operand.func, ast.Name) and node.operand.func.id == "_native_bool":
            return ast.parse("type(state.ready) is not bool", mode="eval").body
        return self.generic_visit(node)
restored = RestoreBoolGuard().visit(copy.deepcopy(new))
assert ast.dump(restored, include_attributes=False) == ast.dump(old, include_attributes=False)
reuse = {"source_closure": "25 actual original checkout package/config marker files copied byte-exact, recursively selected by AST imports only; still match current frozen source. No old brain suites included or rerun.",
         "closure_pins": base,
         "static_correction": "Original run0001 ruff+format PASS, mypy redundant-expr on exact bool runtimecheck RED. The only production difference is native_bool(object) helper replacing that check. Restoring the former expression and removing helper restores entire old source AST exactly. No native guard weakened.",
         "new_tests": "83 focused cases in only new module; no old B1-B5 runtime claim. All4 legs and statics3 use final same source/test bytes."}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def raw_receipt(folder):
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"]
    for row in r["results"]:
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
    return r

runtime = []
for number in [2, 3, 4]:
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = raw_receipt(folder)
    assert r["source_before"] == pins and r["network"] == "none"
    assert not r["account_mounts"] and not r["root_repo_mount"]
    for row in r["results"]:
        assert row["exit"] == 0
        p = row["proof"]
        assert p["source_pins"] == pins and p["uid"] == 1000 and p["home"] == "/home/tester"
        assert p["old_suite_rerun"] is False and p["external_account_network_or_model_access"] is False
        if p["kind"] == "pytest":
            assert p["cases"] == len(p["collected"]) == 83
            assert p["failures"] == p["errors"] == p["skips"] == 0
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})
historical = raw_receipt(here / "runs/run0001")
assert historical["results"][0]["exit"] == 1
assert [t["exit"] for t in historical["results"][0]["proof"]["tools"]] == [0, 0, 1]

mutation = here / "mutation-run0002"
m = json.loads((mutation / "receipt.json").read_bytes())
plan = json.loads((mutation / "plan.json").read_bytes())
assert m["exit"] == 0 and m["source_before"] == m["source_after"] == pins
rows = m["proof"]["rows"]
assert len(rows) == 13
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == len(plan["baseline_tests"]) and row["failures"] == row["exit"] == 0
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(mutation / (row["id"] + "." + stream + ".txt"))
for folder in (here / "mutation-run0001", mutation):
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"] == pins
    for stream in ("stdout", "stderr"):
        assert sha(folder / (stream + ".txt")) == r[stream + "_sha256"]

scope = audit / "provider-dispatch-root-scope-01a16039.json"
assert sha(scope) == "31564211b5c2fe9c5e86674370e2807d82d03c139d6372bad703915d8f1b1b09"
inputs = [scope, audit / "provider-dispatch-next-scope-01a16039.json", audit / "provider-plan-reconciliation-01a16039.json", audit / "prepare_provider_dispatch_01a16039.py"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in inputs}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_FAKE_TRANSPORT_COMPOSITION_83_FOCUSED_GREEN_PENDING_ROOT_REVIEW",
    "source": name, "tests": tests, "source_pins": pins, "runtime": runtime,
    "scope": "Exactly observe/role_chain/dispatch_role_once. 25 raw exact minimal source/config closure files plus2new files. No actual source/docs/memory/git/grants/contracts/MANIFEST/router/account/network/vendorbinary/model call or oldsuite rerun.",
    "duties": {
        "observe": "One fake status call, exact native ProviderId/report; strict detached B1 statusreport revalidation and bound provider identity. Returns observation only, never SeatState or current READY. Current synthetic statusdemo all SeatStateFalse, others signedInUnknown and DSH installedFalse; no real accounthealth attestation.",
        "routing": "Exact native RoleRouting/Role/ProviderId/SeatState and bool ready/VendorPlan-orNone, native mappings/tuple/frozenset before detached copy and existing chain delegation. Existing maxhops, familydiversity, localrole, APIkey exclusion and CopilotFree/unknownFINAL rules unchanged. No second registry/priority policy.",
        "attempt": "Explicit existing UtcNs input; first routing seat only, one call; emptychain None0calls, missing firstbinding/request closed refusal no skip. Before callback strict detached request captured with selectedID/binding and request/account/model/deadline local snapshots. No caller map/model reread after external call. ABSTAIN stays ABSTAIN and does not hop/retry/repair.",
        "result": "Exact native B1 result/usage reconstructed from known fields and strict full B1 validation, no model_dump warnings. Enforce held provider/request/account/model identities and supplied now<=started<=received<=deadline after now<deadline before call. New detached return, no invented response/model/defaultpack.",
        "privacy": "Closed cache-private fixed error codes, after finally inputs removed/held referencesNone, raised outside foreign handlers. Syntheticcanary tests include rendered/context/cause and own candidate frames after input/result/transport/status errors. No arbitrary same-process introspection/global mutation isolation or caller-owned traceback/immutable erasure claim.",
    },
    "verification": "83 focused cases each A/Bx64 and A/BARM64,0fail/error/skip; actual3statics all0 on final27 source snapshot. Immutable already-installed devimages, user1000/defaultHOME, networknone/sourceRO/private tmpcopy/no rootrepo/accountmounts, exact module import pins. No production READY or allinstalled claim.",
    "mutation": {"path": "mutation-run0002/receipt.json", "sha256": sha(mutation / "receipt.json"), "baseline_cases": len(plan["baseline_tests"]), "mutants": [r["id"] for r in rows[1:]], "result": "12 fresh source mutants each1functionalFAIL/0error/skip; baseline12 PASS. Exact finalproduction/test pins, new private process per casegroup. Covers boolready, firstseat, requestdetachment/identityreread, deadlineequality beforecall, B1validation, provideridentity, chronology, ownedstatusref, foreigncontext, statusidentity and role.", "scope": "No old mutation proof transferred. D02/D05 also assert exact refusalstage; violation is caught before claiming safe absence of secondarycalls."},
    "history": [
        {"path": "runs/run0001/receipt.json", "sha256": sha(here / "runs/run0001/receipt.json"), "status": "Historical staticRED only, mypy redundant-expr; no runtime on that placeholdertest epoch. Whole production AST difference only extracted bool helper, see reuseproof."},
        {"path": "mutation-run0001/receipt.json", "sha256": sha(here / "mutation-run0001/receipt.json"), "status": "Historical harnessRED: D09 substring cleanup anchor also matched initialization and assert uniqueness stopped. No finalpercontrol proof emitted, no partial mutant coverage claimed. Originalrunner preserved; unique8space anchor corrected and percontrol raw output added in run0002; candidate/test bytes unchanged."},
    ],
    "limits": [
        "Hypothetical adapters/readyfixtures for8 already-cataloged IDs only, not8 production implementations. Current source real SPECS remain Claude/AGY only; real provider packages placeholders and B7 owner lifecycle/budget absent. DSHv6 remains failed/installedFalse, no FREE/PREPAID entitlement promotion.",
        "B1 OK output_json '{}' is transport data, not B2 grounded Forecast/Advisor/Decision. No EvidencePack fabrication, decision/quorum/ENTRY/order/modelquality authority. Next read-only proposal composes original B2 parse_output with original callerpack.",
        "Supplied fake chronology is not host/source-clock attestation. No realclock/process/cancellation/resources/quota/retry/fallback/account switching/signin/install/portal/persistence or automatic state transition.",
        "Cache placement in harness does not authorize an actual core import/grant/adoption. Root must resolve future B6/B7 ownership and exact plan gates after wholefreeze. No real network/provider model/account status checked.",
    ],
    "external_pins": external, "evidence_pins": evidence,
    "next": "Parent independently reviews finalsource/test/base25/raw4x83/statics3/new12controls. Followed only by read-only B2 grounding seam proposal; no scope widening or actual deployment.",
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
