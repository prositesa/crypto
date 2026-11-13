"""Claim the existing Phase6 private portal IPC prerequisite before source edits."""
from pathlib import Path
import datetime, hashlib, json, os, subprocess
R=Path("C:/Users/NSDAA/CRYPTO")
B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
Q=B/"portal-runtime-next-v1/READONLY_QUALIFICATION_V1.json"
assert hashlib.sha256(Q.read_bytes()).hexdigest()=="7e7ce1a5b6745d74d305cf451aaf06f18749c95958422c51990a03a2ac15e796"
q=json.loads(Q.read_bytes())
for name,pin in q["effective_plan_pins"].items():
    assert hashlib.sha256((R/name).read_bytes()).hexdigest()==pin, name
base=q["heads"]["193"]
assert base=="681dfb780f9d00994b13190ab4839d449fe3df7f"
W=R/".claude/worktrees/p6-portal-core-ipc"
branch="codex/p6-portal-core-ipc"
row="| P6 private portal Core IPC consumer |"
assert row not in (R/"docs/HANDOFF.md").read_text(encoding="utf-8")
assert not W.exists()
assert subprocess.run(["git","show-ref","--verify","--quiet","refs/heads/"+branch],cwd=R).returncode==1
names=subprocess.check_output(["git","ls-tree","-r","--name-only",base],cwd=R).decode("utf-8").splitlines()
assert len(names)==2513 and "deploy/router/bootstrap.toml" not in names
subprocess.run(["git","-c","core.fsmonitor=false","worktree","add","-b",branch,str(W),base],cwd=R,check=True)
assert not subprocess.check_output(["git","status","--porcelain"],cwd=W).strip()
E=B/"portal-runtime-next-v1/implementation-claim-v1"
assert not E.exists()
E.mkdir()
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
paths=q["exact8_paths"]
assert len(paths)==len(set(paths))==8
claim={
 "utc":stamp,"task":"P6 private portal Core IPC consumer",
 "owner":"Root Codex01a1d35d-6f16 / p6_transport_continuation / win-naji",
 "branch":branch,"worktree":str(W),"base":base,
 "qualification_sha256":hashlib.sha256(Q.read_bytes()).hexdigest(),
 "effective_scope":q["effective_scope"],"plan_pins":q["effective_plan_pins"],
 "exact8_paths":paths,"ownership":q["ownership"],
 "selected_closed_tag":{"field":"projection","literal":"private-portal/v1"},
 "reply_scope":"exact original PortalRead query echo and original BrainPortalView; same request_id/v2/brain.reply",
 "contract":q["contract"],
 "dependency_order":[{"pr":n,"head":q["heads"][n]} for n in ("186","190","187")],
 "integration":"Ordinary merge commits on isolated task branch; preserve original dependency production/test bytes, resolve shared docs and finite HTTP7/Pair4 architecture union. Never merge main or assume old GREEN transfers.",
 "architecture":"Root only: exact existing HTTP7 and Pair4 finite union before actual client findings; no scanner/grant waiver; scope.py registry wiring is dependency merge input, not new client ownership.",
 "before":{name:hashlib.sha256((W/name).read_bytes()).hexdigest() if (W/name).exists() else None for name in paths},
 "current33":"Separate original193 H681/Td5f freeze under gate orchestrator exclusive WT lease; no changes to its working tree/index/HANDOFF.",
 "release":"NO AUTHOR SOURCE RELEASE until dependency merge and source qualification frozen by Root; Root owns brain.py and architecture2 only.",
 "fixed":["All legacy admin v1/v2 bytes/goldens/reader_revision2 and old test function ASTs",
          "Original projection4 producer/test inputs from186",
          "Current193 original29+dependency4 behavior/source except claimed isolated brain.py factory construction/bind hunk",
          "P5 app.py/server.py/IMAGE/native maintenance and protected bootstrap content",
          "No new feature/framework/credential reader/model call/provider auth or Root permission"],
 "acceptance":"Source work only; actual Linux healthy, focused/affected, genuine UID/default/native/final whole gates/integrated review/verified merges/release/deploy/fullPhase6 OPEN",
 "sync":"Latest original sync/status99892 exit1 LOCK_HELD; no break; ignored cache/shared memory mirror UNCONFIRMED; ordinary source commits pushed separately."
}
(E/"CLAIM.json").write_text(json.dumps(claim,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
p=W/"docs/HANDOFF.md"
old=p.read_bytes()
text=old.decode("utf-8").replace("\r\n","\n")
assert row not in text
marker="## Now (current entries only)\n"
assert text.count(marker)==1
now=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC CLAIM BEFORE SOURCE, RootCodex01a1d35d-6f16/win-naji/{branch}/base681dfb7. "
 "ExistingPhase6 L12/B11 underAM6/P78/effective6pins held; qualified7e7ce1a5, implementation-claim-v1/CLAIM.json. "
 "Exact8: author adminwire+BrainAdmin+NEWdash/core.py+oldadminwiretest+NEWdash/coretest; Rootisolatedbrain.py factory andarchitecture2 only. "
 "Selected mandatory projection=private-portal/v1, originalPortalRead queryecho+BrainPortalView, oldbarestatus/v1/v2/goldens/revision2 fixed. "
 "NEXT ordinarydependencies186e51c then190ccfc then187fd3 and finiteHTTP7+Pair4 registry/testunion beforeauthorrelease; no repeatedoldGREEN/runtimecredit. "
 "Current19333 H681/Td5f and independentreview71fa SOURCE_C0 remain underGateowner originalPG→HEALTHY6, no sourceWT/HF/index overlap. "
 "No P5app/server/IMAGE/.3 edits; HTTPpairedread/ASGI/HTTPS/SSE/default/UID/native/release/finalgates/merge/deploy/full6OPEN. "
 "Latestoriginalsyncstatus99892LOCK_HELD/mirrorUNCONFIRMED/no break; branchclaim ordinarypushed; canonicalpointer pendingRootcoordination.")
text=text.replace(marker,marker+"\n"+now+"\n",1)
lines=text.splitlines()
index=next(i for i,line in enumerate(lines) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |"))
lines.insert(index+1,row+f" RootCodex01a1d35d-6f16 / transportauthor5 +Rootfactory/architecture3 / win-naji; {branch} | CLAIMED before source on681dfb7; exact8/qualified7e7c/closedprivate-portal-v1. Ordinary186→190→187 +finiteHTTP7/Pair4 union NEXT before authorrelease. No source/runtime/native/phase acceptance. |")
summary="## ملخص للمستخدم (Arabic summary for the user)"
si=lines.index(summary)
lines.insert(si+2,"- حُجز ربط قراءة الحسابات الموجودة بينCore والبوابة في فرع مستقل، بنطاق ثمانية ملفات. تسبق التنفيذَ مطابقةُ اعتمادات الاقتران وحماية الطلبات؛ فحص مسار الإقلاع مستمر على نسخته المنفصلة، والقبول الكامل للمرحلة٦ باقٍ.")
assert p.read_bytes()==old
tmp=p.with_name(".HANDOFF.portal-ipc-claim.tmp")
assert not tmp.exists()
tmp.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
assert p.read_bytes()==old
os.replace(tmp,p)
assert not subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).strip()
subprocess.run(["git","add","--","docs/HANDOFF.md"],cwd=W,check=True)
assert subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).strip()==b"docs/HANDOFF.md"
subprocess.run(["git","commit","-m","docs(p6): claim private portal Core IPC and exact dependency integration"],cwd=W,check=True)
subprocess.run(["git","push","-u","origin",branch],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/"+branch],cwd=R).decode().split()[0]==head
assert not subprocess.check_output(["git","status","--porcelain"],cwd=W).strip()
(E/"RESULT.json").write_text(json.dumps({"claim_commit":head,"base":base,"branch":branch,"source_changes":False,"remote_verified":True,"author_release":False},indent=2)+"\n",encoding="utf-8",newline="\n")
print("PORTAL_IPC_CLAIM_PUSHED",head)
