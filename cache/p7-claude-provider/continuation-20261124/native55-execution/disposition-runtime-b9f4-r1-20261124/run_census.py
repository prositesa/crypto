from __future__ import annotations
import datetime, hashlib, importlib.util, json, sys, traceback, zipfile
from pathlib import Path
C=Path("C:/Users/NSDAA/CRYPTO")
AREA=Path(__file__).resolve().parent
HEAD="b9f4383aabb7d1e8dd11b2e149edb893a3632bf4"
BASE="f2402b80f09f614f7b59023e8e8e858cf2ea6e44"
LABEL="META-P7-CLI-CENSUS-B9F4-R1-20261124"
SOURCE=C/".cache/integration/p7-cli-disposition-source-b9f4-20261124"
PARENT=C/".cache/integration/frozen"
FROZEN=PARENT/LABEL
EVIDENCE=AREA/"evidence"
def require(ok, message):
    if not ok: raise RuntimeError(message)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    require(spec is not None and spec.loader is not None,"Tool unavailable")
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def observation(gate,stage):
    start=datetime.datetime.now(datetime.UTC).isoformat()
    link=gate.RouterLink.default("test2")
    code,raw=link.remote("cat /proc/loadavg /proc/meminfo",cwd=AREA,timeout_s=15)
    result={"scope":"OUTSIDE_PRODUCT_HORIZON_PUBLIC_LOAD_METADATA_NOT_PEAK_OR_PERFORMANCE_ACCEPTANCE","stage":stage,"target":"test2","read_started_utc":start,"read_ended_utc":datetime.datetime.now(datetime.UTC).isoformat(),"exit":code,"stdout":raw}
    q.receipt.write_json(AREA/("load-memory-"+stage+".json"),result)
    require(code==0,"Read-only load observation failed")
q=load("p7_census_qualify",C/"_wf/claude-85437152/qualify.py")
r=q.receipt
require(Path(sys.executable).resolve()==(C/".venv/Scripts/python.exe").resolve(),"Use existing development venv for Clock metadata")
bpath=C/".cache/p7-claude-provider/continuation-20261124/prerequisite-execution/B9F4-B-driver.stdout.txt"
b=json.loads(bpath.read_text(encoding="utf-8").splitlines()[-1])
require(b["head"]==HEAD and b["base"]==BASE and b["status"]=="GREEN" and b["gate_exit"]==0 and b["exit"]==0 and b["identity"]=="PROVEN_CLEAN_AND_UNCHANGED" and b["worktree_removed"] is True,"Actual exact-source x86 B is not GREEN")
require(sha(Path(b["archive"]))=="466f1426fbf14cd5f75923724456ff51dc4d64aed7eb2f717fb92aaa077d3544","B archive changed")
with zipfile.ZipFile(b["archive"]) as saved:
    require(saved.testzip() is None,"B archive CRC")
    pre=saved.read("workflow/pregate.stdout.txt").decode("utf-8")
require(any(line.startswith("PREGATE GREEN ") for line in pre.splitlines()),"Full pre-gate missing")
require(b["required"]==r.selected_scope(pre,"B") and r.selected_scope(pre,"A")==[],"Official affected B/A selection differs")
review=C/".cache/integration/p6-cli-disposition-adoption-01a20b61/central-clock-v1/independent-review.json"
require(sha(review)=="07f076f4045b39cfc9a7310c1137bc1d9ed35576eb9015bf51fcc753ce929699","Reviewed source evidence changed")
rv=json.loads(review.read_text());require(rv["status"]=="SOURCE_CLOCK2_CLOSED_0" and rv["scope"]["head"]==HEAD and rv["findings"]==[],"Exact source review")
require(sha(C/"_wf/claude-85437152/pregate.py")=="43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247","Reviewed finite policy changed")
source_id=r.ident(SOURCE)
require(source_id["head"]==HEAD and source_id["detached"] and not source_id["status_porcelain"],"Source input not exact clean detached")
require(q.common_dir(SOURCE)==q.common_dir(C),"Foreign repository")
require(not r.present(FROZEN) and not r.present(EVIDENCE),"Used operation label/evidence must be preserved")
record={"scope":"METADATA_ONLY_DIAGNOSTIC_NOT_QUALIFYING_NOT_NATIVE55_ACCEPTANCE","label":LABEL,"head":HEAD,"source":str(SOURCE),"frozen":str(FROZEN),"evidence":str(EVIDENCE),"x86_B_archive":b["archive"],"x86_A":"NOT_REQUIRED_BY_FULL_OFFICIAL_PRE_GATE","source_review_sha256":sha(review),"status":"PREPARING","native_case_accepted":False,"phase_accepted":False,"old_namespace_released":False,"worktree_removed":False}
r.write_json(AREA/"CENSUS_SOURCE.json",record)
created=terminal=False;before=None;exit_code=3
try:
    r.git(C,"worktree","add","--detach",str(FROZEN),HEAD);created=True
    before=r.ident(FROZEN)
    require(before["head"]==HEAD and before["detached"] and not before["status_porcelain"],"Frozen source differs")
    record["before"]=before
    manifest_path=C/".cache/sync-router/manifest.json"
    configured=json.loads(manifest_path.read_text(encoding="utf-8"))
    selected={key:configured[key] for key in ("identity","test_host","test_port") if key in configured}
    require(isinstance(selected.get("identity"),str) and bool(selected["identity"]),"Existing canonical identity reference absent")
    transport=FROZEN/".cache/sync-router/manifest.json"
    transport.parent.mkdir(parents=True,exist_ok=True)
    with transport.open("x",encoding="utf-8") as stream: json.dump(selected,stream,sort_keys=True)
    record["transport_metadata"]={"source":str(manifest_path),"copied_fields":list(selected),"identity_reference":selected["identity"],"private_key_material_copied":False,"canonical_identity_fixed_test2_auth_probe":True}
    gate=load("p7_census_official_observer",FROZEN/"scripts/linux_gate.py")
    observation(gate,"before")
    record["status"]="READ_ONLY_CENSUS_RUNNING";r.write_json(AREA/"CENSUS_SOURCE.json",record)
    receipt_code,run=r.run_receipted(FROZEN,LABEL,["router-cli-incident-retire","--phase","census","--evidence",str(EVIDENCE)],diagnostic=True,expected=before)
    record.update(receipt_return=receipt_code,child_exit=run["exit"],receipt=str(C/".cache/integration/receipts"/(LABEL+".json")),receipt_state=run["state"],identity=run["identity"])
    require(run["state"]=="TERMINAL" and run["exit"]==0 and run["identity"]=="PROVEN_CLEAN_AND_UNCHANGED","Metadata child/source/terminal unproven; preserve")
    require(receipt_code in (0,3) and run["result_lines"]==[],"Unexpected metadata receipt result")
    report=json.loads((EVIDENCE/"census-report.json").read_text())
    raw=(EVIDENCE/"census.json").read_bytes();body=json.loads(raw)
    require(report["verdict"]=="CENSUS_RECORDED" and report["source_head"]==HEAD and report["program_sha256"]=="5053bb040b0557e1dd5036fa86471a6a1b1f3ef6938c069f9a3be2fb1164150d" and report["census_sha256"]==hashlib.sha256(raw).hexdigest(),"Original census report binding")
    require(body["source_head"]==HEAD and body["program_sha256"]==report["program_sha256"] and body["target"]=="test2" and body["dev"]==27 and body["ino"]==36966953,"Census source/birth/target differs")
    lines=[line.removeprefix("CLI-INCIDENT-CENSUS ") for line in (EVIDENCE/"census.log").read_text(encoding="utf-8").splitlines() if line.startswith("CLI-INCIDENT-CENSUS ")]
    require(len(lines)==1 and lines[0].encode("ascii")==raw,"Actual native census marker differs")
    terminal=True;record.update(status="CENSUS_RECORDED_PENDING_ROOT_INSPECTION_AND_ACK",census_sha256=hashlib.sha256(raw).hexdigest(),census_report=report,old_namespace_released=False,metadata_receipt_interpretation="Original return3 has no pytest GREEN marker; original record.childexit0/terminal/source and actual closed census report prove only this metadata read, never test acceptance")
    observation(gate,"after")
    exit_code=0
except BaseException as error:
    record.update(status="PRESERVED_UNCERTAINTY",error=type(error).__name__+": "+str(error));(AREA/"census-error.txt").write_text(traceback.format_exc(),encoding="utf-8")
if created:
    try:
        record["after"]=r.ident(FROZEN)
        record["identity"]="PROVEN_CLEAN_AND_UNCHANGED" if r.unchanged(before,record["after"]) and not record["after"]["status_porcelain"] else "IDENTITY_UNPROVEN"
    except BaseException as error: record["source_after_error"]=str(error)
r.write_json(AREA/"CENSUS_SOURCE.json",record)
try:
    archive,digest=q.archive_logs(AREA,FROZEN,LABEL);record.update(archive=str(archive),archive_sha256=digest)
    if terminal and record.get("identity")=="PROVEN_CLEAN_AND_UNCHANGED":
        q.cleanup(FROZEN,PARENT,SOURCE,before);record["worktree_removed"]=True
except BaseException as error: record.update(archive_or_cleanup_error=str(error));exit_code=3
record["exit"]=exit_code;r.write_json(AREA/"CENSUS_RESULT.json",record)
print(json.dumps(record,indent=2),flush=True)
raise SystemExit(exit_code)
