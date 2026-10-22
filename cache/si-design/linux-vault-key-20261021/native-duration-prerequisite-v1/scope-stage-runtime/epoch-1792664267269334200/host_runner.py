"""Nine fresh ARM cohorts plus one reused complete A43; explicit root release + later actual guard required."""
import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
assert ROOT.name=="CRYPTO"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
pins=lambda b:{p.relative_to(b).as_posix():sha(p) for p in sorted(b.rglob("*")) if p.is_file()}
def write(p,value):
 assert not p.exists(),p
 p.write_bytes((json.dumps(value,indent=2)+"\n").encode())
def git(*args):
 return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=ROOT)

def check_actual_guard(guard):
 """Protect current shared actual state without copying it into old tested981."""
 assert guard["schema"]=="duration-arm-split.actual-guard.v1"
 assert Path(guard["workspace"]).resolve()==ROOT
 assert git("branch","--show-current").decode().strip()==guard["branch"]=="main"
 assert git("rev-parse","HEAD").decode().strip()==guard["head"]
 assert git("rev-parse","origin/main").decode().strip()==guard["origin_main"]==guard["head"]
 assert git("status","--porcelain").decode()==guard["git_status_porcelain"]
 discovered=set(git("ls-files","--cached","--others","--exclude-standard","-z").decode().split("\0"))- {""}
 assert ".claude/settings.json" in discovered
 discovered.remove(".claude/settings.json")
 assert discovered==set(guard["actual_source_pins"])
 assert len(discovered)==guard["actual_filtered_file_count"]
 for rel,h in guard["actual_source_pins"].items():
  path=(ROOT/rel).resolve()
  assert path.is_relative_to(ROOT) and ".claude" not in path.parts and not path.name.lower().startswith(".env")
  assert sha(path)==h
 assert git("ls-files","-s","--",".claude/settings.json").decode()==guard["excluded_tracked_Claude_config_git_metadata"]
 known_memory={"C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md","C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md"}
 assert {Path(p).as_posix() for p in guard["shared_memory_pins"]}==known_memory
 assert all(sha(Path(p))==h for p,h in guard["shared_memory_pins"].items())

args_parser=argparse.ArgumentParser()
args_parser.add_argument("--execute",action="store_true",required=True)
args_parser.add_argument("--root-release",type=Path,required=True)
args=args_parser.parse_args()
release=read(args.root_release)
assert release["status"]=="ROOT_RELEASE_DURATION_ARM_SCOPE_STAGE_FENCES_TWO_COHORTS"
for key,rel in {
 "host_runner_sha256":"scope_stage_host_linux_01a16039_v1.py","inner_runner_sha256":"scope_stage_inner_linux_01a16039_v1.py",
 "plan_sha256":"scope-stage-plan-linux-v1.json","runtime_source981_pins_sha256":"runtime-source981-pins.json",
 "source_static_packet_sha256":"packet.json","root_source_static_review_sha256":"source-static-completed-root-review-v1.json",
 "independent_source_static_review_sha256":"source-static-completed-independent-peer-r11-v1.json",
 "independent_RED_peer_sha256":"runtime-stopped-RED-independent-peer-r11-v2.json",
 "independent_RED_manifest_sha256":"runtime-stopped-RED-manifest-independent-addendum-r11-v1.json",
}.items():assert release[key]==sha(HERE/rel)
actual_guard_path=Path(release["actual_guard_path"]).resolve()
assert actual_guard_path.is_relative_to(HERE) and sha(actual_guard_path)==release["actual_guard_sha256"]
actual_guard=read(actual_guard_path)
check_actual_guard(actual_guard)
# The latest terminal RED must be dual-closed before a new diagnostic release.
for label in ("prior_single_root_review", "prior_single_independent_execution_review"):
 path=Path(release[label+"_path"]).resolve()
 assert path.is_relative_to(HERE) and sha(path)==release[label+"_sha256"]
assert release["prior_single_author_packet_sha256"]==sha(HERE/"arm-single-runtime-completed-author-packet-r11-v1.json")=="04cca835caee230da830f97dcc318c30a8dcef8c6e324c442c681fe9b88f70cc"
plan=read(HERE/"scope-stage-plan-linux-v1.json")
expected=read(HERE/"runtime-source981-pins.json")
assert len(expected)==981 and pins(HERE/"runtime-source")==expected
assert all(sha(HERE/"candidate"/p)==sha(HERE/"frozen-candidate6"/p)==h for p,h in plan["candidate6_pins"].items())
def check_reused46():
 retained={}
 for leg,reuse in plan["retained_complete46_per_leg"].items():
  assert all(sha(HERE/p)==h for p,h in reuse["artifact_pins"].items())
  ids=[]
  for contribution in reuse["contributions"]:
   prior=read(HERE/contribution["receipt_path"])
   proof=read(HERE/contribution["proof_path"])
   assert prior["status"]=="GREEN_SELECTED_COHORT_ONLY" and prior["exit"]==0 and not prior["timed_out"]
   assert proof["all_selected_passed_no_skips_errors"] and prior["private_source981_pins_sha256"]==sha(HERE/"runtime-source981-pins.json")
   assert proof["reports"]==[{"nodeid":n,"when":w,"outcome":"passed","longrepr":None} for n in proof["collected_unique_nodeids"] for w in ("setup","call","teardown")]
   ids.extend(proof["collected_unique_nodeids"])
  assert ids==reuse["complete_ids"] and len(ids)==len(set(ids))==46
  retained[leg]=ids
 return retained
check_reused46()
cohorts=plan["cohorts"]
assert [(g["leg"],g["cohort"],g["expected_cases"]) for g in cohorts]==[("A","SCOPE",1),("B","SCOPE",1)]
assert all(g["architecture"]=="arm64" and g["hard_timeout_seconds"]==300 for g in cohorts)
outbase=HERE/"scope-stage-runtime"/("epoch-"+str(time.time_ns()))
outbase.mkdir(parents=True)
control=outbase/"control";control.mkdir()
for source,dest in (("scope_stage_inner_linux_01a16039_v1.py","run_inner.py"),("scope-stage-plan-linux-v1.json","runtime-plan.json"),("runtime-source981-pins.json","runtime-source981-pins.json")):
 shutil.copyfile(HERE/source,control/dest)
shutil.copyfile(Path(__file__),outbase/"host_runner.py")
write(outbase/"start.json",{"root_release_path":str(args.root_release),"root_release_sha256":sha(args.root_release),"actual_guard_path":str(actual_guard_path),"actual_guard_sha256":sha(actual_guard_path),"old_private_source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"status":"TWO_SCOPE_ONLY_STAGE_FENCE_COHORTS_RETAIN_46EACH_SEQUENTIAL_MAXONE_NO_BASELINE_REPEAT","cohorts":cohorts})
print(json.dumps({"event":"START","directory":str(outbase)}),flush=True)
rows=[]
for group in cohorts:
 check_actual_guard(actual_guard)
 assert pins(HERE/"runtime-source")==expected
 leg,cohort=group["leg"],group["cohort"]
 out=outbase/("arm64-"+leg+"-"+cohort);out.mkdir()
 image=plan["images"]["arm64"]
 command=["docker","run","--rm","--pull=never","--name","duration-arm-single-"+uuid.uuid4().hex[:12],
  "--label","codex.task=duration-arm-single-cache47","--platform","linux/arm64","--network","none","--read-only","--user","1000:1000","--memory","512m",
  "--cap-drop","ALL","--security-opt","no-new-privileges","--tmpfs","/tmp:rw,exec,mode=1777,size=536870912",
  "--mount","type=bind,source="+str(HERE/"runtime-source")+",target=/prototype,readonly",
  "--mount","type=bind,source="+str(control)+",target=/control,readonly","--workdir","/prototype",
  "--env","HYPOTHESIS_PROFILE=gate","--env","LC_ALL="+("C" if leg=="A" else "C.UTF-8"),"--env","PYTHONUTF8="+("0" if leg=="A" else "1")]
 if leg=="B":command.extend(["--env","LANG=C.UTF-8","--env","TZ=UTC"])
 command.extend(["--entrypoint","/opt/venv/bin/python",image,"-I","-B","-X","utf8="+("0" if leg=="A" else "1"),"/control/run_inner.py",leg,"arm64",cohort])
 write(out/"start.json",{"command":command,"image":image,"cohort":group,"actual_guard_sha256":sha(actual_guard_path),"private_source981_pins_sha256":sha(HERE/"runtime-source981-pins.json")})
 started=time.monotonic()
 timed_out=False
 cleanup={"owned_name":command[command.index("--name")+1],"kill_attempted":False,"kill_exit":None,"kill_timeout":False,"query_exit":None,"query_timeout":False,"owned_absence_confirmed":False}
 try:
  done=subprocess.run(command,capture_output=True,timeout=300,check=False)
  stdout,stderr,code=done.stdout,done.stderr,done.returncode
 except subprocess.TimeoutExpired as error:
  timed_out=True
  stdout,stderr,code=error.stdout or b"",error.stderr or b"",124
  name=command[command.index("--name")+1]
  cleanup["kill_attempted"]=True
  cleanup["kill_command"]=["docker","kill",name]
  try:
   killed=subprocess.run(cleanup["kill_command"],capture_output=True,timeout=30,check=False)
   kill_stdout,kill_stderr=killed.stdout,killed.stderr
   cleanup["kill_exit"]=killed.returncode
  except subprocess.TimeoutExpired as kill_error:
   kill_stdout,kill_stderr=kill_error.stdout or b"",kill_error.stderr or b""
   cleanup["kill_timeout"]=True
  except Exception as kill_error:
   kill_stdout,kill_stderr=b"",b""
   cleanup["kill_error_type"]=type(kill_error).__name__
  (out/"timeout-kill-stdout.txt").write_bytes(kill_stdout);(out/"timeout-kill-stderr.txt").write_bytes(kill_stderr)
 # Confirm absence after every owned run, including timeout. Never inspect/kill another name.
 cleanup["query_command"]=["docker","ps","-a","--filter","name=^/"+cleanup["owned_name"]+"$","--format","{{.ID}} {{.Names}}"]
 try:
  queried=subprocess.run(cleanup["query_command"],capture_output=True,timeout=30,check=False)
  query_stdout,query_stderr=queried.stdout,queried.stderr
  cleanup["query_exit"]=queried.returncode
  cleanup["owned_absence_confirmed"]=queried.returncode==0 and query_stdout.strip()==b""
 except subprocess.TimeoutExpired as query_error:
  query_stdout,query_stderr=query_error.stdout or b"",query_error.stderr or b""
  cleanup["query_timeout"]=True
 except Exception as query_error:
  query_stdout,query_stderr=b"",b""
  cleanup["query_error_type"]=type(query_error).__name__
 (out/"owned-container-query-stdout.txt").write_bytes(query_stdout);(out/"owned-container-query-stderr.txt").write_bytes(query_stderr)
 cleanup["query_stdout_sha256"]=sha(out/"owned-container-query-stdout.txt")
 cleanup["query_stderr_sha256"]=sha(out/"owned-container-query-stderr.txt")
 write(out/"owned-container-cleanup.json",cleanup)
 (out/"stdout.txt").write_bytes(stdout);(out/"stderr.txt").write_bytes(stderr)
 metadata_errors=[]
 proof=None
 xml_ids=[]
 try:
  values=[line.split(b" ",1)[1] for line in stdout.splitlines() if line.startswith(b"DURATION_ARM_COHORT_RESULT ")]
  assert len(values)==1
  proof=json.loads(values[0])
  (out/"report.xml").write_bytes(base64.b64decode(proof.pop("junit_raw_base64"),validate=True))
  assert sha(out/"report.xml")==proof["junit_raw_sha256"]
  write(out/"proof.json",proof)
  xml=ET.fromstring((out/"report.xml").read_bytes())
  xml_ids=[v.attrib["classname"].replace(".","/")+".py::"+v.attrib["name"] for v in xml.iter("testcase")]
  assert not any(list(xml.iter(k)) for k in ("failure","error","skipped"))
 except Exception as metadata_error:
  metadata_errors.append(type(metadata_error).__name__)
 vv=[]
 try:
  vv=[m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$",stdout,re.MULTILINE)]
 except Exception as vv_error:
  metadata_errors.append("vv-"+type(vv_error).__name__)
 fences=[]
 try:
  for line in stdout.splitlines():
   if not line.startswith(b"DURATION_SCOPE_STAGE_FENCE "):continue
   item=json.loads(line.split(b" ",1)[1])
   assert type(item) is dict and set(item)=={"stage","tool_monotonic_ns","architecture","leg","pytest_exit"}
   assert type(item["stage"]) is str and item["stage"]==plan["stage_order"][len(fences)]
   assert type(item["tool_monotonic_ns"]) is int and item["tool_monotonic_ns"]>=0
   assert not fences or item["tool_monotonic_ns"]>=fences[-1]["tool_monotonic_ns"]
   assert item["architecture"]=="arm64" and item["leg"]==leg
   assert item["pytest_exit"] is None if item["stage"]!="PYTEST_RETURNED" else type(item["pytest_exit"]) is int
   fences.append(item)
 except Exception as stage_error:
  metadata_errors.append("stage-"+type(stage_error).__name__)
 source_exact=False
 actual_exact=False
 try:
  source_exact=pins(HERE/"runtime-source")==expected
  check_actual_guard(actual_guard);actual_exact=True
 except Exception as source_error:
  metadata_errors.append("source-guard-"+type(source_error).__name__)
 try:
  green=(len(fences)==len(plan["stage_order"]) and fences[1]["pytest_exit"]==0 and code==0 and not timed_out and cleanup["owned_absence_confirmed"] and not metadata_errors and proof is not None and proof["all_selected_passed_no_skips_errors"] and proof["cohort"]==cohort and proof["leg"]==leg and vv==proof["collected_unique_nodeids"]==xml_ids and set(vv)==set(group["expected_nodeids"]) and len(vv)==len(set(vv))==group["expected_cases"] and source_exact and actual_exact)
 except Exception as metadata_error:
  metadata_errors.append("result-"+type(metadata_error).__name__);green=False
 receipt={"status":"GREEN_SELECTED_COHORT_ONLY" if green else "RED_STOP_REMAINING_COHORTS","architecture":"arm64","leg":leg,"cohort":cohort,"command":command,"image":image,"exit":code,"timed_out":timed_out,"seconds":round(time.monotonic()-started,3),"proof":proof,"metadata_errors":metadata_errors,"xml_nodeids":xml_ids,"owned_absence_confirmed":cleanup["owned_absence_confirmed"],"owned_cleanup_sha256":sha(out/"owned-container-cleanup.json"),"private_source981_before_after_exact":source_exact,"actual_guard_before_after_exact":actual_exact,"actual_guard_sha256":sha(actual_guard_path),"private_source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"successful_unique_vv_nodeids":vv,"stdout_sha256":sha(out/"stdout.txt"),"stderr_sha256":sha(out/"stderr.txt"),"old_AMD_or_ARM45_partial_credit_donated":False,"old37_or_unrelated_suites_run":False,"actual_source_or_memory_modified":False,"stage_fences":fences,"last_completed_stage":fences[-1]["stage"] if fences else None,"fences_are_control_tool_only":True,"latency_cause_proven":False}
 write(out/"receipt.json",receipt)
 rows.append({"directory":out.name,"receipt_sha256":sha(out/"receipt.json"),"status":receipt["status"],"exit":code,"observed_unique_vv":len(vv)})
 print(json.dumps({"event":"COHORT_TERMINAL",**rows[-1]}),flush=True)
 if not green:break
complete=len(rows)==2 and all(r["status"]=="GREEN_SELECTED_COHORT_ONLY" for r in rows)
unions={}
if complete:
 retained=check_reused46()
 for leg in ("A","B"):
  fresh=read(outbase/("arm64-"+leg+"-SCOPE")/"proof.json")["collected_unique_nodeids"]
  assert len(fresh)==1 and not set(fresh)&set(retained[leg])
  assert set(fresh)|set(retained[leg])==set(plan["original47_expected_nodeids"])
  unions[leg]={"old_completed_cases_retained":46,"fresh_SCOPE":1,"cross_epoch_disjoint_union":47,"single47_run":False}
final_source_guard=True
try:
 check_actual_guard(actual_guard)
 assert pins(HERE/"runtime-source")==expected
 check_reused46()
except Exception:
 final_source_guard=False;complete=False
slot_free=bool(rows) and all(read(outbase/r["directory"]/"owned-container-cleanup.json")["owned_absence_confirmed"] for r in rows)
write(outbase/"terminal.json",{"status":"BOTH_SCOPE_STAGE_COHORTS_GREEN_RETAINED46_PLUS1_CROSS_EPOCH47_PER_LEG" if complete else "RED_STOPPED","cohorts":rows,"unions":unions,"root_release_sha256":sha(args.root_release),"actual_guard_sha256":sha(actual_guard_path),"private_source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"final_source_guard_exact":final_source_guard,"all_started_owned_names_absent_confirmed":slot_free,"cache_slot_free_claim":slot_free,"not_a_single47_run_or_four_new_47_legs":True,"AMD_rerun_or_old_ARM45_donation":False})
print(json.dumps({"event":"TERMINAL","directory":str(outbase),"complete":complete,"terminal_sha256":sha(outbase/"terminal.json")}),flush=True)
raise SystemExit(0 if complete else 1)
