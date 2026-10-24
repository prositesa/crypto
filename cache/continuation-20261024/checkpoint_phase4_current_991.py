from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');cache=root/'.cache/continuation-20261024'
def git(where,*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=where,text=True,encoding='utf-8').strip()
assert hashlib.sha256((cache/'h4-execution/acceptance/first991.json').read_bytes()).hexdigest()=='67e66c4f469155bb7fdd697e2c022158ce4f64b65369344da7c13a294cd8bfce'
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: CURRENT PHASE4 CLOSEOUT, not accepted.
  Literal INDEP02 CLOSED bounded source350995e3: native two-producer HUMAN ceiling omission
  actually emits q15; unchanged independent FakeGuard refuses GUARD.RISK_PER_TRADE at decisive
  assertion320. Fresh baseline1PASS/restored1PASS and full1275 source/private/oracle restoration.
  Peerf10ae5b0; root first99167e66c4f469155bb7fdd697e2c022158ce4f64b65369344da7c13a294cd8bfce.
  Original UNRELATED_ASSERTION trial remains zero credit; own20extra0. No old proofs replayed.
  Guard repair174nativePASS retained. KR12 source68e37884/api-r3 has narrow residual review
  418341ce: missing configured/stored account estimated; no-USD legacy collector skips FX.
  Author handoff_audit owns13claimedpaths and is finishing decisive consumer controls plus
  typed component activation in existing risk_aggregate; old same-unit helpers preserved.
  Native final new scope,14original KR12 mutations and source-impact review remain OPEN.
  Actual public risk limits EXIT0/a5bdf28a; actual risk check EXIT4 ValueError/8283436c,
  no CheckResult/weightUNKNOWN. One failure-only trace instead met MarketRestError/d26148c9;
  that different failure does NOT diagnose original or count as accepted smoke. No retry loop.
  PR9 ordinary docs/history merge779d38e3 preserves canonicaldabab80f and main270653e7,
  no source/test blobs changed. PR4 externallymerged; PR5/6/7/8/11/12 supersededclosed,
  histories retained. PR9/10 open; Kimi's separate Phase6 PR13 is independentlyowned.
  NEXT finish KR12 focusednative/mutants/review/impact and diagnose/repair actual public CLI;
  integrate reviewedsource, then required H4/finalVtwice/ARM/thorough/scope/report/publicexit.
  Completed checks reused unless source impact/new failure justifies affected work.
  Verified agent merge remains authorized; no router/LIVE deployment. Sync watcher lock
  caused latestmanualattempt/status to exit1; never delete an active lock, retry at quiet point.
'''
arabic='\n- 2026-10-24: المتبقي لإغلاق المرحلة4: ربطKR12 واختباراته المتأثرة، إصلاح فشلrisk check الفعلي، ثم بوابات الإغلاق والدمج. الحارس174اختباراً واستقلاله الفعلي نجحا؛ المنجز محفوظ ولا يعاد دون سبب.\n'
records=[]
for tree,branch in [(root/'.claude/worktrees/codex-phase4-integration','codex/phase4-integration'),(root,'claude/project-status-remaining-dd262f')]:
    assert git(tree,'branch','--show-current')==branch
    assert not git(tree,'status','--porcelain=v1'),'concurrent edits, stop before docs write'
    p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8')
    assert 'CURRENT PHASE4 CLOSEOUT, not accepted.' not in text
    marker=next(line for line in text.splitlines() if line.startswith('## Now ('))+'\n'
    text=text.replace(marker,marker+block,1)
    marker=next(line for line in text.splitlines() if '(Arabic summary for the user)' in line)+'\n'
    text=text.replace(marker,marker+arabic,1)
    previous=next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    text=text.replace(previous,'| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | first991 bounded. Guard174GREEN; literalINDEP02 causal proof CLOSED. KR12 finalnative/14mutations/impact, publicriskcheckEXIT4, finalH4/V/ARM/thorough/report OPEN. |',1)
    p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    assert git(tree,'diff','--cached','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: checkpoint causal guard proof and remaining phase4 blockers'],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    records.append({'branch':branch,'head':git(tree,'rev-parse','HEAD')})
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text=memory.read_text(encoding='utf-8')
memory.write_text(text+'\n2026-10-24 CURRENT ROOTfirst99167e66c4f: literalINDEP02 actualtwo-producerceilingomission\n->nativeq15->unchangedFakeGuardG6assertion320, baseline1/restored1/full1275exact; peerf10ae5b0.\nOriginalunrelatedtrial0, ownextra0. source350995e3bounded; KR12impactreviewstilldue.\nGuard174PASS retained. KR12api-r3source68e37884 narrowreview418341ce; finalnative/14mutations,\ndecisiveconsumercontrols/componentactivationpending. No routine reruns. PubliclimitsEXIT0;\npubliccheckEXIT4ValueError/8283436c weightUNKNOWN. One diagnosticinsteadMarketRestError/d26148c9\nnotrootcauseprooforacceptance. PR9docsmerge779d38e3preservescanonical/main,sourceunchanged.\nOpenPR9/10plusindependentKimiPhase6PR13; duplicated5/6/7/8/11/12closedpreserved; PR4externalmerge.\nPhase4acceptanceFALSE. NEXTKR12/publiccheckthenH4/Vtwice/ARM/thorough/scope/report/verifiedmerge.\n',encoding='utf-8',newline='\n')
(cache/'phase4-current-991-checkpoints.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
