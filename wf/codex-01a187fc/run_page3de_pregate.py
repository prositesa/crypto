from pathlib import Path
import ast,datetime,hashlib,json,re,stat,subprocess,sys
sys.stdout.reconfigure(encoding="utf-8")
R=Path("C:/Users/NSDAA/CRYPTO");HEAD="3deba0214e92b2cba11dc0805018d035a3f847c5"
F=R/".claude/worktrees/run-page-receipts-3de-pg"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/cost-only-off-v1/owned-cleanup-v1/page-receipt-v1";Q=Path("\\\\?\\"+str(Q.resolve()))
T=R/"_wf/claude-85437152/pregate.py";TSHA="3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7"
EXCLUDED="deploy/router/bootstrap.toml";EXCLUDED_OID="007735c8c2f6a76bc7e5788597dbf8b32228b47f"
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args,cwd=F):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=cwd)
def once(name,value):
 p=Q/name;assert not p.exists(),name;p.write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
raw=(Q/"FROZEN.json").read_bytes();assert sha(raw)=="9010bae96e9aae99702516a7b682216233ace646c9ba7bf37243a9d14520721b";packet=json.loads(raw);assert packet["head"]==HEAD
assert sha(T.read_bytes())==TSHA
assert not F.exists();subprocess.run(["git","-c","core.fsmonitor=false","worktree","add","--detach",str(F),HEAD],cwd=R,check=True,stdout=subprocess.DEVNULL)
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
before=capture();once("ROOT_PAGE3DE_PG.BEFORE.json",before)
for rel,item in packet["selected_scope"]["source_hashes_by_selected_file"].items():assert sha((F/rel).read_bytes())==item["sha256"]
selector=packet["selected_scope"]["selectors"];assert len(selector)==1;rel,name=selector[0].split("::");tree=ast.parse((F/rel).read_text(encoding="utf-8"));assert sum(isinstance(n,ast.FunctionDef) and n.name==name for n in tree.body)==1
once("ROOT_PAGE3DE_PG.START.json",{"head":HEAD,"tree":packet["tree"],"worktree":str(F),"tool_sha256":TSHA,"packet_sha256":sha(raw),"mode":"CANONICAL_DEFAULT_FULL_AFFECTED_NO_OVERRIDES","status":"RUNNING","native_pytest":False,"time_utc":datetime.datetime.now(datetime.UTC).isoformat()})
print("ROOT_PAGE3DE_DEFAULT_PG_RUNNING",HEAD,F,flush=True)
p=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(T),str(F)],cwd=R,capture_output=True)
(Q/"ROOT_PAGE3DE_PG.stdout.log").write_bytes(p.stdout);(Q/"ROOT_PAGE3DE_PG.stderr.log").write_bytes(p.stderr)
after=capture();once("ROOT_PAGE3DE_PG.AFTER.json",after);exact=before==after and after["tool_sha256"]==TSHA
text=p.stdout.decode("utf-8");affected=[]
for line in text.splitlines():
 if line.startswith("PREGATE-AFFECTED "):affected=json.loads(line[len("PREGATE-AFFECTED "):])
proof={"head":HEAD,"tree":packet["tree"],"strict_Git_object_format":"sha1","before_sha256":sha((Q/"ROOT_PAGE3DE_PG.BEFORE.json").read_bytes()),"after_sha256":sha((Q/"ROOT_PAGE3DE_PG.AFTER.json").read_bytes()),"before_after_all_metadata_and_2563_RAW_entries_exact":exact,"Git_index_entries":2564,"physical_RAW_included":2563,"protected_name":"deploy/router/bootstrap.toml","protected_content":"UNREAD_UNQUALIFIED; no currentphysical or historicalSHA acceptance","method":"One batched Git tree/index inventory per boundary; each included physical blob header SHA1 equals pinned GitOID and independent rawSHA256. No per-file GitCLI, no source/filter/base/tool override. Unchanged original name-policy/fullname set proves exact sole expected pack exclusion; nativepack not created by PG.","actual_affected_paths":affected,"default_tool_stdout_preserved":True,"no_pytest_native":True}
once("ROOT_PAGE3DE_PG.PROOF.json",proof)
result={"head":HEAD,"tree":packet["tree"],"worktree":str(F),"exit":p.returncode,"identity_clean_and_unchanged":exact,"tool_sha256":TSHA,"stdout_sha256":sha(p.stdout),"stderr_sha256":sha(p.stderr),"proof_sha256":sha((Q/"ROOT_PAGE3DE_PG.PROOF.json").read_bytes()),"actual_affected_paths":affected,"actual_affected_count":len(affected),"source_coverage":"2564Git/index,2563physicalRAW; soleprotectedNAME contentUNREAD/UNQUALIFIED","no_scope_base_override":True,"native_pytest":False}
once("ROOT_PAGE3DE_PG.RESULT.json",result);print("ROOT_PAGE3DE_PG_TERMINAL",json.dumps({k:result[k] for k in ["head","exit","identity_clean_and_unchanged","actual_affected_count","stdout_sha256","proof_sha256"]}),flush=True);print(text[-800:]);print(p.stderr.decode("utf-8")[-800:]);assert exact;raise SystemExit(p.returncode)
