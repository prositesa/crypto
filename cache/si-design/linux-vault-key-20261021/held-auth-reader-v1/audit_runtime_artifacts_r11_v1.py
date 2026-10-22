"""Independent execution-artifact review, not independent review of author's source."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
allpins=lambda b:{p.relative_to(b).as_posix():sha(p) for p in sorted(b.rglob("*")) if p.is_file()}
pp=HERE/"runtime-four-completed-packet-linux-01a16039-v1.json"
assert sha(pp)=="9302d1d2c6572704dc55b380092c40525158ac8e02e82ec32772a4c51ea03241"
packet=read(pp)
for k in ("terminal","source_static_packet","root_source_static_review","independent_source_static_review","harness_review","runtime_release","runtime_plan"):
 ref=packet[k];assert sha(HERE/ref["path"])==ref["sha256"]
ev=packet["evidence"]
assert sha(HERE/ev["path"])==ev["sha256"]
evidence=read(HERE/ev["path"])
assert len(evidence)==ev["count"]==140
for rel,h in evidence.items():
 path=(HERE/rel).resolve();assert path.is_relative_to(HERE) and sha(path)==h
plan=read(HERE/packet["runtime_plan"]["path"])
release=read(HERE/packet["runtime_release"]["path"])
run=HERE/packet["epoch"]
terminal=read(HERE/packet["terminal"]["path"])
assert sha(run/"terminal.json")=="d79c030eb92e6ae74c82d4de6e4a8c28ff12dea7bf77e0874309c98b4eea84d8"
assert terminal["status"]=="FOUR_FRESH_98_GREEN"
assert release["status"]=="ROOT_RELEASE_HELD_AUTH_READER98_RUNTIME_FOUR_LEGS" and release["functional_slot_released"] is True
expected=read(HERE/"source22-pins.json")
assert len(expected)==22 and sha(HERE/"source22-pins.json")==plan["source22_pins_sha256"]==release["runtime_source22_pins_sha256"]
for directory in ("source","frozen-source22","runtime-source22",str(run.relative_to(HERE)/"source22")):
 assert allpins(HERE/directory)==expected
assert expected["src/trader_safebox/vault/filevault.py"]=="333ecd0ca6f3ae08f86a02894ff002abfffd3a09d6131bb686f6ab1aad9f0396"
assert expected["tests/safebox/vault/test_held_index_auth.py"]=="713e401e45b9b6d432335b26f48413c2a562f76c644c9512b0599cafb437a28d"
assert expected["tests/safebox/vault/test_file_vault_read.py"]=="4cecca266135c118dfa614163cca2b6c08ed6d081f905d5916e8d1b1a4f5e2de"
assert sha(HERE/plan["host_path"])==plan["host_sha256"]==release["host_runner_sha256"]
assert sha(HERE/plan["inner_path"])==plan["inner_sha256"]==release["inner_runner_sha256"]
assert sha(run/"control/run_inner.py")==plan["inner_sha256"]
assert sha(run/"control/pytest.ini")==plan["pytest_ini_sha256"]==sha(HERE/"runtime-pytest.ini")==sha(HERE.parent/"authenticated-reader-v1/pytest.ini")
assert sha(run/"control/source22-pins.json")==plan["source22_pins_sha256"]
assert terminal["root_release_sha256"]==sha(HERE/packet["runtime_release"]["path"])
assert terminal["plan_sha256"]==sha(HERE/packet["runtime_plan"]["path"])
targets=["tests/safebox/vault/test_held_index_auth.py","tests/safebox/vault/test_file_vault_read.py"]
assert plan["module_selectors"]==targets and plan["leg_order"]==["amd64-A","amd64-B","arm64-A","arm64-B"]
rows=[];firstids=None;owned={}
for idx,name in enumerate(plan["leg_order"]):
 out=run/name
 r=read(out/"receipt.json");proof=read(out/"proof.json");start=read(out/"start.json")
 assert sha(out/"receipt.json")==terminal["legs"][idx]["receipt_sha256"]==packet["legs"][idx]["receipt_sha256"]
 assert r["exit"]==proof["pytest_exit"]==0 and r["status"]=="GREEN_98_NEW28_AFFECTED_READER70"
 assert r["timed_out"] is False and r["metadata_errors"]==[] and r["proof"]==proof
 assert r["stdout_sha256"]==sha(out/"stdout.txt") and r["stderr_sha256"]==sha(out/"stderr.txt")
 raw=(out/"stdout.txt").read_bytes()
 envs=[json.loads(v.split(b" ",1)[1]) for v in raw.splitlines() if v.startswith(b"HELD_AUTH_RUNTIME_ENV ")]
 payloads=[json.loads(v.split(b" ",1)[1]) for v in raw.splitlines() if v.startswith(b"HELD_AUTH_RUNTIME_RESULT ")]
 assert len(envs)==len(payloads)==1
 payload=payloads[0]
 assert base64.b64decode(payload.pop("junit_raw_base64"),validate=True)==(out/"report.xml").read_bytes()
 assert payload==proof and all(proof[k]==v for k,v in envs[0].items())
 assert proof["junit_raw_sha256"]==sha(out/"report.xml")
 ids=proof["collected_unique_nodeids"]
 vv=[m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$",raw,re.MULTILINE)]
 assert len(ids)==len(set(ids))==98 and ids==vv==r["successful_unique_vv_nodeids"]
 assert len({v.split("[",1)[0] for v in ids})==39
 counts=dict(Counter(v.split("::",1)[0] for v in ids))
 assert counts==proof["cases_by_file"]=={targets[0]:28,targets[1]:70}
 phases=proof["reports"]
 assert len(phases)==294 and all(v["outcome"]=="passed" for v in phases)
 assert Counter((v["nodeid"],v["when"]) for v in phases)==Counter({(v,w):1 for v in ids for w in ("setup","call","teardown")})
 assert proof["collection_errors"]==proof["deselected_nodeids"]==proof["unexpected_product_or_kernel_modules"]==[]
 xml=ET.fromstring((out/"report.xml").read_bytes())
 xids=[v.attrib["classname"].replace(".","/")+".py::"+v.attrib["name"] for v in xml.iter("testcase")]
 assert xids==ids==r["xml_nodeids"]
 assert not any(list(xml.iter(k)) for k in ("failure","error","skipped"))
 for field in ("source22_private_before","source22_ro_before","source22_private_after","source22_ro_after"):assert proof[field]==expected
 assert r["host_source22_before_after_exact"] and r["source22_pins"]==expected
 assert proof["all98_passed_no_skips_errors_deselections"]
 assert proof["hypothesis_profile"]=={"max_examples":500,"derandomize":True,"database":None,"deadline":None,"property_examples_executed_claim":False}
 arch,leg=name.split("-")
 assert proof["leg"]==leg and proof["architecture"]==arch and proof["python"].startswith("3.14.8 ")
 assert proof["machine"]=={"amd64":"x86_64","arm64":"aarch64"}[arch]
 assert proof["uid"]==proof["gid"]==1000 and proof["HOME"]=="/home/tester"
 assert proof["LC_ALL"]==("C" if leg=="A" else "C.UTF-8") and proof["PYTHONUTF8"]==str(int(leg=="B")) and proof["utf8_mode"]==int(leg=="B")
 assert leg=="A" or proof["TZ"]=="UTC"
 assert proof["network_interfaces"]==["lo"] and proof["security_status"]=={"CapEff":"0000000000000000","NoNewPrivs":"1"}
 assert proof["vault_test_mode"]=="0o700"
 flags={v.split()[4]:v.split()[5].split(",") for v in proof["mountinfo_relevant"]}
 assert set(flags)=={"/","/tmp","/vault-test","/prototype","/control"}
 assert all("ro" in flags[v] for v in ("/","/prototype","/control")) and all("rw" in flags[v] for v in ("/tmp","/vault-test"))
 cmd=r["command"]
 assert cmd==start["command"] and r["image"]==start["image"]==plan["images"][arch]
 for flag,value in (("--platform","linux/"+arch),("--network","none"),("--user","1000:1000"),("--memory","512m"),("--cap-drop","ALL"),("--security-opt","no-new-privileges")):
  assert cmd[cmd.index(flag)+1]==value
 assert "--read-only" in cmd and "--pull=never" in cmd and "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1" in cmd
 mounts=[cmd[i+1] for i,v in enumerate(cmd) if v=="--mount"]
 assert mounts==["type=bind,source="+str(run/"source22")+",target=/prototype,readonly","type=bind,source="+str(run/"control")+",target=/control,readonly"]
 assert proof["pytest_command"][-2:]==targets and "--rootdir=/tmp/source" in proof["pytest_command"] and "--confcutdir=/tmp/source/tests/safebox/vault" in proof["pytest_command"]
 assert r["unchanged_kernel53_other_foundations_or_causal_executed"] is False
 owned[name]=cmd[cmd.index("--name")+1]
 if firstids is None:firstids=ids
 else:assert firstids==ids
 rows.append({"leg":name,"observed_unique_cases":98,"new28":28,"affected_original70":70,"families":39,"setup_call_teardown_reports_all_passed":294,"receipt_sha256":sha(out/"receipt.json"),"stdout_sha256":sha(out/"stdout.txt"),"stderr_sha256":sha(out/"stderr.txt"),"xml_sha256":sha(out/"report.xml"),"proof_sha256":sha(out/"proof.json"),"seconds":r["seconds"]})
absence=packet["owned_container_absence"]
assert sha(HERE/absence["path"])==absence["sha256"]
absent=read(HERE/absence["path"])
assert absent["status"]=="OWNED_FOUR_ABSENT" and absent["terminal_sha256"]==packet["terminal"]["sha256"]
assert len(absent["queries"])==4
for q in absent["queries"]:
 assert q["owned_name"]==owned[q["leg"]] and q["exit"]==0 and q["absent"] is True
 assert q["read_only_query"]==["docker","ps","-a","--filter","name=^/"+q["owned_name"]+"$","--format","{{.ID}} {{.Names}}"]
 assert q["stdout_sha256"]==q["stderr_sha256"]==hashlib.sha256(b"").hexdigest()
assert len(set(owned.values()))==4
out={"status":"HELD_AUTH_INDEPENDENT_EXECUTION_ARTIFACT_REVIEW_CLOSED_98_EACH_FOUR_FRESH_LEGS","reviewer":"r11_feasibility / SAME root claim / 01a16039","review_role_disclosure":"This reviewer authored held-auth source extraction/tests. This is independent EXECUTION artifact review against linux_mail_review's separately authored runner, not an independent source review. Root and linux source/static reviews were separately closed and are pinned.","packet_sha256":sha(pp),"evidence140_raw_pins_recomputed_exact":True,"source22_runtime_RO_private_frozen_exact":True,"original_source_independent_peer_sha256":packet["independent_source_static_review"]["sha256"],"root_source_static_sha256":packet["root_source_static_review"]["sha256"],"harness_root_review_and_explicit_release_exact":True,"fresh_legs":rows,"successful_unique_ID_set98":firstids,"vv_hook_XML_phase_ID_correspondence_exact":True,"owned_four_unique_names_absent_records_bound":owned,"kernel53_or_other_suite_or_causal_rerun":False,"runtime_rerun_or_product_imports_by_reviewer":0,"findings":[],"acceptance":"Only private held-FD/auth extraction behavior and affected public-reader regression evidence. No transaction owner, held flock, duration, write/nonce/transform/capability/latestness/rollback/malicioussameUID/powerloss or actual SI3/fullR11 acceptance.","actual_source_HF_SAME2_git_sync_router_or_accounts_touched":False}
target=HERE/"runtime-four-completed-execution-peer-r11-v1.json"
assert not target.exists();target.write_bytes((json.dumps(out,indent=2)+"\n").encode())
print(json.dumps({"output":str(target),"sha256":sha(target),"each98":True,"freshlegs":4,"evidence":140,"source_author_disclosed_execution_only":True}))
