"""Resolve only the measured Pair4/HTTP7 dependency union, retaining both old controls."""
from pathlib import Path
import ast,datetime,hashlib,json,re,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc";B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E=B/"portal-runtime-next-v1/dependency-187-v1";dep="fd3a0f42b8301116aa3cd061e0565c9c2ec9c116";parent="fc41699aae28051e92e01910408904f372c49814"
assert subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=W).decode().strip()==dep
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()==parent
docs=["AGENTS.md","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"]
arch=["tests/architecture/rules/scope_portal.py","tests/architecture/test_tripwires.py"]
assert set(subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).decode().splitlines())==set(docs+arch)
pattern=r"(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)"
resolutions={}
for name in [docs[0],docs[2],*arch]:
 p=W/name;old=p.read_bytes();text=old.decode("utf-8");blocks=list(re.finditer(pattern,text));assert len(blocks)==(2 if name.endswith("test_tripwires.py") else 1)
 def union(m):
  a,b=m.group(1,2)
  sep="\n" if a.strip().startswith("ALL_GRANTS +=") and b.strip().startswith("ALL_GRANTS +=") else "\n\n\n" if name.startswith("tests/") else "\n\n"
  return a.rstrip()+sep+b.lstrip()
 text=re.sub(pattern,union,text)
 if name.endswith("scope_portal.py"):
  tree=ast.parse(text);doc=tree.body[0];assert isinstance(doc,ast.Expr) and isinstance(doc.value,ast.Constant)
  replacement='"""The early portal package owned by Linux L12 and brain B11, Phase 6.\n\nThe finite tables retain seven browser-method DATA rows and four local pairing\nnetwork findings. The pairing listener authenticates actual kernel UID1003 before\nrequest consumption. Every other restricted grant and the scope scanner remain\nunchanged; no general network, credential, process or trading capability is added.\n"""'
  source_lines=text.splitlines(keepends=True);text=replacement+"\n"+"".join(source_lines[doc.end_lineno:])
 assert not re.search(r"(?m)^(<<<<<<< |=======|>>>>>>> )",text)
 assert p.read_bytes()==old;p.write_text(text,encoding="utf-8",newline="\n")
 resolutions[name]={"merged_conflict_blocks":len(blocks),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
def funcs(raw):
 t=ast.parse(raw.decode("utf-8"));return {n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
old_function_changes={}
for name in arch:
 final=funcs((W/name).read_bytes())
 for side in (2,3):
  old=funcs((E/f"stage{side}"/name).read_bytes())
  changes=[n for n,v in old.items() if final.get(n)!=v]
  old_function_changes[f"{name}:stage{side}"]=changes
assert all(not v for v in old_function_changes.values()),old_function_changes
canonical=(R/"docs/HANDOFF.md").read_bytes();text=canonical.decode("utf-8").replace("\r\n","\n");parts=text.split("\n\n");idx=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "PORTALCOREIPC " in x];assert len(idx)==1
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[idx[0]]=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC DEPENDENCIES186+190+187 ordinaryintegrated oncodex/p6-portal-core-ipc/base193681/claim9055; exact186e51c/190ccfc/187fd3. "
 "Projection/deviceHTTP/Pair source leaves exact; Root finite architecture2 union retainsoriginalHTTP7+Pair4 rows/imports/once-onlytablewiring and alloriginal function/control AST frombothparents, scannerunchanged/no newclientgrant yet. "
 "SharedAGENTS/ledger appenditions retainedboth; answers3a fixed; original source/failure evidence preserved. "
 "RootCodex01a1d35d-6f16/win-naji exact8 sourcegoal stillUNIMPLEMENTED. NEXT boundedstatic2/proof and actual architecture qualification beforeexpensivegate, then author5release/Rootfactory3serialized. "
 "Upstream193 actual5PASS1FAILpre-subject fixtureonly9afe correction now6022/Tb209/static1/sourceC0; originalPG/failed1qualificationunderGateowner, joinexactrepairbeforeportalqualification. "
 "No P5app/server/IMAGE/.3ownership overlap/native/default/release/full6acceptance; latest99892LOCK_HELD/mirrorUNCONFIRMED/no break.")
text="\n\n".join(parts);lines=text.splitlines();row="| P6 private portal Core IPC consumer |";idx=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(idx)==1
lines[idx[0]]=row+" RootCodex01a1d35d-6f16 / author5 +Rootfactory/architecture3 / win-naji; codex/p6-portal-core-ipc | DEP186+190+187 ordinaryintegrated, originalleavesexact; finiteHTTP7+Pair4 architectureunion/alloldfunctionASTheld. NEXT static2/proof+author5release, upstream193fixturefixjoinbeforequalification. Source8UNIMPLEMENTED/no newclientgrants/runtime/native/phasecredit. |"
si=[i for i,x in enumerate(lines) if x.startswith("- سُجل ربط قراءة الحسابات")];assert len(si)==1
lines[si[0]]="- جُمعت اعتمادات قراءة الحسابات وحماية الطلبات والأجهزة والاقتران في فرع ربط البوابة. حُفظت صلاحياتHTTP السبع والاقتران الأربع واختباراتهما الأصلية؛ فحص تجميع المعمارية وكتابة الربط الفعلي هما التاليان."
p=W/"docs/HANDOFF.md";old=p.read_bytes();assert (R/"docs/HANDOFF.md").read_bytes()==canonical;p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
products=["src/trader_dash/pairing.py","src/trader_domain/portal_pairing_wire.py","tests/unit/dash/test_pairing.py","tests/unit/domain/test_portal_pairing_wire.py"]
for name in products:assert (W/name).read_bytes()==subprocess.check_output(["git","show",dep+":"+name],cwd=W),name
assert hashlib.sha256((W/"docs/spec/readme-answers.md").read_bytes()).hexdigest()=="3a4328dfd8e6f21398abd31b7feab3b4fcef4f33a93082c020573ee95d899b7a"
subprocess.run(["git","add","--",*docs,*arch],cwd=W,check=True)
assert not subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).strip()
staged=subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines();assert set(staged)==set(docs+arch+products)
subprocess.run(["git","commit","-m","merge(p6): combine pairing and HTTP architecture dependencies"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip();parents=subprocess.check_output(["git","show","-s","--format=%P",head],cwd=W).decode().split();assert parents==[parent,dep]
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True)
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head
assert not subprocess.check_output(["git","status","--porcelain"],cwd=W).strip()
(E/"RESULT.json").write_text(json.dumps({"head":head,"parents":parents,"resolution":resolutions,"all_original_architecture_functions_AST_exact":old_function_changes,"original_pair4_source_exact":products,"answers3a_held":True,"new_client_grants":False,"runtime_acceptance":False,"next":"static2/unionproof thenauthor5; currentarchitecture actualLinux beforeexpensivegate"},indent=2)+"\n",encoding="utf-8",newline="\n")
print("DEP187_FINITE_UNION_PUSHED",head)
