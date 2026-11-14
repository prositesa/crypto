from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-market-schema-metadata'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'native-market-schema-failed2-terminal-handoff-v1';assert not E.exists();E.mkdir()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.check_output(['git','-C',str(w),*a]).decode('utf-8').strip()
N=B/'native-market-schema-failed2-runtime-preparation-v1/DIAG-P6-MARKET-SCHEMA-FAILED2-A'
result=json.loads((N/'ROOT_ACTUAL_RESULT.json').read_text(encoding='utf-8'))
assert sha(N/'ROOT_ACTUAL_RESULT.json')=='e92c646fc25bbeeaa907f0224f9eb41ef8cfcf0c950ff4149ab27df2ea88af17'
assert result['exit']==0 and result['outcomes']=={'passed':2} and result['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert json.loads((N/'OWNED_LABEL_ABSENCE.json').read_text(encoding='utf-8'))['owned_label_absent']
assert sha(B/'native-market-schema-actual2-test1-repair-v1/independent-root-review-v1/INDEPENDENT_TEST1_DOCS2_SOURCE_REVIEW.json')=='29abef30f7bfcf37c048ec0ffca0b5863936ee14ba94d1232d8ebe9f09b51fcc'
stamp=datetime.datetime.now(datetime.UTC).isoformat()
fact=('ACTUAL_FAILED2_BOUNDED_REPAIR_DONE. Frozen e557f36fce496a8794a92ed7bc369de6d5edb917/T129a321a/2490 '
      'CP520feb23/testcefa50/proofdaab/static1PASS0ed00/currentoriginalPG9f309624 GREEN54/allRAWindexheld. '
      'NonauthorP5Roottest1-docs2SOURCECLOSED029abef30 verified; originalsource10joinedef9f reusedonlyunchangedinputs. '
      'ActualDIAG-P6-MARKET-SCHEMA-FAILED2-A 2PASS0other/CLEAN pytest0.60s/step2.8 ROOTe92c646fc25bbeeaa907f0224f9eb41ef8cfcf0c950ff4149ab27df2ea88af17 '
      'atB/native-market-schema-failed2-runtime-preparation-v1; original845/full2490RAW+indexbeforeafterheld/no skip-deselect; '
      'ownedlabelABSENTc8d121e2/x86windowreturnedP5/noRootDockerleft. OriginalFIRST46RED44PASS2FAIL586b preserved; '
      'other44 source-specificinputsheld/no replay/no syntheticfresh46GREEN. AGENTS-ledgerlessonsdocs2samefixclaimed83386. '
      'NEXT P5existingStore-health-factory-sourceintegration/Core1001-original-schema-toRootexport/native/affected54+architecture-hardening/wholegates/finalbatch/verifiedmerge/release/default/full5-6OPEN. '
      'No canonicalP5 overwrite/financialWriteradoption/constantSchemaFact/absentDB0/nativeorwholephasecredit.')
for w,branch in [(W,'codex/p6-market-schema-metadata'),(R,'main')]:
 assert not git(w,'status','--porcelain=v1')
 hp=w/'docs/HANDOFF.md';raw=hp.read_bytes();ls=raw.decode('utf-8').splitlines()
 ids=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'MARKET_SCHEMA_METADATA10 CURRENT' in l];assert len(ids)==1
 ls[ids[0]]=f'ANSWER {stamp} TO ROOT / CODEX-P5: MARKET_SCHEMA_METADATA10 CURRENT '+fact
 ids=[i for i,l in enumerate(ls) if l.startswith('| P6 actual market schema metadata producer |')];assert len(ids)==1
 ls[ids[0]]='| P6 actual market schema metadata producer | RootP6Codex01a1d35d-6f16 / actualfailed2boundedDONE / win-naji; [Draft202](https://github.com/prositesa/crypto/pull/202) | e557/2490/CP520f/static1PASS0ed00/currentPG0-54 9f309/P5RootIR29abC0. Actualfailed2 2PASS/CLEANe92c/labelc8d1/windowreturned; original44P2F586bheld/no44replay/no46GREEN. NEXT P5Store-factoryjoin/CoreRootexport/native/whole54gates/batch/merge/default/full6OPEN. |'
 if w==R:
  ids=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'PHASE6 FULL CLOSURE CURRENT' in l];assert len(ids)==1
  ls[ids[0]]=(f'ANSWER {stamp} TO ROOT / CODEX-P5: PHASE6 FULL CLOSURE CURRENT OPEN. ProtectedPAPERstartup-oneorder-save-restart-recoveryunprovedunderP5owner. '
    'Meta202actualfailed2 2PASS/CLEANe92c/currentPG9f309GREEN54/P5sourceIR29abC0 on e557/2490; original44P2F586bheld/no synthetic46. '
    'HTTPsourcef3da/CPdd018/103UNRUN nowRootnonauthorjoined SOURCEC0 329e6796; source4held/owncarrier78f8/docs2followupnofixcredit; currentoriginalPG43873ACTIVE. '
    'SSEactual66P1F8243/admission-closeSOURCE3claim4efcauthoractive. Native201155PASSb612/source3e188authoractive/fixednativewheelrecipe+privateUID1000stage SOURCE-onlyaddenda/P5Rootgrant/NOactualbuild-native-Rootwindow. '
    'Source-onlyCore-schema-toRootauditp6_http_sourceactive/no codelease. RequiredB12-L12/pairedSTREAM/fullpayload/IMAGE-SI9/TLS/currentarch-hardening/wholex86-nativegates/mutations/integratedphasebatch/verifiedmainmerges/release-deploy/HF-memoryOPEN. '
    'Existingsharedmemoryv10updatedinplace3683317e/result69246ca1/cache-memorymirrorUNCONFIRMED/originalsync09657LOCK1nooverride; noRootDockeractive.')
  ids=[i for i,l in enumerate(ls) if l.startswith('| Phase 6 full closure (then 7, then 8) |')];assert len(ids)==1
  ls[ids[0]]='| Phase 6 full closure (then 7, then 8) | RootCodex01a1d35d-6f16 / win-naji; P5 separate01a1d35d-362d | OPEN. PAPERfullpathunproved; Metaactualfailed2PASS/CLEANe92c/PG0-54/IRC0; HTTPf3daSOURCEC0329e/103UNRUN/currentPGactive; SSEadmission-close3active; NativeRootcontrol3+fixedartifactrecipe SOURCEonlyactive/no nativewindow; Core-schema-exportauditactive. FullB12-L12/default/native/cohort/TLS/gates/review/merges/release-deploy/HF-memoryOPEN; memoryv10local/mirrorunconfirmed. |'
 ids=[i for i,l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')];assert len(ids)==1
 ls[ids[0]]='- المرحلة٦ مفتوحة. نجحت حالتا مخطط السوق المعادتان فعليًا واكتمل تنظيفهما؛ حُفظ الفشل الأصلي دون إعادة٤٤ حالة أو احتساب فحص شامل جديد. أُغلقت مراجعة مصدر إصلاح الواجهة وفحصه الحالي جارٍ. يستمر إصلاح اتصال السوق وفاحصRoot ومصدر حقائق المخطط؛ مسار PAPER والقبول النهائي باقيان.'
 new=('\n'.join(ls)+'\n').encode('utf-8');assert hp.read_bytes()==raw;(E/(w.name+'_BEFORE_HANDOFF.md')).write_bytes(raw);hp.write_bytes(new)
 subprocess.run(['git','-C',str(w),'add','--','docs/HANDOFF.md'],check=True)
 subprocess.run(['git','-C',str(w),'diff','--cached','--check'],check=True)
 subprocess.run(['git','-C',str(w),'commit','-m','Record bounded market repair pass and current phase 6 acceptance debt'],check=True)
 subprocess.run(['git','-C',str(w),'push','origin','HEAD:'+branch],check=True)
 head=git(w,'rev-parse','HEAD');assert git(w,'ls-remote','origin','refs/heads/'+branch).split()[0]==head
 print(branch,head,flush=True)
gh='C:/Program Files/GitHub CLI/gh.exe'
args=[gh,'pr','view','202','--repo','prositesa/crypto','--json','body,headRefOid,state,isDraft,autoMergeRequest,url']
prior=json.loads(subprocess.check_output(args).decode('utf-8'));assert prior['isDraft'] and prior['state']=='OPEN' and prior['autoMergeRequest'] is None
(E/'BEFORE_PR202.json').write_bytes((json.dumps(prior,indent=2)+'\n').encode('utf-8'))
body='''Add genuine market.db metadata provisioning and fresh read-only schema observations to the existing Store/startup path. Startup provisions the registered append-only metadata with FULL, closes it, and reopens the same database with NORMAL. Unknown legacy data remains refused; getters never provision or adopt financial writers.

Validation on e557f36fce496a8794a92ed7bc369de6d5edb917:

- Original current pre-gate: exit0, 54 affected paths, complete source/index identity held (9f309624).
- Original FIRST46 on a886cb93: 44 passed, 2 failed (586b559e). Both observer failures were repaired in the test only; corrected FAILED2: 2 passed, CLEAN, no skips or deselection (e92c646f). The other44 were not replayed, and the original RED result remains preserved.
- Strict static test1 checks passed; independent test1/docs2 source review closed (29abef30). Product source and existing functional requirements stayed unchanged by the observer repair.

This remains a draft. Integration with the current P5 Store/factory/health changes, the authentic Core-to-Root schema producer, native ARM/default qualification, all required affected and phase gates, integrated review, verified merge and release remain open. No full phase5/6 acceptance or synthetic whole46 result is claimed.
'''
bp=E/'PR202_BODY.md';bp.write_bytes(body.encode('utf-8'));assert b'\r' not in bp.read_bytes()
subprocess.run([gh,'pr','edit','202','--repo','prositesa/crypto','--body-file',str(bp)],check=True)
after=json.loads(subprocess.check_output(args).decode('utf-8'))
assert after['body'].replace('\r\n','\n')==body
assert after['isDraft'] and after['autoMergeRequest'] is None
assert after['headRefOid']==git(W,'rev-parse','HEAD')
(E/'AFTER_PR202.json').write_bytes((json.dumps(after,indent=2)+'\n').encode('utf-8'))
(E/'RESULT.json').write_bytes((json.dumps({'at':stamp,'phase6':'OPEN','source_head':result['head'],'actual_failed2_sha256':sha(N/'ROOT_ACTUAL_RESULT.json'),'PR202_body_exact':True,'draft':True,'autoMergeRequest':None,'head':after['headRefOid'],'sharedmemoryv10_local':'3683317ea17699c6eee28b9d382d5b20e2160a2711f013429cc78b7d0ea58fcb','cache_memory_mirror':'UNCONFIRMED'},indent=2)+'\n').encode('utf-8'))
print('PR202_BODY_VERIFIED',after['headRefOid'],flush=True)
