"""Commit immutable source checkpoint bytes through index only while author keeps live files."""
from pathlib import Path
import hashlib,json,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc";B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
C=B/"portal-runtime-next-v1/author-v1/checkpoint-001-production3";raw=(C/"CHECKPOINT.json").read_bytes()
assert hashlib.sha256(raw).hexdigest()=="df55882468a7a35003bfd28971fdc8b335ca141ba82afe38f1714aeb201e8087";q=json.loads(raw)
names={"src/trader_domain/brain_adminwire.py","src/trader/sys/service/brain_admin.py","src/trader_dash/core.py"};assert set(q["sources"])==names
assert not subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).strip()
E=B/"portal-runtime-next-v1/author-v1/checkpoint-001-preservation";assert not E.exists();E.mkdir()
objects={}
for name,h in q["sources"].items():
 data=(C/"SOURCE"/name).read_bytes();assert hashlib.sha256(data).hexdigest()==h
 oid=subprocess.check_output(["git","hash-object","-w","--stdin"],cwd=W,input=data).decode().strip()
 subprocess.run(["git","update-index","--add","--cacheinfo","100644",oid,name],cwd=W,check=True)
 assert subprocess.check_output(["git","show",":"+name],cwd=W)==data
 objects[name]=oid
p=W/"docs/HANDOFF.md";old=p.read_bytes();text=old.decode("utf-8");parts=text.split("\n\n");ids=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "PORTALCOREIPC " in x];assert len(ids)==1
parts[ids[0]]+=" HISTORICAL AUTHORPRODUCTION3 checkpoint001 df558824 preservedviaINDEX-ONLY/SOURCE immutablepins wire d236/admin72b3/client3198 whileauthorcontinueslive5. ActualinitialRuffRED+strictMypyRED/formatPASS retained; knowncleanup/definingsource refinements+newtests2 stillpending. Thisis deliberateWIP, no runtime/staticcure/readiness/phasecredit; no livefilewrite/reset/rebase or source5overwrite byRoot. NEXT finishauthor5/static/inverses thenfiniteactualclientarchitecture/ONEintegratedreview/Linuxhealthy."
lines="\n\n".join(parts).splitlines();row="| P6 private portal Core IPC consumer |";ids=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(ids)==1;lines[ids[0]]+=" Historicalprod3df558 STATICRED/formatPASS preservedindexonly, author5ACTIVE/new2testsunfinished; notready. |" if False else lines[ids[0]].rstrip(" |")+" Historicalprod3df558 STATICRED/formatPASS preservedindexonly; author5ACTIVE/new2testsunfinished/notready. |"
si=[i for i,x in enumerate(lines) if x.startswith("- حُفظ تعديل منشئ الإنتاج")];assert len(si)==1
lines[si[0]]="- حُفظت النسخة الأولى لواجهة القراءة وعميل البوابة مع تعديل منشئ الإنتاج. فحوص المصدر الأولية طلبت تصحيحات ما زالت قيد التنفيذ، واختبارات الربط لم تكتمل بعد؛ لا قبول تشغيلي لهذه النسخة."
assert p.read_bytes()==old;p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","--","docs/HANDOFF.md"],cwd=W,check=True)
staged=subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines();assert set(staged)==names|{"docs/HANDOFF.md"}
subprocess.run(["git","commit","-m","wip(p6): preserve initial private portal IPC source and static findings"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()
for name,h in q["sources"].items():assert hashlib.sha256(subprocess.check_output(["git","show",head+":"+name],cwd=W)).hexdigest()==h
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True)
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head
(E/"RESULT.json").write_text(json.dumps({"commit":head,"checkpoint_sha256":hashlib.sha256(raw).hexdigest(),"historical_sources":q["sources"],"index_blob_oids":objects,"direct_live_source_writes":False,"author_continues_live_files":True,"status":"HISTORICAL_WIP_STATIC_RED_NOT_ACCEPTANCE"},indent=2)+"\n",encoding="utf-8",newline="\n")
print("IMMUTABLE_PORTAL3_PRESERVED",head)
