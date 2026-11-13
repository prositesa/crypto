"""Integrate exact HTTP/device dependency; keep original finite architecture inputs."""
from pathlib import Path
import datetime,hashlib,json,re,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc";B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E=B/"portal-runtime-next-v1/dependency-190-v1";dep="ccfc4d1c0f69b0f9c703d926df3ceddc98741f6d"
assert subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=W).decode().strip()==dep
parent=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()
assert parent=="ac40a7e158fc014863f0c83f203960963abf83ed"
docs=["AGENTS.md","docs/HANDOFF.md","docs/spec/mistakes-ledger.md","docs/spec/readme-answers.md"]
assert set(subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).decode().splitlines())==set(docs)
resolution={}
pattern=r"(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)"
for name in ("AGENTS.md","docs/spec/mistakes-ledger.md","docs/spec/readme-answers.md"):
 p=W/name;old=p.read_bytes();text=old.decode("utf-8");blocks=list(re.finditer(pattern,text));assert len(blocks)==1
 a,b=blocks[0].group(1,2)
 text=re.sub(pattern,lambda m:m.group(1).rstrip()+"\n\n"+m.group(2).lstrip() if m.group(2).strip() else m.group(1),text)
 if name=="docs/spec/readme-answers.md":
  expected=(E/"stage2"/name).read_bytes();assert not b.strip() and text.encode("utf-8")==expected
  assert hashlib.sha256(expected).hexdigest()=="3a4328dfd8e6f21398abd31b7feab3b4fcef4f33a93082c020573ee95d899b7a"
 assert not re.search(r"(?m)^(<<<<<<< |=======|>>>>>>> )",text)
 assert not a.strip() or a.strip() in text
 assert not b.strip() or b.strip() in text
 assert p.read_bytes()==old;p.write_text(text,encoding="utf-8",newline="\n")
 resolution[name]={"both_unique_instruction_blocks_retained":True,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
canonical=(R/"docs/HANDOFF.md").read_bytes();text=canonical.decode("utf-8").replace("\r\n","\n")
parts=text.split("\n\n");idx=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "PORTALCOREIPC " in x];assert len(idx)==1
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[idx[0]]=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC DEPENDENCIES186+190 ordinaryintegrated oncodex/p6-portal-core-ipc, exact186e51c and190ccfc/base193681/claim9055. "
 "Dependency projection4/deviceHTTPsource+tests retainexactoriginalblobs; existingHTTP7 architecture inputs preserved, not newclientgrants. "
 "SharedAGENTS/ledger uniqueappenditionsretainedboth; readmeanswers exactcanonical3a unchanged; HF freshcanonicalcurrentboard plusthis ownresult, no mainmerge or runtimecredit. "
 "RootCodex01a1d35d-6f16 exact8 stillUNIMPLEMENTED/authornotreleased. NEXT ordinary187fd3 and finitePair4+HTTP7 registry/testunion, then newsource8. "
 "Current19333 actualHEALTHY6 5PASS1FAIL/CLEAN pre-subject Corefixturebasename; actualsameowner correction9afe+static1 underGateowner, no passed5replay; upstreamfixture-onlydependencyjoin beforeportalqualification. "
 "No P5app/server/IMAGE/.3ownership overlap, no native/default/release/full6acceptance; latest99892LOCK_HELD/cachememorymirrorUNCONFIRMED.")
text="\n\n".join(parts);lines=text.splitlines()
row="| P6 private portal Core IPC consumer |";idx=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(idx)==1
lines[idx[0]]=row+" RootCodex01a1d35d-6f16 / author5 +Rootfactory/architecture3 / win-naji; codex/p6-portal-core-ipc | DEP186+190 ordinaryintegrated/sourceleavesexact, HTTP7held; claim9055/exact8 stillUNIMPLEMENTED. NEXT187fd3/finitePair4+HTTP7 union/freeze thenauthorrelease. Upstream193fixturefixjoin beforequalification; no newruntime/native/full6credit. |"
si=[i for i,x in enumerate(lines) if x.startswith("- سُجل ربط قراءة الحسابات")];assert len(si)==1
lines[si[0]]="- جُمعت قراءة الحسابات وحماية الطلبات وحفظ الأجهزة في فرع ربط البوابة مع ثبات ملفاتها الأصلية. التالي جمع قناة الاقتران وتوحيد ضوابط المعمارية المحددة قبل تنفيذ الربط؛ القبول الكامل باقٍ."
p=W/"docs/HANDOFF.md";old=p.read_bytes();assert (R/"docs/HANDOFF.md").read_bytes()==canonical
p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
staged=subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines()
products=[n for n in staged if n not in docs]
assert len(products)==18
architecture={"tests/architecture/rules/scope_portal.py","tests/architecture/test_tripwires.py"}
exact={}
for name in products:
 actual=(W/name).read_bytes();theirs=subprocess.check_output(["git","show",dep+":"+name],cwd=W)
 if name not in architecture:assert actual==theirs,name
 exact[name]={"sha256":hashlib.sha256(actual).hexdigest(),"exact_dependency":actual==theirs,"architecture_input":name in architecture}
subprocess.run(["git","add","--",*docs],cwd=W,check=True)
assert not subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).strip()
assert set(subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines())==set(docs+products)
subprocess.run(["git","commit","-m","merge(p6): retain HTTP admission and device custody dependencies"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip();parents=subprocess.check_output(["git","show","-s","--format=%P",head],cwd=W).decode().split();assert parents==[parent,dep]
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True)
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head
assert not subprocess.check_output(["git","status","--porcelain"],cwd=W).strip()
(E/"RESULT.json").write_text(json.dumps({"head":head,"parents":parents,"source_inputs":exact,"resolution":resolution,"readme_answers_unchanged_3a":True,"runtime_acceptance":False,"next":"ordinaryPair187 finiteunion before clientauthorrelease"},indent=2)+"\n",encoding="utf-8",newline="\n")
print("DEP190_MERGED_PUSHED",head)
