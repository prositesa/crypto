"""Offline constant-only successor. No helper import, router access, receipt minting."""
from __future__ import annotations
import ast,difflib,hashlib,json,subprocess
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO")
HR=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1"
def io(p):
 assert p.is_absolute() and p.is_relative_to(R/".cache") and ".." not in p.parts
 value="\\\\?\\"+str(p)
 assert value.startswith("\\\\?\\C:\\Users\\NSDAA\\CRYPTO\\.cache\\")
 return Path(value)
H=io(HR); T=H/"transport-plan-v1"; N=H/"resolver-only-v1/native-transport-v2"
OLD_HEAD="4e84e1947d9e6424f7ff23cc60557fcaa73c85c5"
HEAD="63c83d8093e5c7b4d6914536bac470983491bd91"
TREE="35b00045c8449ac82bd2764d64e3dc4c44654fce"
OLD_TASK="anyio-416-4e84e1947-20261112"
TASK="anyio-416-63c83d809-20261112"
OLD_REL=(HR/"transport-plan-v1").relative_to(R).as_posix()
REL=(HR/"resolver-only-v1/native-transport-v2").relative_to(R).as_posix()
SHA=lambda b:hashlib.sha256(b).hexdigest()
def save(p,b):
 p.parent.mkdir(parents=True,exist_ok=True)
 assert not p.exists(),str(p)
 p.write_bytes(b)
def metadata_git(args):
 return subprocess.run(["git",*args],cwd=R,capture_output=True,check=True).stdout
assert metadata_git(["rev-parse",HEAD+"^{tree}"]).decode().strip()==TREE
freeze=(H/"resolver-only-v1/FROZEN_SOURCE.json").read_bytes()
assert SHA(freeze)=="8855ec34df745334842842dcbda0ca59acbed12b5cc1b0b0aff1b3677965d7b0"
frozen=json.loads(freeze)
assert frozen["head"]==HEAD and frozen["tree"]==TREE
join=(H/"snapshot-integration-v1/ROOT_RESOLVER_DEPLOYER_INPUT_JOIN.json").read_bytes()
assert SHA(join)=="45dca0b2da5338f05d9b63cd210ba3c3495923f948c3b17694522a4709b2f2f1"
old_freeze=(T/"eof-repair-v1/FROZEN_EOF_REPAIR.json").read_bytes()
assert SHA(old_freeze)=="456da7d244e0db9d9b9b3af64ffd7c2f839cdca5bce3a3e6914612d55088c484"
# Exact source-only claim was already committed on main by Root.
claim=metadata_git(["show","6a491058388c79f631411491249f35f566d233a5:docs/HANDOFF.md"])
assert b"CLAIM anyio_maintenance prepares an OFFLINE" in claim
pins={
 "native_maintenance_DRAFT.py":(T/"native_maintenance_DRAFT.py","a01260210598e8ce64eb4c1ef8c3596c4d8421c45577ba8e5c4b5ad1c17942f0"),
 "transport_host_DRAFT.py":(T/"transport_host_DRAFT.py","7b1fa42f60e2174eceec367f8d2c9ecef09d0ed96f62727dec08a41ac467293d"),
 "after_file_DRAFT.py":(T/"after_file_DRAFT.py","c0296491578e23f9b2c669998d01d801b027c426de36cf0ed25b7fceba7772b1"),
 "local_asset_check_DRAFT.py":(T/"local_asset_check_DRAFT.py","b54d714001d7023dd3bc4be5db581ed1c4d5508c440abf11f81c37be7fd1fbb2"),
 "check_anyio_transport_preparation.py":(R/"_wf/codex-01a187fc/check_anyio_transport_preparation.py","bd6be1cf4f35991547992ced8f6a9ccdbc34fb63418df7d2df4c504439d3424b"),
}
changes={
 "native_maintenance_DRAFT.py": [(OLD_HEAD,HEAD,1),(OLD_TASK,TASK,1)],
 "after_file_DRAFT.py":[(OLD_HEAD,HEAD,1),(OLD_TASK,TASK,1)],
 "transport_host_DRAFT.py":[(OLD_HEAD,HEAD,1),(OLD_TASK,TASK,1),(OLD_REL,REL,1)],
 "local_asset_check_DRAFT.py":[(OLD_REL,REL,1)],
 "check_anyio_transport_preparation.py":[(OLD_REL,REL,1)],
}
rows={}
for name,(path,pin) in pins.items():
 original=path.read_bytes();assert SHA(original)==pin
 text=original.decode("utf-8")
 for old,new,count in changes[name]:
  assert text.count(old)==count,(name,old,text.count(old),count)
  text=text.replace(old,new)
 current=text.encode("utf-8")
 inverse=text
 for old,new,count in reversed(changes[name]):
  assert inverse.count(new)==count
  inverse=inverse.replace(new,old)
 assert inverse.encode("utf-8")==original
 tree=ast.parse(current);compile(tree,name,"exec",dont_inherit=True)
 # No original function or class body changed; only named module constants.
 defs=lambda t:[ast.dump(v,include_attributes=False) for v in t.body if isinstance(v,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
 assert defs(ast.parse(original))==defs(tree)
 save(N/name,current)
 diff="".join(difflib.unified_diff(original.decode("utf-8").splitlines(keepends=True),text.splitlines(keepends=True),fromfile="historical/"+name,tofile="successor/"+name))
 save(N/(name+".diff"),diff.encode("utf-8"))
 rows[name]={"original_sha256":pin,"successor_sha256":SHA(current),"bytes":len(current),"literal_replacements":[{"old":a,"new":b,"count":c} for a,b,c in changes[name]],"whole_byte_inverse_exact":True,"all_original_function_class_ast_exact":True}
# Ten genuine source assets; no protected path is constructed or read.
assets={}
for logical,pin in frozen["ten_original_R3_native_inputs"].items():
 assert logical in {"scripts/lock.py","pyproject.toml","requirements.lock","requirements-dev.lock","deps/locks/core.lock","deps/locks/dash.lock","deps/locks/shim.lock","deps/locks/harness.lock","deps/locks/ctl.lock","deps/locks/lab.lock"}
 raw=metadata_git(["show",HEAD+":"+logical])
 prior=(T/"inputs"/logical).read_bytes()
 assert raw==prior and SHA(raw)==pin["sha256"] and len(raw)==pin["bytes"]
 save(N/"inputs"/logical,raw);assets[logical]=pin
source={"format":"anyio.native-transport-successor-source.v2","status":"OFFLINE_SUCCESSOR_NOT_RUNNABLE_NOT_QUALIFIED","claim":"6a491058388c79f631411491249f35f566d233a5","source_head":HEAD,"source_tree":TREE,"source_freeze_sha256":SHA(freeze),"historical_EOF_freeze_sha256":SHA(old_freeze),"input_join_sha256":SHA(join),"helper_files":rows,"ten_inputs":assets,"task_root":"/data/"+TASK,"selected_manifest_future_only":".cache/sync-router/"+TASK+".json","original_deployer_sha256":"c44407389db93327916a6e7ccef3b42aa13f8dbc0c624372ee80b35a05d31247","native_resolver_sha256":"816ef17c33648bc88a07bda1223a1870e405262b004850881fda7b04e62d67df","measured_inputs":"DATA_ID guard remains original expected value, not a new measurement; image/current original directory and runner lock IDs must be newly observed and joined by Root","changed_controls":"No control body changed. New HEAD/TASK/REL constants affect source envelope/ACK, finite manifest destinations, stdout source records and cache qualification path; current execution of affected local controls remains UNRUN.","preserved_guards":["Exact original deployer byte pin and mutex","Current source qualification and current helper controls receipts","Native carrier architecture/Python/glibc/UID/GID","Original data/runner lock/directory/file identities and nofollow","One-attempt ACK/current-image/source join","600s own session + bounded TERM/KILL/drain","Original child reaped/group empty/actual pipe EOF before cleanup","Unknown namespace/tmp/sidecar HOLD; no recursive delete"],"remote_operations":[],"runtime_controls_executed":[],"operational_receipts_created":[],"tracked_source_mutations":[],"root_review":"PENDING"}
save(N/"SOURCE_INVERSE.json",(json.dumps(source,indent=2,sort_keys=True)+"\n").encode("utf-8"))
print(json.dumps({"source_inverse_sha256":SHA((N/"SOURCE_INVERSE.json").read_bytes()),"helper_files":{k:v["successor_sha256"] for k,v in rows.items()},"source":HEAD,"tree":TREE,"assets":len(assets),"status":source["status"]},indent=2))
