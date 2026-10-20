"""Freeze exact16 owned test bytes with raw static receipts; no test imports."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
CACHE=Path(__file__).resolve().parent
owned=json.loads((CACHE/"runtime-clock-hooks-test-migration-plan.json").read_bytes())["proposed_exact_tracked_test_ownership"]
first=CACHE/"runtime-clock-hook-tests-syntax-20261020T010040545752Z.json"
last=CACHE/"runtime-clock-hook-tests-final-20261020T010347177187Z.json"
sourcefreeze=CACHE/"runtime-clock-hooks-source-freeze.json"
def pin(path):
    raw=path.read_bytes()
    return {"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
final=json.loads(last.read_bytes())
assert final["all_pass"] and final["stable"]
assert set(final["after"])==set(owned)
assert final["after"]=={name:pin(ROOT/name) for name in owned}
sources=json.loads(sourcefreeze.read_bytes())
assert pin(sourcefreeze)["sha256"]=="c1fec30555251b5ce5a6beaefb3b5fe2797d65e5566fe8d1355f86b1c2346f77"
assert all(pin(ROOT/name)["sha256"]==value["sha256"] for name,value in sources["files"].items())
unchanged="tests/unit/ctl/test_clock_service.py"
assert pin(ROOT/unchanged)["sha256"]=="af664b5b3a4f15abd57198cefac506addda8bf848a99a1cfdb14c9192a687d4a"
first_data=json.loads(first.read_bytes())
outfiles={}
all_diff=[]
for name in owned:
    current=ROOT/name
    raw=current.read_bytes()
    ast.parse(raw,filename=name)
    initial=ROOT/first_data["history"]/name
    baseline=CACHE/"runtime-clock-hooks-test-history/pre-edit"/name
    slug=name.replace("/","--")
    for kind,old in (("first-to-final",initial),("baseline-to-final",baseline)):
        diff="".join(difflib.unified_diff(old.read_text().splitlines(keepends=True) if old.exists() else [],
            current.read_text().splitlines(keepends=True),fromfile=str(old.relative_to(ROOT)),tofile=name))
        path=CACHE/f"runtime-clock-hooks-tests--{kind}--{slug}.diff"
        with path.open("x",encoding="utf8",newline="\n") as handle:handle.write(diff)
        all_diff.append({"path":str(path.relative_to(ROOT)),**pin(path)})
    outfiles[name]={**pin(current),"first_syntax_valid":str(initial.relative_to(ROOT)),
        "first_sha256":pin(initial)["sha256"],"baseline_original":str(baseline.relative_to(ROOT)) if baseline.exists() else None,
        "first_to_final_diff":f"runtime-clock-hooks-tests--first-to-final--{slug}.diff",
        "baseline_to_final_diff":f"runtime-clock-hooks-tests--baseline-to-final--{slug}.diff"}
receipts=[first,CACHE/"runtime-clock-hook-tests-first-20261020T010100948865Z.json",
    CACHE/"runtime-clock-hook-tests-repair-20261020T010252700957Z.json",
    CACHE/"runtime-clock-hook-tests-closed-20261020T010320436533Z.json",last]
result={"status":"EXACT16_TEST_FREEZE_STATICS_PASS_RUNTIME_UNRUN",
    "api_sha256":"127d1c7d42b780023325e51b552af6035f95e4b3c4c3c9eecf1b8e1a4e48343e",
    "adoption_sha256":"95910354ce405028f514ad63eed7f15220b85735042bf7cf4557734e62a45923",
    "files":outfiles,"source_freeze":{"path":str(sourcefreeze.relative_to(ROOT)),**pin(sourcefreeze)},
    "source11_actual_hashes_match":True,"unchanged_test":{"path":unchanged,**pin(ROOT/unchanged)},
    "receipts":[{"path":str(path.relative_to(ROOT)),**pin(path)} for path in receipts],
    "diffs":all_diff,
    "actual_static_history":["First Ruff53 + format13files + normal strict mypy2own callback-return findings, all raw outputs retained.",
        "Helper callback repaired using ACTUAL _InvalidationCell.bind/invalidate returning None, not typecast/masked publication.",
        "Ruff safe fixes13 and formatter13files; intermediate closed retained one long function-name finding, format+mypy PASS.",
        "Final Ruff/check +format/check +ordinary strict mypy --no-incremental all16 PASS, no follow-imports suppression or transitive debt here."],
    "pre_runtime_strengthening":["HC02/HC03 use genuine ENTRY book commits while measured source awaits; usable prior clock and prior successful-round timestamp retained.",
        "Repeated cap now uses actual fresh-identity valid CLOSE commits from existing builders, keeping usable clock over5/10/20/40/60/60s, then actual install resets scheduling.",
        "No fabricated OwnedClockRound/sample/result; real service/provider/controller/CAS and one real meter/window.",
        "Both original policies and original settings checked before transports; native config policy wins valid difference. Old budget/settings/candle negatives reach intended validation with new dependencies present.",
        "Literal1ns arithmetic-only untrusted reader remains separate from real attainable owned measurement widths."],
    "execution":{"pytest":False,"product_imports":False,"network":False,"docker":False,"router":False,
        "planned":"Root orchestrates first68 affected modules plus5 architecture nodes after final source/test+peer read; static files/functions are not collected/runtime case counts."},
    "textual_migration_refusal":{"script":"migrate-runtime-clock-test-fixtures.py","actual_exit":1,
        "description":"An exact-text guard refused ambiguous HubRig rest/estimator replacement before writing that file; six earlier file migrations had completed. Four still-original helpers then changed via bounded continuation with original-byte checks.",
        "evidence":"Actual tool output, preserved script and all14pre-edit byte copies; not a pytest/runtime RED and no invented raw log."},
    "limitations":["No full R11/current ENTRY/source authentication/complete69+P compiler/qualityUTC/durable/dispatch/aggregate lifetime acceptance.",
        "Controlled fake MarketRest is a source fact fixture, not native bootstrap authority; native admin and raw-client identity controls remain separate.",
        "Existing corpus raw results93/98 and prior171/175 remain unchanged historical evidence, not rerun by this author."]}
jsonpath=CACHE/"runtime-clock-hooks-test-freeze.json"
with jsonpath.open("xb") as handle:handle.write((json.dumps(result,indent=2)+"\n").encode())
mdpath=CACHE/"runtime-clock-hooks-test-freeze.md"
text="""# Exact sixteen-file runtime clock test freeze

All16 owned files are listed with full SHA256 under JSON.files, not only reselected allowed paths. Source freezec1fec305 and every one of its11 current product hashes match. Accepted test_clock_service.py remains byte-exactaf664b5b. First syntax-valid16 candidate and all14 pre-edit originals are recoverable, with baseline→final and first→final diffs for every file.

Final actual Ruff check, format check and ordinary strict mypy --no-incremental pass on all16 files. Raw first53Ruff/13format/2own typing failures, safe repair, and the later one-long-name failure remain explicit. The only callback typing repair uses the actual native invalidation cell, returning None while publishing the actual owner change. No product code is edited by this author.

STALE tests use genuine book publication during the real source await with still-usable history. Single retry is completion anchored after a long await; mixed install+STALE retains prior successstamp and forces fullround retry; repeated capped retries use unique real CLOSE decisions and actual commits, not invalidation as a proxy for the usable-clock branch. Real pending-clock production logic is exercised rather than synthesizing reports. Existing financial/parser/weight/signing/candle/history negative targets retain valid new collaborators and their intended exceptions.

No pytest, product import, network, Docker or router call has run here. Root/peer final read and actual composed runtime remain required. No fullR11/currentENTRY/source authority/durable/dispatch/qualityUTC or full temporal compiler acceptance is claimed.
"""
with mdpath.open("x",encoding="utf8",newline="\n") as handle:handle.write(text)
print(json.dumps({"freeze":pin(jsonpath),"md":pin(mdpath),"files":len(outfiles),"final_static_receipt":pin(last)}))
