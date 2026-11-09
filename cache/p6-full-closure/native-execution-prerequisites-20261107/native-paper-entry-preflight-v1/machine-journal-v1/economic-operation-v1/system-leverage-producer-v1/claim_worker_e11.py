from pathlib import Path
import json, subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-paper-system-settings'
Q=Path(__file__).parent
def run(*args):
    p=subprocess.run(args,cwd=W,capture_output=True,check=True);return p.stdout.decode('utf-8').strip()
assert run('git','rev-parse','HEAD')=='15cecbd012c8ee439b29e0c8fc2cfaa0b31195bb'
assert not run('git','status','--porcelain')
p=W/'docs/HANDOFF.md';t=p.read_text(encoding='utf-8')
old=next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
t=t.replace(old,'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; no-H1 setting context corrected15cec, originalPRIMARY/math exact; e1ab historical PG171/effectivebase qualified. Root has RELEASED precise worker metadata proposal6ec3: actual issuedSYSTEMWork +pending retainedJob/Future/realretained andPaperWriter Thread provenance, fullcaller loop checks retained, metadata-safe originalPlan/Source guards onworker. UID owns Store2/test and context-only callback cofactor81158. CLAIM beforecode: native_paper work/capture/context; paper_runtime._observe/new_run_system; paper_order_records systemcapture; paper_plans newmetadata parent; paper_financial_source metadataoutcome +ownedtest only. No retained_job changes/newpool/valuecache/guardwaiver. NEXT ordinary UID81158, implement bounded actualworker path/hostile controls/currentPG/ONEreview/genuinepositive. AllnativeUNRUN/notREADY/default/finaltrainOPEN.',1)
old=next(x for x in t.splitlines() if x.startswith('| P5 native PAPER SYSTEM setting producer |'))
t=t.replace(old,'| P5 native PAPER SYSTEM setting producer | E11 actualwork/actor/Source/Plan/runtime; UID Store2+genuine tests; Rootreview/native | CLAIMED precise worker provenance+metadata nodes per6ec3 after15cec; UID81158 context supplier pendingordinaryunion. Native positive/recovery/hostile/currentPG/review/default/finaltrain OPEN, no READY. |',1)
p.write_text(t,encoding='utf-8',newline='\n')
run('git','add','docs/HANDOFF.md');run('git','commit','-m','Claim genuine SYSTEM retained-worker provenance remedy')
run('git','push','origin','codex/p5-native-paper-system-settings')
(Q/'WORKER_CLAIM.json').write_text(json.dumps({'head':run('git','rev-parse','HEAD'),'proposal':'6ec3f61cb2984c6ae644e9005dab0a097d5ed61927ebff7f53b539533484506e','owner':'E11 / Root01a187fc / win-naji','native':0},indent=2)+'\n',encoding='utf-8')
print(run('git','rev-parse','HEAD'))
