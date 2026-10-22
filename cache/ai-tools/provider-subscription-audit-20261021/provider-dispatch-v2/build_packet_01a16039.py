"""Separate v2 closure, public regression RED and exact-helper correction proof."""
from pathlib import Path
import ast
import base64
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
audit = here.parent
old = audit / "provider-dispatch-v1"
project = here.parents[3]
source = here / "source"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
name = "src/trader_harness/providers/dispatch.py"
tests = "tests/test_provider_dispatch.py"
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
oldpins = json.loads((old / "packet.json").read_bytes())["source_pins"]
assert sha(old / "packet.json") == "4676e07ef4593bab0912b483a47192953028e84f3daa5a75b579d1a038fa4c88"
assert json.loads((here / "v1-pins.json").read_bytes()) == oldpins
assert set(pins) == set(oldpins) and len(pins) == 27
assert pins[name] == "8fa028aa3d14f52f8e0d6819f1ea70a79216a60c5891b1e49b7edc5426d3d168"
assert pins[tests] == "1239e0dfe5e5809c2d787a347aa9eb14f0459f5d9454d56189ddbaeb23518253"
for relative, digest in oldpins.items():
    assert sha(old / "source" / relative) == digest
    if relative not in {name, tests}:
        assert pins[relative] == digest == sha(project / relative)
oldtree, newtree = ast.parse((old / "source" / name).read_bytes()), ast.parse((source / name).read_bytes())
oldhelper = next(n for n in oldtree.body if isinstance(n, ast.FunctionDef) and n.name == "_mapping")
newhelper = next(n for n in newtree.body if isinstance(n, ast.FunctionDef) and n.name == "_mapping")
assert ast.dump(newhelper.body[0].value, include_attributes=False) == ast.dump(ast.parse("type(value) is dict or type(value) is MappingProxyType", mode="eval").body, include_attributes=False)
newtree.body[newtree.body.index(newhelper)] = copy.deepcopy(oldhelper)
assert ast.dump(oldtree, include_attributes=False) == ast.dump(newtree, include_attributes=False)
oldtests, newtests = ast.parse((old / "source" / tests).read_bytes()), ast.parse((source / tests).read_bytes())
assert newtests.body[-1].name == "test_foreign_type_hash_never_runs_before_native_rejection"
added = newtests.body.pop()
assert ast.dump(oldtests, include_attributes=False) == ast.dump(newtests, include_attributes=False)
assert ast.literal_eval(added.decorator_list[0].args[1]) == ["states", "chains", "bindings", "requests"]
reuse = {"base": "25 original checkout source/config marker files still exact original and v1 bytes. v1 source27/packet4676 and every prior raw untouched.",
         "source": "Complete module AST exactly v1 b39 after restoring only _mapping helper. New expression compares type identity twice; no set/hash/equality membership on untrusted metaclass.",
         "tests": "Complete previous83 testmodule AST exact. Exactly1 parametrized4case newfunction appended; all old imports/helpers/assertions preserved.",
         "limitation": "Removes concrete metaclass hash callback during native mapping rejection. No claim of arbitrary Python same-process introspection, privategraph/global mutation or transport isolation."}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def read_run(number):
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"]
    for row in r["results"]:
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
    return folder, r

redfolder, red = read_run(1)
assert red["source_before"][name] == oldpins[name]
assert red["source_before"][tests] == pins[tests]
assert len(red["results"]) == 1
proof = red["results"][0]["proof"]
assert red["results"][0]["exit"] == 1 and proof["cases"] == proof["failures"] == 4
assert proof["errors"] == proof["skips"] == 0
rawred = (redfolder / "pytest-B.stdout.txt").read_bytes()
assert rawred.count(b"AssertionError: assert ['foreign-type-hash'] == []") == 4
runtime = []
for number in [2, 3, 4]:
    folder, r = read_run(number)
    assert r["source_before"] == pins and r["network"] == "none"
    assert not r["account_mounts"] and not r["root_repo_mount"]
    for row in r["results"]:
        assert row["exit"] == 0
        p = row["proof"]
        assert p["source_pins"] == pins and p["uid"] == 1000 and p["home"] == "/home/tester"
        if p["kind"] == "pytest":
            assert p["cases"] == len(p["collected"]) == 87
            assert p["failures"] == p["errors"] == p["skips"] == 0
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})
mfolder = here / "mutation-run0001"
m = json.loads((mfolder / "receipt.json").read_bytes())
assert m["exit"] == 0 and m["source_before"] == m["source_after"] == pins
rows = m["proof"]["rows"]
assert len(rows) == 5
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == 4 and row["failures"] == row["exit"] == 0 and row["source_sha256"] == pins[name]
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
        assert row["source_sha256"] == oldpins[name]
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(mfolder / (row["id"] + "." + stream + ".txt"))
for stream in ("stdout", "stderr"):
    assert sha(mfolder / (stream + ".txt")) == m[stream + "_sha256"]
scope = audit / "provider-dispatch-root-scope-01a16039.json"
assert sha(scope) == "31564211b5c2fe9c5e86674370e2807d82d03c139d6372bad703915d8f1b1b09"
externalpaths = [scope, old / "packet.json", old / "closure-pins.json", audit / "prepare_provider_dispatch_v2_01a16039.py"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in externalpaths}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_MAPPING_GUARD_CORRECTION_87_FOCUSED_GREEN_PENDING_ROOT_REVIEW",
    "source": name, "tests": tests, "source_pins": pins, "runtime": runtime,
    "authority": "Parent independent source review found type(value) in classset invokes foreign metaclass hash before native rejection. Parent approved separate v2 only exact _mapping identity-expression change and4public regression cases, no other B1/provider semantics or actual change.",
    "correction": "type(value) is dict or type(value) is MappingProxyType, direct identity checks only. All other production AST and all prior83 tests AST exact;25 base bytes unchanged. v1packet4676 and old snapshots/raws untouched.",
    "public_original_source_red": {"path": "runs/run0001/receipt.json", "sha256": sha(redfolder / "receipt.json"), "result": "Actual exact oldb39 candidate imported in immutableLinux with final newtests:4cases/4functionalFAIL/0error/skip. Each dispatched publicAPI returned fixedINPUT yet recorded foreign-type-hash sideeffect, failing effects==[]. Finalcorrected87 execution proves hash/provider/status callbacks0 for every refusedplacement.", "placements": ["states", "routing.chains", "bindings", "requests"]},
    "fresh_causal": {"path": "mutation-run0001/receipt.json", "sha256": sha(mfolder / "receipt.json"), "result": "Final87 testfile reused with4target baseline PASS;4separate onecase mutants restore old_mapping expression, and each whole source SHA becomes exact oldb39,1functionalFAIL/0error/skip. Prior v1 12mutants remain historical oldepoch only, not transferred or routinely rerun."},
    "verification": "Final same27source/test bytes:87 A/Bx64 plus87 A/BARM64 all0fail/error/skip;statics3all0. SourceRO/privatecopy/no rootrepo/accountmounts/networknone/defaultHOME/user1000. New module only, no old brain suite rerun.",
    "retained_contract": "observe returns observation never promotesREADY. role_chain delegates existing native routing. dispatch snapshots detached strict request/binding/IDs before firstseat onecall, no skip/retry/fallback; strict B1 result/usage/hash/outcome/lockdown/identity and supplied now<deadline,now<=started<=received<=deadline. Fixed errors outside foreignhandlers afterownrefscleared.",
    "limits": ["No arbitrary same-process Python isolation claim. This is a concrete unwanted metaclass hash effect fix only.", "All8IDs hypothetical fakes, current readinessfalse; DSHv6 failed and others no current accounthealth claim. No models/vendorCLI/accounts/network installed route tested.", "B1OK '{}' transport output is not B2 grounded/decision/quorum/ENTRY/execution authority; next work readonlyB2 proposal only.", "No actualsource/docs/memory/git/grants/contracts/MANIFEST/router changes or sourceconfig/providerpolicy changes. Cacheplacement not adoption; B6/B7 owner/grant gates remain."],
    "external_pins": external, "evidence_pins": evidence,
    "next": "Root independently reviews helper-only wholeAST/old83+4/25base/fouroriginalsourceRED/final87x4/statics3/fresh4causal rawexact pins. B2 dependent coding paused pending review and future scope.",
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
