"""Narrow immutable timing refreeze after root's actual drive-source finding."""
import difflib
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
CACHE=Path(__file__).resolve().parent
oldpath=CACHE/"runtime-clock-hooks-test-freeze.json"
def pin(path):
    data=path.read_bytes()
    return {"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
assert pin(oldpath)["sha256"]=="6fe44929a5300f64e4319aaa6cc762d3915fdfecc5339079e0794683b6f671a4"
result=json.loads(oldpath.read_bytes())
lastpath=CACHE/"runtime-clock-hook-tests-timing-final-20261020T010810613283Z.json"
last=json.loads(lastpath.read_bytes())
assert last["all_pass"] and last["stable"]
changed=[]
for name,value in result["files"].items():
    actual=pin(ROOT/name)
    assert actual==last["after"][name]
    if actual["sha256"]!=value["sha256"]:changed.append(name)
    value.update(actual)
assert changed==["tests/unit/marketdata/test_clock_sync.py"]
name=changed[0]
value=result["files"][name]
for kind,initial in (("first-to-final",ROOT/value["first_syntax_valid"]),("baseline-to-final",ROOT/value["baseline_original"]),
    ("timing-only",CACHE/"runtime-clock-hooks-test-history/pre-timing-correction-6fe44929"/name)):
    diff="".join(difflib.unified_diff(initial.read_text().splitlines(keepends=True),(ROOT/name).read_text().splitlines(keepends=True),fromfile=str(initial.relative_to(ROOT)),tofile=name))
    path=CACHE/f"runtime-clock-hooks-tests-v2--{kind}--test_clock_sync.py.diff"
    with path.open("x",encoding="utf8",newline="\n") as handle:handle.write(diff)
    result["diffs"].append({"path":str(path.relative_to(ROOT)),**pin(path)})
    if kind!="timing-only":value[kind.replace("-","_")+"_diff"]=path.name
sourcefreeze=CACHE/"runtime-clock-hooks-source-freeze.json"
sources=json.loads(sourcefreeze.read_bytes())
assert pin(sourcefreeze)["sha256"]=="c1fec30555251b5ce5a6beaefb3b5fe2797d65e5566fe8d1355f86b1c2346f77"
assert all(pin(ROOT/name)["sha256"]==row["sha256"] for name,row in sources["files"].items())
assert pin(ROOT/result["unchanged_test"]["path"])["sha256"]==result["unchanged_test"]["sha256"]
result["previous_freeze"]={"path":str(oldpath.relative_to(ROOT)),**pin(oldpath),
    "preserved_all16":"runtime-clock-hooks-test-history/pre-timing-correction-6fe44929"}
result["status"]="EXACT16_TEST_FREEZE_V2_VIRTUAL_TIME_CORRECTION_STATICS_PASS_RUNTIME_UNRUN"
result["receipts"].extend({"path":str(path.relative_to(ROOT)),**pin(path)} for path in (
    CACHE/"runtime-clock-hook-tests-repair-20261020T010805613833Z.json",lastpath))
result["actual_static_history"].append("Root source-read found drive(...seconds) always advances its entire virtual duration: pre-runtime timing fixture defect, NOT a runtime RED. Only test_clock_sync.py changed; actual16 statics pass again on exact v2bytes. Formatter changed1file/15unchanged after recording2longline findings.")
result["pre_runtime_strengthening"].append("Zero-RTT new steps/rounds use drive(...,0); the long source uses exact7s. HC02/03 assert no call at deadline−1ns and actual HTTP-port call starts exactly at deadline; HC03 completion strictly exceeds previous successstamp and retries3actual requests. Cap test records literal actual call starts and exact5/10/20/40/60/60 intervals.")
path=CACHE/"runtime-clock-hooks-test-freeze-v2.json"
with path.open("xb") as handle:handle.write((json.dumps(result,indent=2)+"\n").encode())
md=CACHE/"runtime-clock-hooks-test-freeze-v2.md"
text="""# Exact sixteen-file test freeze v2 — virtual timing correction

The immutable first6fe44929 freeze and all16exact files remain recoverable. Only test_clock_sync.py changes here;15other claimed tests, frozen af664 clock-service test and all11 source files remain byte-exact. JSON.files contains all16new hashes for external verification, with updated clock-test baseline/first/timing-only diffs.

Root's pre-runtime source read identified that drive always advances its full supplied interval even when its task ends early. New zero-RTT cases now use drive(...,0); the long measured source advances exactly7s. Actual call timestamps prove deadline−1ns makes no call and deadline makes the single retry or all3full-round calls. The mixed completion is explicitly later than its preserved previous successstamp. Repeated caps prove literal call-start gaps5/10/20/40/60 and recovery after60, without accumulating0.1s drift.

This was a source-read fixture finding, not an executed runtime failure. The original6fe/raw84ad static evidence remains historical. Actual final Ruff/check, format/check and ordinary strict mypy --no-incremental all16 pass on the v2bytes. No pytest/product import/network/router execution occurred. Root/peer final read and first composed runtime remain pending; no fullR11/currentENTRY/source-authority/durability claim follows.
"""
with md.open("x",encoding="utf8",newline="\n") as handle:handle.write(text)
print(json.dumps({"freeze":pin(path),"md":pin(md),"changed":changed,"clock_test":pin(ROOT/changed[0]),"final_statics":pin(lastpath)}))
