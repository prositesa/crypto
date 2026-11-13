"""Resolve source-disjoint PR186 dependency while retaining both documentation additions."""
from pathlib import Path
import datetime,hashlib,json,os,re,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc"
E=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/dependency-186-v1"
assert subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=W).decode().strip()=="e51c0f24a32301f6e49b11fa63f552d1fe820322"
names=subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).decode().splitlines()
assert set(names)=={"AGENTS.md","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"}
resolution={}
for name in ("AGENTS.md","docs/spec/mistakes-ledger.md"):
 p=W/name;old=p.read_bytes();text=old.decode("utf-8")
 pattern=r"(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)"
 blocks=list(re.finditer(pattern,text));assert len(blocks)==1
 a,b=blocks[0].group(1,2)
 assert a.strip() and b.strip()
 text=re.sub(pattern,lambda m:m.group(1).rstrip()+"\n\n"+m.group(2).lstrip(),text)
 assert not re.search(r"(?m)^(<<<<<<< |=======|>>>>>>> )",text)
 assert p.read_bytes()==old;p.write_text(text,encoding="utf-8",newline="\n")
 resolution[name]={"method":"retain both disjoint appended rule/ledger blocks","ours_exact_in_result":a.strip() in text,"theirs_exact_in_result":b.strip() in text,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
 assert resolution[name]["ours_exact_in_result"] and resolution[name]["theirs_exact_in_result"]
p=W/"docs/HANDOFF.md";old=p.read_bytes()
canonical=(R/"docs/HANDOFF.md").read_bytes();text=canonical.decode("utf-8").replace("\r\n","\n")
parts=text.split("\n\n")
matches=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "PORTALCOREIPC CLAIM BEFORE SOURCE" in x]
assert len(matches)==1
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[matches[0]]=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC DEPENDENCY186 ordinarymerge source-complete oncodex/p6-portal-core-ipc, exacte51c0f24 underclaim9055/base193681. "
 "Original4 projection source/tests exactfrom186; only sharedAGENTS/ledger disjointappenditions retainedboth, HF takesfreshcanonicalmain currentNow/rows preservingallowners withthis isolatedtaskupdated. "
 "RootCodex01a1d35d-6f16/win-naji exact8 author5+Rootfactory/architecture3 stillUNIMPLEMENTED/notreleased. NEXT ordinary190ccfc then187fd3/finiteHTTP7+Pair4 union beforefreeze/sourceauthorrelease. "
 "Newclaim private-portal/v1 strictqueryecho/view, alloldcodecs/goldens/revision2 held. Current19333 Gateowner separate/actualruntimecontext retained; no inheritedGREEN/native/default/phaseacceptance. "
 "P5app/server/IMAGE/.3held; syncstatus99892LOCK_HELD/mirrorUNCONFIRMED/no break.")
text="\n\n".join(parts);lines=text.splitlines()
row="| P6 private portal Core IPC consumer |"
idx=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(idx)==1
lines[idx[0]]=row+" RootCodex01a1d35d-6f16 / transportauthor5 +Rootfactory/architecture3 / win-naji; codex/p6-portal-core-ipc | DEP186 source4 exact ordinarymerge; claim9055/exact8/sourceUNIMPLEMENTED. NEXT190ccfc→187fd3 +finiteHTTP7/Pair4 union/freeze beforeauthorrelease. No newruntime/native/default/phasecredit. |"
si=[i for i,x in enumerate(lines) if x.startswith("- سُجل ربط قراءة الحسابات")];assert len(si)==1
lines[si[0]]="- رُبطت ملفات قراءة الحسابات الأصلية في فرع ربط البوابة مع حفظ هويتها. يبقى جمع حماية الطلبات والاقتران وتوحيد ضوابطهما قبل بدء الربط الجديد؛ النتائج السابقة محفوظة ولا تُعد قبولًا للمجموعة."
assert p.read_bytes()==old and (R/"docs/HANDOFF.md").read_bytes()==canonical
p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
resolution["docs/HANDOFF.md"]={"method":"fresh canonical currentboard plus exact isolated portal task result","canonical_sha256":hashlib.sha256(canonical).hexdigest(),"other_owner_current_entries_preserved":True,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
dep="e51c0f24a32301f6e49b11fa63f552d1fe820322"
product=[n for n in subprocess.check_output(["git","diff","--name-only",dep+"^",dep],cwd=W).decode().splitlines() if n.startswith(("src/","tests/"))]
assert len(product)==4
for name in product:
 raw=subprocess.check_output(["git","show",dep+":"+name],cwd=W)
 assert (W/name).read_bytes()==raw,name
subprocess.run(["git","add","--",*names],cwd=W,check=True)
assert not subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).strip()
staged=subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines()
assert set(staged)==set(names+product),(staged,product)
subprocess.run(["git","commit","-m","merge(p6): retain private projection dependency for portal IPC"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()
parents=subprocess.check_output(["git","show","-s","--format=%P",head],cwd=W).decode().split()
assert parents==["9055cb5dfb7e4d53f3f399eb02bcb429902dea0f",dep]
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True)
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head
assert not subprocess.check_output(["git","status","--porcelain"],cwd=W).strip()
(E/"RESULT.json").write_text(json.dumps({"head":head,"parents":parents,"source4_exact":product,"resolution":resolution,"source_changes_outside_dependency":False,"runtime_acceptance":False,"next":"ordinary190 then187 finite architecture union"},indent=2)+"\n",encoding="utf-8",newline="\n")
print("DEP186_MERGED_PUSHED",head)
