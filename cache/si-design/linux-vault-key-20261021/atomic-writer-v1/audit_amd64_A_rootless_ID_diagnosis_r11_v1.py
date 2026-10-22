"""Independent terminal RED92 diagnosis; preserve raw and prove exact ID mapping."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
RUN=HERE/"fresh-runtime/epoch-1792645637543712300"
OUT=RUN/"amd64-A"
TEST="tests/safebox/vault/test_atomic_file_replace.py"
SOURCE="src/trader_safebox/vault/filevault.py"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
terminal=RUN/"terminal.json"
assert sha(terminal)=="e6a909314e908cb9e28f089a1e4afcc88c332b81d976f7d8d60e9b85e88067ea"
t=load(terminal)
assert t["status"]=="RED_STOPPED" and len(t["legs"])==1 and t["legs"][0]["exit"]==92
receipt=OUT/"receipt.json"
assert sha(receipt)=="3f9124858d4c04271c379a325eb59f87c27cf43975d77575cf53190105a981de"
r=load(receipt);proof=load(OUT/"proof.json")
assert r["exit"]==92 and r["status"]=="RED_STOP_REMAINING_LEGS" and r["proof"]==proof
assert r["architecture"]==proof["architecture"]=="amd64" and r["leg"]==proof["leg"]=="A"
assert proof["pytest_exit"]==0 and proof["all53_passed_no_skips_errors"] is False
assert r["successful_unique_vv_nodeids"]==[] and proof["collection_errors"]==[]
assert r["source_static_packet_sha256"]==t["source_static_packet_sha256"]=="2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca"
assert r["grant_sha256"]==t["grant_sha256"]=="35f2f539b9164cb46297b20aef5a6c51bae57c18f3747bb3d402ffa4d2b2961d"
packet=load(HERE/"source-static-preparation-packet-01a16039.json")
pins=packet["source21_pins"]
assert len(pins)==21 and pins==r["source21_pins"]==t["source21_pins"]==load(RUN/"source21-pins.json")
assert pins[SOURCE]=="ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1"
assert pins[TEST]=="ddadc7db2e8c1fb412204946e1d7dc11c9d301c17047cb8924760fa798e6ad88"
for name,d in pins.items():
    assert sha(HERE/"source"/name)==sha(HERE/"frozen-source21"/name)==sha(RUN/"source"/name)==d
scanners=load(RUN/"scanner13-pins.json")
assert len(scanners)==13 and all(sha(HERE/"statics/run0007/scanners"/n)==d for n,d in scanners.items())
assert proof["source21_before_after_exact"] and r["source_frozen_scanners_before_after_exact"]
assert proof["python"].startswith("3.14.8 ") and proof["machine"]=="x86_64"
assert proof["uid"]==proof["gid"]==1000 and proof["HOME"]=="/home/tester"
assert proof["LC_ALL"]==proof["locale"]=="C" and proof["PYTHONUTF8"]=="0" and proof["utf8_mode"]==0
assert proof["network_interfaces"]==["lo"] and proof["security_status"]=={"CapEff":"0000000000000000","NoNewPrivs":"1"}
assert proof["vault_test_mode"]=="0o700" and proof["unexpected_product_or_old_test_modules"]==[]
command=r["command"]
assert command[:2]==["docker","run"] and "--pull=never" in command and "--read-only" in command
assert r["image"]=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
assert command[command.index("--network")+1]=="none" and command[command.index("--user")+1]=="1000:1000"
mounts=[command[i+1] for i,x in enumerate(command) if x=="--mount"]
assert len(mounts)==2 and all(str(RUN) in x and x.endswith(",readonly") for x in mounts)
assert any(x.startswith("/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,") for x in command)
expected_pytest=["--strict-markers","-c","/control/pytest.ini","--confcutdir=/tmp/source/tests/safebox/vault","--import-mode=importlib","-p","no:cacheprovider","--basetemp=/tmp/pytest","-vv","--tb=short","--junitxml=/tmp/report.xml",TEST]
assert proof["pytest_command"]==expected_pytest
assert (RUN/"control/pytest.ini").read_bytes()==b"[pytest]\naddopts = --strict-markers\n"
harness=load(RUN/"harness-pins.json")
assert harness["host_runner"]=="dd4fc3c39020974b301e5ffe5676107cbcd822d25903c59218f6e70aa9192101"
for name,d in harness.items():
    if name!="host_runner":assert sha(RUN/name)==d
inner=(RUN/"control/run_inner.py").read_text()
assert '"-c","/control/pytest.ini"' in inner and '"--rootdir=' not in inner
assert 'all(node.startswith(target+"::") for node in proof.ids)' in inner
assert sha(OUT/"stdout.txt")==r["stdout_sha256"] and sha(OUT/"stderr.txt")==r["stderr_sha256"]
assert (OUT/"stderr.txt").read_bytes()==b""
raw=(OUT/"stdout.txt").read_text(encoding="utf-8")
assert "rootdir: /control" in raw and "collecting ... collected 53 items" in raw
assert re.search(r"(?m)^=+ 53 passed in [0-9.]+s =+$",raw)
markers=[json.loads(line.removeprefix("ATOMIC_RUNTIME_RESULT ")) for line in raw.splitlines() if line.startswith("ATOMIC_RUNTIME_RESULT ")]
assert len(markers)==1
marker=markers[0];xml=base64.b64decode(marker.pop("junit_raw_base64"),validate=True)
assert marker==proof and xml==(OUT/"report.xml").read_bytes()
assert hashlib.sha256(xml).hexdigest()==proof["junit_raw_sha256"]
hooks=proof["collected_unique_nodeids"]
assert len(hooks)==len(set(hooks))==53 and all(x.startswith("::test_") for x in hooks)
phases=Counter((x["nodeid"],x["when"],x["outcome"]) for x in proof["reports"])
assert len(proof["reports"])==159 and phases==Counter((node,phase,"passed") for node in hooks for phase in ("setup","call","teardown"))
assert len(proof["families"])==22 and set(proof["families"])=={x.split("[",1)[0] for x in hooks}
vv=re.findall(r"(?m)^\.\./\.\./control(::\S+) <- \.\./tmp/source/(tests/safebox/vault/test_atomic_file_replace\.py) PASSED \[\s*\d+%\]$",raw)
assert len(vv)==53 and [node for node,module in vv]==hooks and {module for node,module in vv}=={TEST}
xml_tree=ET.fromstring(xml)
suites=list(xml_tree.iter("testsuite"))
assert len(suites)==1 and {k:suites[0].attrib[k] for k in ("tests","failures","errors","skipped")}=={"tests":"53","failures":"0","errors":"0","skipped":"0"}
cases=list(xml_tree.iter("testcase"))
assert len(cases)==53 and [x.attrib["name"] for x in cases]==[x.removeprefix("::") for x in hooks]
assert all(x.attrib["classname"]=="" and len(x)==0 for x in cases)
canonical=[TEST+node for node in hooks]
assert len(canonical)==len(set(canonical))==53
assert r["original_reader70_composition133_and_old_suites_executed"] is False and r["causal_checks_executed"] is False
for name,d in pins.items():assert sha(HERE/"source"/name)==sha(HERE/"frozen-source21"/name)==sha(RUN/"source"/name)==d
out={"status":"CLOSED_INDEPENDENT_AMD64_A_TERMINAL_HARNESS92_WITH_OBSERVED53_FUNCTIONAL_PASS_ID_MAPPING_PROVEN","reviewer":"/root/r11_feasibility","terminal_RED92_preserved_sha256":sha(terminal),"receipt_RED92_preserved_sha256":sha(receipt),"harness_acceptance":False,"all_four_leg_acceptance":False,"source_or_test_failure_claimed":False,"actual_pytest53_pass_observed":True,"pytest_exit":0,"harness_exit":92,"exact_unique_hook_vv_arrow_XML_correspondence":True,"hook_shape":"::test... rootless because fixed -c /control/pytest.ini selected /control rootdir","raw_vv_shape":"../../control::test... <- ../tmp/source/tests/safebox/vault/test_atomic_file_replace.py","canonical_names_metadata_only":canonical,"observed":{"collected":53,"call_passed":53,"setup_call_teardown_passed":159,"families":22,"skips":0,"errors":0,"failed":0,"architecture":"amd64","leg":"A","LC_ALL":"C","utf8_mode":0},"source21_base20_frozen21_scanners13_exact":True,"environment_and_private_mounts_match_grant":True,"raw_pins":{n:sha(OUT/n) for n in ("stdout.txt","stderr.txt","report.xml","proof.json","receipt.json")},"harness_pins":harness,"root_cause":"Original harness applied path-prefix guard to rootless original pytest nodeids and used a vv parser expecting canonical path at line start. All source/test operations passed, but all53 flag became false solely because prefix condition was false and host vv count stayed0, yielding explicit92. No raw row is rewritten or labelled as original harness GREEN.","reuse_boundary":"An independent metadata addendum can bind this observed AMD64-A cohort to canonical module IDs using exact arrow and XML correspondence; it does not change RED92 or accept remaining legs. Root must explicitly authorize any reuse and harness-only remaining3 continuation; no repeat AMD64-A is proposed.","next_proposal_only":"Set explicit --rootdir=/tmp/source in fresh harness; preserve all existing source/test/assertion/timeout/locale/environment and run only missing amd64-B/arm64-A/arm64-B after root grant. Independent final4 evidence must distinguish this diagnosed original epoch from remaining fresh3.","review_operations":"Stdlib raw/JSON/XML/hash only, no product import, tool/test/Docker rerun, actual edits or mutation of existing runtime artifacts.","whole_or_SI3_or_actual_acceptance":False,"findings":[],"auditor_sha256":sha(Path(__file__))}
target=RUN/"metadata-diagnosis-independent-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out,indent=2)+"\n")
print(target.as_posix(),sha(target))
