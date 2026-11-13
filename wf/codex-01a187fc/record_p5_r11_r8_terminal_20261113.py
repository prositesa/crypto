"""Record actual terminal failures in current Now/rows/report; preserve old evidence."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
C=Path('\\\\?\\'+str(C.resolve()))
TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(root,*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
for label,pin in [('DIAG-E2-COST-OFF-ONE-R11-A','6a14f50f3e4abd44934cae22d2f0dac72a0cb7d8e4f8c34d298a724658186a65'),('DIAG-GENUINE-COST-OFF6-R8-A','21cb47ad84e44a94102cf631b3fff934ad8011ef6a74f7d66a7cefa5754b8534')]:
    assert sha((C/label/'ROOT_ACTUAL_RESULT.json').read_bytes())==pin
at=datetime.now(timezone.utc).isoformat()
now=('ANSWER '+at+' TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN, same draftPR181, RootCodex01a1d35d/win-naji. '
    'Current095d/tree880a defaultPG GREEN0/207/all2589metadata2588publicRAW held. '
    'ActualR11ONEcommit RED0PASS1FAIL/CLEAN26.9s Root6a14f50f3e4a: originalfundingevent4.5058/receipt4.5012s>3 beforeE2body, allother11predicatestrue; optionalcostOFF didNOTcure. '
    'ActualR8changed6 RED0PASS6FAIL/CLEAN104.5s Root21cb47ad84e4: FAST3 reachStale/census/recollectedFULL/receipt/oldretire thenfinalapprovalfundingage3.523/3.106/3.128s>3; approval.verify/finalstate remainunexecuted. '
    'Negative3 originalfirst_decide nowmeasured UNIT/REJECTED/noapproval withsamecodes NTC.STALE_MARKET_DATA,RISK.STALE_INTENT,RISK.CALC_FAILURE,RISK.LIQUIDITY_UNKNOWN; observedfaultrows[] so no fundingexceptioncauseinferred. No negativecommit/matrix/retirementoracle reached. '
    'Alloriginalsource/canonicalreceipt/raw/producer.labelcleanup held; PAPER_RUNTIME_LIFETIME_CHANGED/cleanupsecondaryfailures retained. OldR7d122/R9d63/first6RED80e1 neveroverwritten. '
    'R12claime1e579fc: maintenance_recovery cache-only originalClock boundedtimeline proposal on exact2testfiles, allfresh/financial/deadline/oracles fixed; recovery_source cache-only VEN13 realguards/exact11rows+typedtotalrecon2, no scannerwaiver/globalforeignvenueban; HYGreadonlycurrent73=63HYG1+10HYG2, causeclassificationactive; coldpreflighte497undetermined andnotfixed. '
    'EXCsource851 actual73PASS/CLEAN9de223c1 (34newMODEL+38old+originalscanner1), ClocktripwirePASSf30d andHTTPnative6PASSa852/cleanupd234/sourceIR76463 remainreused, no passedcheckreplay. '
    'ActualprotectedPAPER/QUERY/protection/UNKNOWN+nonflatrecovery/default/H1-H5/V/performance/nativefullgates/finalintegratedreview/verifiedmerges/release/deployment/acceptance OPEN. Queue173->188->181 unfinishedDRAFT/noautomerge. '
    'Existingmemoryba22 local; sync12960LOCK_HELD/no completemirrorclaim. NEXT boundedactualdelay measurement thencausalrepair; VENcandidate; HYGencapsulation scope. No LIVE/paid/RouterOS/productcontainerauthority.')
summary='- المرحلة٥ مفتوحة: آخر تشغيلQUERY انتهى بإخفاق واحد، وحالاتPAPER الست بإخفاقات ستة. التوقف ما زال قبل الإكمال أو عند الموافقة النهائية؛ رفضُ الحالات السلبية ظهر بسبب قدم بيانات السوق والنية ونقص السيولة. جارٍ إصلاح التأخير ومخالفات المنصات، ثم البنية والحماية والتعافي والقبول الكامل. نجاحات٧٣ وHTTP٦ وفحص الساعة محفوظة ولا تُعاد.'
commits={}
for root in [W,R]:
    assert not git(root,'status','--porcelain'),str(root)
    f=root/'docs/HANDOFF.md'; original=f.read_bytes(); lines=original.decode('utf-8').splitlines()
    ni=next(i for i,line in enumerate(lines) if line.startswith('ANSWER 2026-11-13T16:02:19.882715+00:00 TO ROOT / CODEX-P6 / CLAUDE: Phase5 remains OPEN'))
    lines[ni]=now
    si=next(i for i,line in enumerate(lines) if line.startswith('- بقيت حالةQUERY الواحدة فاشلة قبل الإكمال بسبب حداثة التمويل'))
    lines[si]=summary
    pi=next(i for i,line in enumerate(lines) if line.startswith('| Phase 5 full closure |'))
    lines[pi]='| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Current095 PG0/207 exact. ActualR11RED1/CLEAN6a14 andR8RED6/CLEAN21cb: costOFF notcure; FASTfundingstale, negativeUNIT REJECTED staleMarket/staleIntent/calc/liquidity beforecommit. R12e1e5 timeline+VENcandidate active, HYG73/coldremaining. EXC73PASS9de2/ClockPASS/HTTPnative6PASSa852 reused. ProtectedPAPER/QUERY/protection/recovery/default/H1-H5/V/fullgates/review/verifiedmerge/release/deploy remain. |'
    hi=next(i for i,line in enumerate(lines) if line.startswith('| P5 import hygiene current closed boundaries |'))
    lines[hi]='| P5 import hygiene current closed boundaries | RootCodex01a1d35d / postcommit_controls readonly / win-naji; PR181 | Current pureAST735-source census73 findings=63HYG1+10HYG2, f3851f51, identityheld; old62 retained historical. Actual consumers/sealing/strong lifecycle debt classified before smallest real encapsulation; no blanket grant, unused alias or GC debt erasure. No source lease yet. |'
    assert f.read_bytes()==original
    f.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    changed=['docs/HANDOFF.md']
    if root==W:
        rf=root/'docs/evidence/phase-5/report.md'; rb=rf.read_bytes(); report=rb.decode('utf-8')
        old='every conservation/original oracle remain. Current composed pre-gate and ONEcommit\nFIRST are NEXT. Postfresh proof/observer/product delay shares remain unmeasured; no\nrepeated refresh or limit waiver.'
        new='every conservation/original oracle remain. Current095d default pre-gate passed0/207\nwith all2589 metadata/2588 publicRAW held. Actual ONEcommit R11 ended0PASS1FAIL/\nCLEAN26.9s, Root6a14f50f3e4a: original funding event4.505776381s and receipt\n4.501165220s exceed3s; allother11 predicates true. E2 body remains unreached.\nOptional cost OFF is not a cure. Postfresh proof/observer/product delay shares\nremain unmeasured; R12 originalClock bounded timeline proposal is assigned, with\nall fresh/Writer/census/financial/original oracles fixed. No repeated refresh or\nlimit waiver. Original archiver preparation used the wrong metadata/publicRAW\ncount; preserved before correction, without runtime replay or protected-file access.'
        assert report.count(old)==1; report=report.replace(old,new)
        old='Current pre-gate and changed6 FIRST are NEXT/UNRUN.'
        new='Actual first R8 six on095d ended0PASS6FAIL/CLEAN104.5s, Root21cb47ad84e4.\nFAST3 again reached Stale/census/newFULL/receipt/oldretirement before final\napproval rejected original funding event ages3.522675390/3.105562245/3.128362710s\nabove3s. Negative3 now each emit actual UNIT/REJECTED/noapproval and codes\nNTC.STALE_MARKET_DATA, RISK.STALE_INTENT, RISK.CALC_FAILURE and\nRISK.LIQUIDITY_UNKNOWN. Their fault rows are empty, so funding exception cause\nis not inferred. All negative commit/matrix/census/retirement checks remain\nunexecuted. All2589 metadata/2588 publicRAW and canonical receipts/logs held,\ncorrect original producer.label absent. Earlier original failures and secondary\ncleanup/runtime-lifetime faults remain preserved. Optional cost OFF is not a\ncure; no retry, canned approval, oracle removal or time-limit waiver.'
        assert report.count(old)==1; report=report.replace(old,new)
        assert rf.read_bytes()==rb; rf.write_text(report,encoding='utf-8',newline='\n');changed.append('docs/evidence/phase-5/report.md')
    git(root,'add','--',*changed)
    git(root,'commit','-m','docs(p5): record current QUERY and PAPER terminal failures')
    git(root,'push','origin','HEAD:'+git(root,'branch','--show-current'))
    commits[str(root)]=git(root,'rev-parse','HEAD')
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as stream:
    stream.write(json.dumps({'at':at,'action':'ActualR11RED1_R8RED6_sourceexact_cleanupheld_preserved','results':['6a14f50f3e4a','21cb47ad84e4'],'commits':commits,'next':'Measure actual delay; VENsourcecandidate; HYGreadonly; no unchanged73/Clock/native6 replay.'})+'\n')
print(json.dumps({'commits':commits,'at':at},ensure_ascii=False))
