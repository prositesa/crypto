"""Independent private frame fixture preparation review; no product imports/tests."""
import ast
import hashlib
import json
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
packetfile=HERE/"packet.json"
assert sha(packetfile)=="9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8"
p=load(packetfile)
assert len(p["evidence_pins"])==90 and len(p["external_pins"])==3
for name,d in p["evidence_pins"].items():
    assert sha(HERE/name)==d,name
for name,d in p["external_pins"].items():
    assert sha(ROOT/name)==d,name
pins=p["source_pins"]
new=p["new2"]
assert len(pins)==24 and len(new)==2
assert {x.relative_to(HERE/"source").as_posix():sha(x) for x in (HERE/"source").rglob("*") if x.is_file()}==pins
for name,d in pins.items():
    if name not in new:assert sha(ROOT/name)==d
    else:assert not (ROOT/name).exists()
fixture="tests/unit/brain/framed_exchange_fixture.py"
test="tests/unit/brain/test_framed_exchange_boundary.py"
assert pins[fixture]=="a00bf18f7feed7ab872769bbba2a6c1329dc2c769376cf911a7cbe09c6c5790f"
assert pins[test]=="9883adf39adde14fc692cdf54e7d396cd89e5d8b3481e3599d29444318be6342"
for name,row in new.items():
    tree=ast.parse((HERE/"source"/name).read_bytes())
    assert hashlib.sha256(ast.dump(tree,include_attributes=False).encode()).hexdigest()==row["whole_AST_sha256"]
tree=ast.parse((HERE/"source"/test).read_bytes())
assert sum(isinstance(n,ast.FunctionDef) and n.name.startswith("test_") for n in tree.body)==19
assert sum(isinstance(n,ast.Assert) for n in ast.walk(tree))==74
utility=ROOT/".cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/audit_combined_full_01a16039.py"
assert sha(utility)=="58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
count=runpy.run_path(str(utility),run_name="AST_forecast_only")["count_cases"]
assert count(HERE/"source"/test)==(52,[]) and count(HERE/"source"/fixture)==(0,[])
staticfile=HERE/p["static_receipt"]["path"]
assert sha(staticfile)==p["static_receipt"]["sha256"]=="f35123a1573d328386e1d971fb08452fd33d9d2dd9678291a3b4cdb5be9dbfa3"
s=load(staticfile)
assert s["status"]=="PASS" and s["source_pins"]==pins and len(s["tools"])==5
assert [x["exit"] for x in s["tools"]]==[0]*5 and s["findings"]==[]
assert s["no_product_runtime_import"] is True and s["pytest_collection_or_execution"] is False
assert s["architecture_projection_only_not_actual_gate"] is True and "NONCLEAR" in s["CFE_S01_actual_adoption"]
assert sha(HERE/"run_statics_v3.py")==s["helper_sha256"]
for i,row in enumerate(s["tools"]):
    stem=(str(i//2)+"-"+row["tool"]) if i<4 else "mypy"
    assert row["command"][-3:]==["--stdin-filename",row["path"],"-"] if i<4 else row["command"][-2:]==[fixture,test]
    for channel in ("stdout","stderr"):
        assert sha(staticfile.parent/(stem+"."+channel))==row[channel+"_sha256"]
    assert (staticfile.parent/(stem+".stderr")).read_bytes()==b""
assert "--strict" in s["tools"][-1]["command"] and "--follow-imports=silent" in s["tools"][-1]["command"]
assert len(s["original_scanner_helper_pins"])==7
for name,d in s["original_scanner_helper_pins"].items():
    assert sha(ROOT/name)==sha(HERE/"architecture-helpers"/name)==d
out={"status":"CLEAR_CACHE_PRIVATE_TEST_FIXTURE2_SOURCE_STATIC_PREPARATION_ONLY","reviewer":"/root/r11_feasibility","packet_sha256":sha(packetfile),"raw90_evidence_external3_exact":True,"source24_original21py_plus_config_raw_exact_NEW2_only":True,"NEW2_pins":{name:pins[name] for name in new},"read_full_fixture_and_all_new_tests":True,"static_forecast":{"families":19,"asserts":74,"cases":52,"collected_or_executed":0},"source_findings":[],"source_review":["Pure private test fixture uses original canonical context outbound_request once, captures inspection and original bound validate_result before the trusted fake port, encodes one original CALL_REQUEST frame and hands the same immutable bytes object to the port once.","Exact native response bytes and original MAX_FRAME_BYTES+header bound precede original decode_frame accepting CALL_RESULT only; no second wire/output parser or placeholder transport result is fabricated. Original checked Parsed/Abstain remains separate from transport result.","Canonical GCE preservation is limited to actual outbound/inspection/validation stages. Port/codec errors, including donated canonical errors, map fixed UNAVAILABLE; unexpected validator return type is refused. Ordinary failures unwind through cleared helper frames before a new fixed own error, while BaseException identity is retained through finally.","Whole frame header+payload hashes are exact fake-port byte facts, distinct from full/market pack hashes. Fixed repr does not sanitize nested INTERNAL output; no delivery/readiness/journal/clock/provider authority or malicious same-process callback isolation is claimed."],"test_oracle_review":"Read all19 families: real original FORECAST/ADVISOR/DECISION roundtrips/identity of encoded bytes, caller-DTO mutation detachment, transport-vs-parser abstentions, original identity/chronology/pack/probe and B1 malformed/oversize/foreign-type failures, source-stage donated-error controls, bound-method/frame cleanup, process-control identity, full-pack versus market/frame hash distinctions and real B2 numeric range failure. All remain unexecuted source oracles.","statics":{"platform":"Windows host tools","Ruff2":0,"format2":0,"strict_NEW2_follow_imports_silent":0,"original_helper7_projection_findings":0,"receipt_sha256":sha(staticfile)},"existing_CFE_S01_actual_scope":"NONCLEAR unchanged; no production namespace/module/init/API opened or actual source adopted.","review_operations":"Stdlib artifact/AST/hash inspection only; no test/tool/product import/runtime/network/model calls or actual/source/shared docs/Git edits.","historical_static_RED_preserved":p["epoch_history"],"functional_or_actual_acceptance":False,"whole_or_full_R11_acceptance":False,"limits":"Private fake-byte-port mechanics only. Trusted callback/context conventions retained; external/caller frames and immutable copies cannot be erased. Runtime harness, four fresh legs and any causal controls need separate root grants; no old139 or prior source tests credited as new runtime.","auditor_sha256":sha(Path(__file__))}
target=HERE/"source-static-independent-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out,indent=2)+"\n")
print(target.as_posix(),sha(target))
