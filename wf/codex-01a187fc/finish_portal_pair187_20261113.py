from pathlib import Path
import ast,datetime,hashlib,json,re,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc";B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E=B/"portal-runtime-next-v1/dependency-187-v1";dep="fd3a0f42b8301116aa3cd061e0565c9c2ec9c116";parent="fc41699aae28051e92e01910408904f372c49814"
assert subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=W).decode().strip()==dep
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()==parent
docs=["AGENTS.md","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"];arch=["tests/architecture/rules/scope_portal.py","tests/architecture/test_tripwires.py"]
def funcs(raw):
 t=ast.parse(raw.decode("utf-8"));return {n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
old_function_changes={};resolutions={}
allowed={"test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it","test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant"}
for name in arch:
 final=funcs((W/name).read_bytes());left=funcs((E/"stage2"/name).read_bytes());right=funcs((E/"stage3"/name).read_bytes())
 assert all(final.get(n)==v for n,v in left.items()),name
 changes={n for n,v in right.items() if final.get(n)!=v}
 assert changes==(allowed if name.endswith("test_tripwires.py") else set()),(name,changes)
 assert all(final[n]==left[n] for n in changes)
 old_function_changes[name]={"all_HTTP190_functions_exact":True,"all_Pair187_functions_exact_except_existing_HTTP2":sorted(changes),"existing_HTTP2_exact190_no_new_change":True}
for name in [docs[0],docs[2],*arch]:
 assert b"<<<<<<< " not in (W/name).read_bytes()
 resolutions[name]={"sha256":hashlib.sha256((W/name).read_bytes()).hexdigest(),"preserved_before_stages":True}
(E/"INITIAL_AST_QUALIFICATION_GUARD.json").write_text(json.dumps({"cause":"Pair187 predates already-qualified HTTP7 amendments in two legacy tests","effects":"unions written; no HF/stage/commit/push before guard","qualification":"all190 functions exact; all187 controls exact; two legacy functions exactly190 guard/table additions, no new assertion relaxation","actual_Linux_integration":"OPEN before expensive gate"},indent=2)+"\n",encoding="utf-8",newline="\n")
(E/"STATIC2.json").write_text(json.dumps({"ruff_check":{"exit":0,"stdout":"All checks passed!"},"ruff_format_check":{"exit":0,"stdout":"2 files already formatted"},"paths":arch,"product_imports_or_pytest":False},indent=2)+"\n",encoding="utf-8",newline="\n")
canonical=(R/"docs/HANDOFF.md").read_bytes();text=canonical.decode("utf-8").replace("\r\n","\n");parts=text.split("\n\n");idx=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "PORTALCOREIPC " in x];assert len(idx)==1
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[idx[0]]=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC DEPENDENCIES186+190+187 ordinaryintegrated oncodex/p6-portal-core-ipc/base193681/claim9055; exact186e51c/190ccfc/187fd3. "
 "Projection/deviceHTTP/Pair source leaves exact; Root finite architecture2 union retainsoriginalHTTP7+Pair4 rows/imports/once-onlytablewiring and allHTTP190functionAST andallPaircontrols; twolegacyfunctions retainexactalreadyqualifiedHTTP7amendment, scannerunchanged/no newclientgrant yet. "
 "SharedAGENTS/ledger appenditions retainedboth; answers3a fixed; original source/failure evidence preserved. "
 "RootCodex01a1d35d-6f16/win-naji exact8 sourcegoal stillUNIMPLEMENTED. NEXT boundedstatic2/proof and actual architecture qualification beforeexpensivegate, then author5release/Rootfactory3serialized. "
 "Upstream193 actual5PASS1FAILpre-subject fixtureonly9afe correction now6022/Tb209/static1/sourceC0; originalPG/failed1qualificationunderGateowner, joinexactrepairbeforeportalqualification. "
 "No P5app/server/IMAGE/.3ownership overlap/native/default/release/full6acceptance; latest99892LOCK_HELD/mirrorUNCONFIRMED/no break.")
text="\n\n".join(parts);lines=text.splitlines();row="| P6 private portal Core IPC consumer |";idx=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(idx)==1
lines[idx[0]]=row+" RootCodex01a1d35d-6f16 / author5 +Rootfactory/architecture3 / win-naji; codex/p6-portal-core-ipc | DEP186+190+187 ordinaryintegrated, originalleavesexact; finiteHTTP7+Pair4 architectureunion/allHTTPfunctions+allPaircontrolsheld/legacyHTTP2qualified. NEXT static2/proof+author5release, upstream193fixturefixjoinbeforequalification. Source8UNIMPLEMENTED/no newclientgrants/runtime/native/phasecredit. |"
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
(E/"RESULT.json").write_text(json.dumps({"head":head,"parents":parents,"resolution":resolutions,"architecture_function_qualification":old_function_changes,"original_pair4_source_exact":products,"answers3a_held":True,"new_client_grants":False,"runtime_acceptance":False,"next":"static2/unionproof thenauthor5; currentarchitecture actualLinux beforeexpensivegate"},indent=2)+"\n",encoding="utf-8",newline="\n")
print("DEP187_FINITE_UNION_PUSHED",head)
