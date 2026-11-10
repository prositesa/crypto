from __future__ import annotations
from pathlib import Path
import ast,datetime,hashlib,json,os,re,stat,subprocess,sys
sys.stdout.reconfigure(encoding="utf-8")
R=Path("C:/Users/NSDAA/CRYPTO");HEAD="3deba0214e92b2cba11dc0805018d035a3f847c5";LABEL="DIAG-PAGE-RECEIPT1-3DEBA021-ARM-A"
F=R/".claude/worktrees/run-page-receipts-3de-pg"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/cost-only-off-v1/owned-cleanup-v1/page-receipt-v1";Q=Path("\\\\?\\"+str(Q.resolve()))
NQ=Q/"native-one3de";assert not NQ.exists();NQ.mkdir()
T=R/"_wf/claude-85437152/pregate.py";TSHA="3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7"
W=R/"_wf/claude-85437152/run_with_receipt.py";WSHA="845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db"
EXCLUDED="deploy/router/bootstrap.toml";EXCLUDED_OID="007735c8c2f6a76bc7e5788597dbf8b32228b47f"
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=(Q/"FROZEN.json").read_bytes();assert sha(raw)=="9010bae96e9aae99702516a7b682216233ace646c9ba7bf37243a9d14520721b";packet=json.loads(raw);assert packet["head"]==HEAD
pg_raw=(Q/"ROOT_PAGE3DE_PG.RESULT.json").read_bytes();assert sha(pg_raw)=="29be9cbf4344a0b1c540c4a39d7de04756f7ecb1c1ed309900e1de8c8230fcf9";pg=json.loads(pg_raw);assert pg["exit"]==0 and pg["identity_clean_and_unchanged"] and pg["head"]==HEAD and pg["tool_sha256"]==TSHA
review=(Q/"UID_PAGE_SOURCE_REVIEW.json").read_bytes();assert sha(review)=="5d7c81d779b36bb5f3c2054cb693e37911cedf88c99fbff4eed616603533dd0b"
assert sha(T.read_bytes())==TSHA and sha(W.read_bytes())==WSHA
def git(*args,cwd=F):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=cwd)

def capture():
 assert git("rev-parse","HEAD").decode().strip()==HEAD and not git("branch","--show-current").strip()
 assert git("rev-parse","--show-object-format").decode().strip()=="sha1"
 assert not git("status","--porcelain")
 tree=git("rev-parse","HEAD^{tree}").decode().strip();assert tree==packet["tree"]
 entries={}
 for line in git("ls-tree","-r","-z",HEAD).split(b"\0"):
  if not line:continue
  meta,name=line.split(b"\t",1);mode,kind,oid=meta.decode("ascii").split();assert kind=="blob" and re.fullmatch(r"[0-9a-f]{40}",oid);name=name.decode("utf-8");entries[name]={"mode":mode,"git_blob":oid}
 assert entries==packet["all_tracked_git_blobs"] and len(entries)==2564
 index=git("ls-files","--stage","-z");index_entries={}
 for line in index.split(b"\0"):
  if not line:continue
  meta,name=line.split(b"\t",1);mode,oid,stage=meta.decode("ascii").split();assert stage=="0";index_entries[name.decode("utf-8")]={"mode":mode,"git_blob":oid}
 assert index_entries==entries
 rows={}
 for name,item in entries.items():
  if name==EXCLUDED:
   assert item["git_blob"]==EXCLUDED_OID
   rows[name]={**item,"physical_raw_sha256":None,"physical_raw_git_oid":None,"content_status":"UNREAD_UNQUALIFIED_EXCLUDED_NAME_ONLY"};continue
  path=F/name;info=path.lstat();assert stat.S_ISREG(info.st_mode) and not path.is_symlink(),name
  assert path.resolve().is_relative_to(F.resolve()),name
  content=path.read_bytes();oid=hashlib.sha1(b"blob "+str(len(content)).encode("ascii")+b"\0"+content).hexdigest();assert oid==item["git_blob"],name
  rows[name]={**item,"bytes":len(content),"physical_raw_sha256":sha(content),"physical_raw_git_oid":oid,"content_status":"PHYSICAL_RAW_MATCHES_STRICT_GIT_BLOB"}
 assert len(rows)==2564 and sum(x["physical_raw_sha256"] is not None for x in rows.values())==2563
 gate=F/"scripts/linux_gate.py";oldpack_path=Q.parent.parent.parent/"type-cofactor-v1/ACTUAL18_PACK_PROOF.json";oldpack=json.loads(oldpack_path.read_bytes());assert sha(gate.read_bytes())==oldpack["gate_source_sha256"]
 old_names=git("ls-tree","-r","--name-only",oldpack["head"]).decode("utf-8").splitlines();assert sorted(old_names)==sorted(entries)
 assert oldpack["refused_name_only"]=={EXCLUDED:"secret name"}
 return {"head":HEAD,"tree":tree,"detached":True,"status_porcelain":[],"git_object_format":"sha1","tracked_files":2564,"physical_included_files":2563,"index_sha256":sha(index),"all_tracked_Git_and_included_RAW_entries":rows,"physical_table_sha256":sha(json.dumps(rows,sort_keys=True,separators=(",",":")).encode("utf-8")),"protected_exclusion":{EXCLUDED:{"git_oid":EXCLUDED_OID,"content":"UNREAD_UNQUALIFIED; NOT currentphysical acceptance or oldSHA substitution"}},"expected_pack_name_policy":{"same_exact_pathset_and_gate_policy_as_actual18":True,"previous_proof_sha256":sha(oldpack_path.read_bytes()),"exact_sole_excluded_name":EXCLUDED,"included":2563,"status":"NAME_POLICY_PINNED; currentDEFAULTPG does not produce a native pack, actual future native pack must independently match"},"tool_sha256":sha(T.read_bytes())}
def write_once(name,value):
 p=NQ/name;assert not p.exists();p.write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
before=capture();write_once("BEFORE.json",before)
assert sha((Q/"ROOT_PAGE3DE_PG.BEFORE.json").read_bytes())=="315fbbe08abd027884e5291fbd6284c424c1791b70bfda205b77473bfccc6cfb"
assert before==json.loads((Q/"ROOT_PAGE3DE_PG.BEFORE.json").read_bytes())
scope=packet["selected_scope"];selectors=scope["selectors"];assert scope["actual_cases"]==1 and selectors==["tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt"]
for rel,item in scope["source_hashes_by_selected_file"].items():
 assert sha((F/rel).read_bytes())==item["sha256"]
 tree=ast.parse((F/rel).read_text(encoding="utf-8"))
 for call in ast.walk(tree):
  if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=="parametrize":
   names=call.args[0];words=names.value.split(',') if isinstance(names,ast.Constant) else [x.value for x in names.elts];assert "request" not in [x.strip() for x in words]
rel,name=selectors[0].split("::");tree=ast.parse((F/rel).read_text(encoding="utf-8"));fn=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name];assert len(fn)==1 and not fn[0].decorator_list
# Execute only the original frozen pure argv validator and its literal dependencies.
gate=ast.parse((F/"scripts/linux_gate.py").read_text(encoding="utf-8"));chosen=[]
for node in gate.body:
 if isinstance(node,ast.FunctionDef) and node.name=="validate_router_pytest_args":chosen.append(node)
 elif isinstance(node,ast.ClassDef) and node.name=="UsageError":chosen.append(node)
 elif isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id in {"ROUTER_PYTEST_FLAGS","ROUTER_PYTEST_VALUED","_NODE_PATH_RE"}:chosen.append(node)
assert len(chosen)==5;ns={"re":re};exec(compile(ast.Module(body=chosen,type_ignores=[]),"<frozen_pure_router_argv_validator>","exec"),ns)
assert ns["validate_router_pytest_args"](selectors)==tuple(selectors)
try:ns["validate_router_pytest_args"]([*selectors,"-rP"])
except ns["UsageError"]:pass
else:raise AssertionError("frozen closed validator did not refuse unsupported flag")
manifest=F/".cache/sync-router/manifest.json"
if manifest.exists():
 document=json.loads(manifest.read_text(encoding="utf-8"));assert type(document) is dict;assert document.get("test_host","root@172.31.0.3")=="root@172.31.0.3" and document.get("test_port",22)==22
poll=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(R/"_wf/codex-01a187fc/watch_inbox.py"),"--once"],cwd=R,capture_output=True)
(NQ/"INBOX_BEFORE.stdout.log").write_bytes(poll.stdout);(NQ/"INBOX_BEFORE.stderr.log").write_bytes(poll.stderr)
assert poll.returncode==1 and b"nothing new" in poll.stdout+poll.stderr,"PENDING_INBOX_OR_WATCH_FAILURE; STOP before native, no ACK"
assert not (F/".cache/linux-gate"/LABEL).exists() and not (R/".cache/integration/receipts"/(LABEL+".json")).exists()
command=["router-pytest","--leg","A","--label",LABEL,"--",*selectors];argv=[sys.executable,"-I","-B","-X","utf8",str(W),str(F),LABEL,"--diagnostic",*command]
write_once("START.json",{"head":HEAD,"tree":packet["tree"],"label":LABEL,"worktree":str(F),"command":command,"wrapper_sha256":WSHA,"tool_sha256":TSHA,"packet_sha256":sha(raw),"PG_result_sha256":sha(pg_raw),"source_review_sha256":sha(review),"pure_original_argv_validator_AST_sha256":sha(ast.dump(ast.Module(body=chosen,type_ignores=[]),include_attributes=False).encode()),"literal_AST_and_no_reserved_request":True,"source_before_sha256":sha((NQ/"BEFORE.json").read_bytes()),"target":"original root@172.31.0.3:int22","selected_cases":1,"source_coverage":"2564Git/index,2563physicalRAW,soleprotectedNAME contentUNREAD/UNQUALIFIED","status":"STARTING_ROOT_RELEASED_ONE_CHANGED_DIAGNOSTIC","time_utc":datetime.datetime.now(datetime.UTC).isoformat(),"limitations":"No actual PAGE producer/receipt/native masks/cause before run; HOST15 standalone DATA only. No extra scope or flags."})
stdout=NQ/"OUTER.stdout.log";stderr=NQ/"OUTER.stderr.log"
with stdout.open("xb") as out,stderr.open("xb") as err:
 child=subprocess.Popen(argv,cwd=R,stdout=out,stderr=err);write_once("PROCESS.json",{"workflow_pid":os.getpid(),"wrapper_pid":child.pid,"head":HEAD,"label":LABEL,"argv":argv,"status":"RUNNING"});print("PAGE_NATIVE_ACTUAL_RUNNING",child.pid,LABEL,flush=True);code=child.wait()
after=capture();write_once("AFTER.json",after);exact=before==after and sha(W.read_bytes())==WSHA
write_once("OUTER_RESULT.json",{"exit":code,"head":HEAD,"label":LABEL,"source_before_after_exact":exact,"stdout_sha256":sha(stdout.read_bytes()),"stderr_sha256":sha(stderr.read_bytes()),"before_sha256":sha((NQ/"BEFORE.json").read_bytes()),"after_sha256":sha((NQ/"AFTER.json").read_bytes()),"status":"OUTER_TERMINAL; verify receipt/files/complete/removed before parsing actual PAGE data"});print("PAGE_NATIVE_ACTUAL_TERMINAL",code,"SOURCE_EXACT",exact,flush=True);assert exact;raise SystemExit(code)
