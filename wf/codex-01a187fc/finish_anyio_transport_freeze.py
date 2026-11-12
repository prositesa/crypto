"""Resume only failed source identity proof; reuse passed static and local-control results."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p5-http-cleanup-676"
REL=".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/transport-plan-v1"
B=Path("\\\\?\\"+str(R/REL));sha=lambda raw:hashlib.sha256(raw).hexdigest()
prior=(R/"_wf/codex-01a187fc/freeze_anyio_transport_preparation.py").read_bytes()
with (B/"HISTORICAL_FAILED_FREEZE.py").open("xb") as stream:stream.write(prior)
failure={"format":"anyio.preparation-freeze-failure.v1","status":"PRESERVED_FAILED_PROOF_NO_SOURCE_DRIFT",
         "script_sha256":sha(prior),"error":"AssertionError: AGENTS.md raw Git blob comparison",
         "actual":{"physical_bytes":182467,"git_bytes":180960,"physical_crlf":1507,"git_crlf":0,"normalized_equal":True},
         "rule":"When comparing a Windows checkout to Git, distinguish exact physical source bytes from the repository's existing checkout newline conversion. Prove and report each honestly; do not mistake CRLF conversion for a source change or silently call normalized bytes physical-byte-exact."}
with (B/"FREEZE_FAILURE.json").open("x",encoding="utf-8") as stream:json.dump(failure,stream,indent=2)
local_raw=(B/"LOCAL_CONTROLS.json").read_bytes();local=json.loads(local_raw)
assert local["status"]=="PASS_PREPARATION_ONLY" and local["tests_run"]==19
names=["native_maintenance_DRAFT.py","after_file_DRAFT.py","transport_host_DRAFT.py","local_asset_check_DRAFT.py"]
assets={n:{"bytes":len((B/n).read_bytes()),"sha256":sha((B/n).read_bytes())} for n in names}
for key,n in [("native_sha256",names[0]),("after_sha256",names[1]),("host_sha256",names[2])]:assert local[key]==assets[n]["sha256"]
static=(B/"STATIC_RUFF.log").read_bytes();assert static.strip()==b"All checks passed!"
env=dict(os.environ,GIT_OPTIONAL_LOCKS="0")
def git(*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=W,env=env)
head=git("rev-parse","HEAD").decode().strip();assert head=="4e84e1947d9e6424f7ff23cc60557fcaa73c85c5"
protected="deploy/router/bootstrap.toml";public=0;protected_rows=[];newline_conversions=[];physical={}
for row in git("ls-tree","-r","-z",head).split(b"\x00"):
    if not row:continue
    fields,name=row.split(b"\t",1);mode,kind,oid=fields.split();name=name.decode("utf-8")
    assert kind==b"blob"
    if name==protected:protected_rows.append({"name":name,"oid":oid.decode()});continue
    value=(W/name).read_bytes();physical[name]=sha(value)
    def blob_id(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    if blob_id(value)!=oid.decode():
        value.decode("utf-8")
        assert b"\r\n" in value and blob_id(value.replace(b"\r\n",b"\n"))==oid.decode(),name
        newline_conversions.append(name)
    public+=1
assert public==2563 and len(protected_rows)==1
plan_raw=(B/"TRANSPORT_PLAN_DRAFT.json").read_bytes();plan=json.loads(plan_raw)
for row in plan["minimum_original_resolver_assets"]:
    assert sha((W/row["relative"]).read_bytes())==row["sha256"]==sha((B/"inputs"/row["relative"]).read_bytes())
assert git("rev-parse","HEAD").decode().strip()==head
with (B/"SOURCE_PUBLIC_PHYSICAL_SHA256.json").open("x",encoding="utf-8") as stream:json.dump(physical,stream,sort_keys=True)
proof={"format":"anyio.finite-transport-preparation-freeze.v1","status":"PREPARATION_REVIEW_READY_NO_REMOTE_EFFECTS",
       "source_head":head,"source_tree":git("rev-parse","HEAD^{tree}").decode().strip(),
       "tracked_public_git_normalized_exact":public,"existing_crlf_checkout_paths":newline_conversions,
       "public_physical_snapshot_sha256":sha((B/"SOURCE_PUBLIC_PHYSICAL_SHA256.json").read_bytes()),
       "ten_transferred_inputs_original_physical_byte_exact":True,"protected_name_metadata_only":protected_rows,
       "remote_operations":[],"source_or_lock_mutations":[],"helper_assets":assets,
       "local_control_receipt_sha256":sha(local_raw),"local_method_scopes":19,
       "static":{"compile":4,"ruff_rules":"E9,F63,F7,F82 (limited correctness checks, not repository full gate)","exit":0,"log_sha256":sha(static),"reused_after_identity_only_repair":True},
       "review_templates_sha256":sha((B/"REVIEW_TEMPLATES.json").read_bytes()),
       "notes":["First Windows model errors and exact prior sources retained; only failed/new scope rerun.","All eighteen original control method ASTs held. Native helper only new O_NONBLOCK flag since first local run; remaining helper ASTs and host/after bytes exact.","Raw-vs-Git CRLF proof failure retained; correction does not change any source bytes.","No deployment, directory creation, resolution, dependency install or native test.","Root actual source qualification, current measured identity/image and exclusive native window/release remain required."]}
with (B/"FROZEN_TRANSPORT.json").open("x",encoding="utf-8") as stream:json.dump(proof,stream,indent=2)
print(json.dumps({"proof_sha256":sha((B/"FROZEN_TRANSPORT.json").read_bytes()),"helpers":assets,"local_control_sha256":sha(local_raw),"source_head":head,"git_normalized_public":public,"crlf_paths":newline_conversions},indent=2))
