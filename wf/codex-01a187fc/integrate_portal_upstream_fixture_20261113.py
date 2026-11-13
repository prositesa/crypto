"""Join the source-qualified upstream fixture repair without touching portal author files."""
from pathlib import Path
import datetime,hashlib,json,re,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc";U=R/".claude/worktrees/p6-current-status-startup";B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E=B/"portal-runtime-next-v1/dependency-193-fixture-v1";assert not E.exists()
dep="6022deb708bd66cd6e354048e1de45047edcab47";parent="ab268ba583223bf4b464823cfdb5c6c9f045a283"
assert subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=W).decode().strip()==dep
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()==parent
docs=["AGENTS.md","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"]
assert set(subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).decode().splitlines())==set(docs)
E.mkdir()
for n in docs:
 for s in (1,2,3):
  raw=subprocess.check_output(["git","show",f":{s}:{n}"],cwd=W);out=E/f"stage{s}"/n;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
 out=E/"conflicts"/n;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes((W/n).read_bytes())
pattern=r"(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)"
for n in (docs[0],docs[2]):
 p=W/n;old=p.read_bytes();t=old.decode("utf-8");blocks=re.findall(pattern,t);assert len(blocks)==1
 t=re.sub(pattern,lambda m:m.group(1).rstrip()+"\n\n"+m.group(2).lstrip(),t)
 assert all(x.strip() in t for x in blocks[0] if x.strip())
 assert not re.search(r"(?m)^(<<<<<<< |=======|>>>>>>> )",t)
 assert p.read_bytes()==old;p.write_text(t,encoding="utf-8",newline="\n")
own=(E/"stage2/docs/HANDOFF.md").read_text(encoding="utf-8");up=U/"docs/HANDOFF.md";upraw=up.read_bytes();uptext=upraw.decode("utf-8")
a=own.split("\n\n");b=uptext.split("\n\n")
ai=[i for i,x in enumerate(a) if x.startswith("ANSWER ") and "CURRENTSTARTUP" in x];bi=[i for i,x in enumerate(b) if x.startswith("ANSWER ") and "CURRENTSTARTUP" in x];assert len(ai)==len(bi)==1
a[ai[0]]=b[bi[0]]
pi=[i for i,x in enumerate(a) if x.startswith("ANSWER ") and "PORTALCOREIPC " in x];assert len(pi)==1
needle="Rootwillordinaryjoinupstream1936022fixture-onlyrepair beforequalification, disjointauthor5.";assert a[pi[0]].count(needle)==1
a[pi[0]]=a[pi[0]].replace(needle,"Rootordinaryjoinedexact1936022fixture-onlyrepair; noauthor5sourceoverlap.",1)
a[pi[0]]+=" JoinedCoretest9afe/RootfixtureC09ef; actualoriginalPG54GREEN2bda and failed1PASS9f736 retained, old5unchanged/no replay. Current243diagnostic running upstream isolatedsource6022. Rootfactory6613WIP andauthor5ACTIVE remainunqualified; thismerge stagesdocs3+Coretest1 only, neverauthor5."
lines="\n\n".join(a).splitlines()
row="| P6 genuine current-account STARTUP STATUS vertical |";si=[i for i,x in enumerate(lines) if x.startswith(row)];ur=[x for x in uptext.splitlines() if x.startswith(row)];assert len(si)==len(ur)==1;lines[si[0]]=ur[0]
row="| P6 private portal Core IPC consumer |";si=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(si)==1;lines[si[0]]=lines[si[0]].replace("upstream193fixturejoin/","upstream6022fixtureJOINED/")
si=[i for i,x in enumerate(lines) if x.startswith("- نجح فحص ما قبل التشغيل لمسارSTATUS")];assert len(si)==1
lines[si[0]]="- نجحت الحالة المصححة لمسارSTATUS، مع حفظ خمس النجاحات السابقة. الحالات الجديدة المتبقية٢٤٣ تعمل علىLinux؛ أُضيف تصحيح التجهيز نفسه إلى فرع ربط البوابة دون تعديل ملفاته الجاري تنفيذها، والقبول الكامل باقٍ."
p=W/"docs/HANDOFF.md";old=p.read_bytes();assert up.read_bytes()==upraw;p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
test="tests/unit/service/test_brain_current_status.py";assert hashlib.sha256((W/test).read_bytes()).hexdigest()=="9afe2d9a2d9ba37ec95f2573a72f45b0299504ac0cc12a850c969d21726b01fb"
assert (W/test).read_bytes()==subprocess.check_output(["git","show",dep+":"+test],cwd=W)
assert hashlib.sha256((W/"src/trader/sys/service/brain.py").read_bytes()).hexdigest()=="6613c60f0c963f28fa9a2c39cbf9f592bcf41251d03040d894a5d30cc0c03620"
subprocess.run(["git","add","--",*docs],cwd=W,check=True)
assert not subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).strip()
staged=subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines();assert set(staged)==set(docs+[test]),staged
subprocess.run(["git","commit","-m","merge(p6): preserve qualified startup fixture repair in portal branch"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip();parents=subprocess.check_output(["git","show","-s","--format=%P",head],cwd=W).decode().split();assert parents==[parent,dep]
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True)
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head
(E/"RESULT.json").write_text(json.dumps({"head":head,"parents":parents,"staged_exact":staged,"fixture9afe_exact":True,"Rootfactory6613_held":True,"author5_not_staged_or_written":True,"actual_upstream_failed1_PASS":"9f736d364a771450232aecc1ee30724d49ec7c09d3e5c9b390f8479737650cf6","current243":"RUNNING separate6022 source","new_portal_acceptance":False},indent=2)+"\n",encoding="utf-8",newline="\n")
print("UPSTREAM_FIXTURE_JOINED",head)
