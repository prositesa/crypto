"""Root physical integration of frozen disjoint four-file delivery, never main source."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
BASE=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1'
E=Path('\\\\?\\'+str(BASE.resolve()))
C=E/'clock-publication-remedy-v1'
T=C/'e2-timeline-deltas-r12-v1'
H=E/'DIAG-MODELS-ARCH-65E-A/hyg-current-boundaries-preflight-v1/source-remedy-clock-r12-v1'
N=C/'paired-measurement-clock-integration-r12-v1'
TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(root,*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()

assert not N.exists()
assert git(W,'rev-parse','HEAD')=='d146dca68a02d45af04efc4ba986dc032b414832'
assert not git(W,'status','--porcelain')
evidence={
    T/'DELIVERY_MANIFEST.json':'ee21a02132ffe67d8629fed6bc9b94ee02351c1b3c794ae7d497c67f1d161cbf',
    T/'ROOT_INTEGRATED_MEASUREMENT_REVIEW.json':'9f927699d95f522e067710f8f71f9a4ea8959c385088683b044e45ae5be1c977',
    H/'SOURCE_FREEZE_R1.json':'c5b4b57e21377ae7841c535fde082e307e38f7faf497467f25e7d27619e701d1',
    H/'ROOT_INTEGRATED_CLOCK_DECLARATION_REVIEW.json':'a8b9b205947b4d1e364720f929bd2fc7f0f94f3b80ad678dfe24f07c3653ec42',
}
for f,pin in evidence.items():assert sha(f.read_bytes())==pin,str(f)
files={
 'tests/unit/service/test_native_paper_primary_observed.py':(T/'candidate_primary_observed.py','f721dacb86c755996079771c4ffc171a0680aa686bc01014f2ce73c7653af645','07348af82d68c010a9f64747a2d34f510367f4d1d89396b447f69eb44c1d0714'),
 'tests/unit/service/test_native_paper_primary_effect_receiver.py':(T/'candidate_primary_effect_receiver.py','ce46626ff7e8141c2edcbd661306631716517cb671b8b560149e73c7e98045d8','6b1d8c6ef04175e8e4200ea65b82af946724c4ec35a96262a5c0d34b63f38b95'),
 'src/trader/admin/ctl/paper_clock_binding.py':(H/'delivery-r1/src/trader/admin/ctl/paper_clock_binding.py','07244f8a59275446d195187bda680e61961781ff2192016c707db84a6dde0cdb','bcdad68190d74526c37164cb58f6dc91ed6d5ed53b912c97a334e059b57efdaa'),
 'tests/unit/service/test_native_paper_market_clock.py':(H/'delivery-r1/tests/unit/service/test_native_paper_market_clock.py','28f017fe','c2706b4e7b4713e282a2cd50e50e1b4c1a0fd793e0143e2aed81434811db5cea'),
}
for name,(candidate,before,after) in files.items():
    assert name!='deploy/router/bootstrap.toml'
    current=sha((W/name).read_bytes())
    assert current==before or (len(before)==8 and current.startswith(before)),name
    assert sha(candidate.read_bytes())==after,name
    ast.parse(candidate.read_text(encoding='utf-8'))
N.mkdir()
physical={}
for name,(candidate,_before,after) in files.items():
    original=(W/name).read_bytes()
    backup=N/'original'/name;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(original)
    physical[name]={'before_sha256':sha(original),'candidate_sha256':after}
    (W/name).write_bytes(candidate.read_bytes())
    assert sha((W/name).read_bytes())==after
git(W,'diff','--check','--',*files)
at=datetime.now(timezone.utc).isoformat()
commits={}
for root in [W,R]:
    if root==R:assert not git(root,'status','--porcelain')
    f=root/'docs/HANDOFF.md';old=f.read_bytes();lines=old.decode('utf-8').splitlines()
    i=next(i for i,l in enumerate(lines) if l.startswith('ANSWER ') and 'Phase5 OPEN, same draftPR181, RootCodex01a1d35d' in l)
    lines[i]=('ANSWER '+at+' TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN, same draftPR181, RootCodex01a1d35d/win-naji. '
      'R12 FOURFILE source-integrated: E2measurement observed0734/receiver6b1d freezeee21, RootIR9f927 CLOSED0, Ruff2/Mypy2/full2084 held; HYGclockbindingbcdad/testc270 freezec5b4, RootIRa8b9 CLOSED0, Ruff2/Mypy2/full2085 held. '
      'One genuine private issued list/sharedcanonical+declare withrawbuilder/completerseal; oldcanonical/declare ASTonlyregistryNameinverse, alloldtestRAWprefix/downstreamCode/cells exact. TargetHYGold1/new0pureAST, remaining72 unchanged original73 inventory; new3+oldclockcontrols runtimeUNRUN. '
      'E2 onlymax24relativeClock/timingDATA at originalrefresh/conservation/intake/decide/fundingpoint, sameexistingtool/realcalls/firstdeadline/Work/financial/oracles/one_decide; no cure orperformanceacceptance. Semanticindent/Mypy1RED/scopeproofrefusals preserved UNQUALIFIED beforeanyphysical/runtime; originalouterasyncio.run nowexact. '
      'NEXT currentcomposeddefaultPG thenONEE2commit timing, negativeoriginalfirst_decide timing andnew3+oldclockdeclarationcontrols; no runtimebeforePGGREEN/identity. '
      'OriginalR11RED1/CLEAN6a14 (funding4.506/4.501s>3) andR8RED6/CLEAN21cb (FASTfundingstale; negativeUNITREJECTED staleMarket/staleIntent/calc/liquidity) remainuncured. '
      'ColdCLI095 originalPASS1/CLEAN40fe preserved; EXC73PASS9de2/ClocktripwirePASS/HTTPnative6PASSa852/cleanupd234/nativeprotection5+21 retained withoutreplay. VEN13 cacheauthorrecovery_source remainsWIP/unqualified, no physicalintegration; exactno-scannerwaiver/no-other-venueban. '
      'ActualprotectedPAPER/QUERY/protection/UNKNOWN+nonflatrecovery/default/H1-H5/V/performance/nativefullgates/finalintegratedreview/verifiedmerges/release/deploy/acceptance OPEN. Queue173->188->181 allunfinishedDRAFT. Sync80552/status86279LOCK_HELD; cachedmirrorunconfirmed/no lockbreak. Existingmemorytechnicalonly/no providerstore.')
    i=next(i for i,l in enumerate(lines) if l.startswith('| Phase 5 full closure |'))
    lines[i]='| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. R12 exact4 sourceintegrated: measurement0734/6b1d+clockdeclarationbcdad/c270, sourceIR9f927/a8b9 andstaticsheld; composedPG+actualnewcontrolsNEXT. PriorR11RED1/R8RED6uncured; HYGtarget1removed/72remain, VEN13WIP. ColdPASS40fe/EXC73/HTTPnative6/nativeprotection5+21 reused. ActualPAPER/QUERY/protection/recovery/default/H1-H5/V/fullgates/review/merge/release/deployOPEN. |'
    i=next(i for i,l in enumerate(lines) if l.startswith('| P5 import hygiene current closed boundaries |'))
    lines[i]='| P5 import hygiene current closed boundaries | RootCodex01a1d35d / postcommit_controls source / win-naji; PR181 | BOUNDED SOURCE INTEGRATED bcdad/c270, freezec5b4/RootIRa8b9 CLOSED0/Ruff2/Mypy2/full2085held. One private sharedissuedlist plus original one-shot constructorseal; target HYGold1/new0pureAST, remaining72 from73baselineOPEN. New3+oldgenuineclockcontrols aftercurrentPG; no allHYG/native/phasepass. |'
    i=next(i for i,l in enumerate(lines) if l.startswith('- نجح فحص مسار الأوامر العام على المصدر الحالي بكل شروطه الأصلية'))
    lines[i]='- دُمج تصحيح سجل إصدار الساعة وقياس التأخير المحدود في فرع العمل بعد نجاح مراجعة المصدر والفحوص الثابتة. الاختبارات الجديدة والمتأثرة بعد فحص المصدر الحالي هي التالية. بقيت٧٢ مخالفة نظافة ومخالفات المنصات، ومساراتPAPER وQUERY والحماية والتعافي والقبول الكامل مفتوحة؛ النجاحات السابقة محفوظة.'
    assert f.read_bytes()==old;f.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    changed=['docs/HANDOFF.md']
    if root==W:
        changed=list(files)+changed
        report=root/'docs/evidence/phase-5/report.md';before=report.read_bytes();text=before.decode('utf-8')
        marker='Clock5 Memoryb0/adminf86/Sourcea021 and additive Native7c are source-integrated.'
        assert text.count(marker)==1
        paragraph=('R12 measurement pair0734/6b1d is source-integrated, freezeee21/RootIR9f927\nCLOSED0 and Ruff/Mypy2 with full2084 identity PASS. Bounded original Clock\nrelative rows now distinguish refresh, conservation, intake, decide and funding\ncapture/selected point; no original call, first deadline or approval oracle changes.\nOriginal one-decide driver and16 negative helpers remain byte-exact. Earlier\nRuff/type/scope-projection refusals are retained UNQUALIFIED; no runtime occurred\non those candidates. This is measurement only: no cure or performance claim.\nCurrent composed pre-gate and actual ONEcommit/negative timing are NEXT.\n\nHYG clock declaration bcdad/c270 is also source-integrated, freezec5b4/RootIRa8b9\nCLOSED0/Ruff-Mypy2/full2085 identity PASS. One genuine private issued-port list\nis shared by canonical and declare; the raw builder/completion aliases are sealed\nafter one initial completion. Existing bodies differ only in registry Name,\nold test bytes and downstream defining Code/cells/namespace capture stay exact.\nThe unchanged pure AST rule sees old1/new0 in this module; remaining72 findings\nfrom the73 baseline remain open. New3 and retained actual clock declaration\ncontrols are UNRUN until the current composed pre-gate. No whole-HYG pass.\n\n')
        text=text.replace(marker,paragraph+marker,1);assert report.read_bytes()==before
        report.write_text(text,encoding='utf-8',newline='\n');changed.append('docs/evidence/phase-5/report.md')
        af=root/'AGENTS.md';ab=af.read_bytes();rule=('\nDiagnostic wrapper scope (2026-11-13): before typing or runtime, prove that each original test retains its outer asyncio.run(scenario()) and that no run call moved into the nested coroutine. Compare the full original AST after removing only explicit diagnostic additions; an unexecuted body can still type-check. Keep void-return monitoring primitives as ordered statements in a small diagnostic helper, never group their results in expression tuples merely to meet a statement budget. Preserve first static/scope failures as unqualified evidence.\n')
        assert af.read_bytes()==ab;af.write_bytes(ab+rule.encode('utf-8'));changed.append('AGENTS.md')
    git(root,'diff','--check','--',*changed)
    git(root,'add','--',*changed);git(root,'commit','-m','fix(p5): close clock declaration state and instrument original stale preparation')
    git(root,'push','origin','HEAD:'+git(root,'branch','--show-current'))
    commits[str(root)]={'head':git(root,'rev-parse','HEAD'),'tree':git(root,'rev-parse','HEAD^{tree}')}
record={'at':at,'status':'SOURCE4_INTEGRATED_REVIEW_STATIC_CLOSED_RUNTIME_UNRUN','physical':physical,'evidence':{str(p):pin for p,pin in evidence.items()},'commits':commits,'phase5':'OPEN','next':'Current defaultPG then actualONEE2/negative timing/new3+oldclock controls; no oldpassedreplay'}
f=N/'ROOT_PHYSICAL_INTEGRATION.json';f.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps({'at':at,'action':'R12frozen4sourceintegrated_Rootreviews_staticclosed_runtimeUNRUN','proof':sha(f.read_bytes()),'commits':commits,'next':record['next']})+'\n')
print(json.dumps({'proof':sha(f.read_bytes()),'commits':commits}))
