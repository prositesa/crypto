from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';P5=ROOT/'.claude/worktrees/project-status-remaining-dd262f';HERE=Path(__file__).resolve().parent;DEST=HERE/'native-test-repair-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=ROOT/'.cache/p6-cancel-repair1/P6-CANCEL-REPAIR-FAILED24-result.json';r=json.loads(p.read_text(encoding='utf-8'));report=r['summary']['steps']['pytest-B']['report']
assert r['qualified'] and r['before']==r['after']==[] and r['image_before']==r['image_after']
assert r['head']=='84585a3c17209ef9c4e73b1ccab930cc6ac786ae' and report['outcomes']=={'passed':24}
assert report['deselected']==0 and not report['failures'] and not report['skips']
assert sha(WORK/'src/trader/agent/brain/runtime.py')=='02cd62747742cb395bc1722f162ff2147e0f9f10017c035d2d260a594e2e9a15'
receipt=dict(format='p6.cancel-test-repair-native-result.v1',source=r['head'],files=r['file_count'],ZIP=r['archive_sha256'],result_sha256=sha(p),raw_sha256=r['log_sha256'],fresh_passed=24,scope='19previousfailednewDATAcases+5changedoldcases(two cleanup paths); original36passesremainon79f, no freshfull58/59/60claim.',production_unchanged=True,source_ZIP_image_collection_outcomes_held=True,Runtime_source_review='9d82421a907d0f48d86b974406e86922e0e370f2e85215a23b383de67cd635eb CLOSED0',IR26_actual_native_Root_causal_witness='OPEN',full_phase_accepted=False)
(DEST/'NATIVE-RESULT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
updates={
    '- **P6 integrated startup CURRENT CLAIM':'- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; 2026-10-31):** Phase6OPEN, independent5+6parallel bylatestexplicituserdecision; thenpreserved7/8. CurrentPR48 Runtime02cd cancellation-lifetime remedyadopted79f, source-review9d82421aCLOSED0: canceladmissionimmediate, dispatched/UNKNOWN exactunrenewedpermit held untilmatchedgenuinecleanup, currentlateCANCELLINGreport cleanup-only/no positive/UNKNOWNrelease. Originalnative79f/2178/ZIP1476d5f7 actual36PASS22FAIL preserved(raw0673); 19newinvalidextraaccount SIGNIN_CANCEL DATAhelper failures and3oldlifetime-expectationfailures repaired ONLYtesthelper+3functions. Runtime/Root/productionunchanged; allotherfunctionAST held/statics2GREEN. Freshfailed/changed24 ONLY PASS on84585a3c1/2178/ZIPf1cb686d/result'+sha(p if False else ROOT/'.cache/p6-cancel-repair1/P6-CANCEL-REPAIR-FAILED24-result.json')[:16]+'/rawb56f4768, strictsourceZIP/image/collection/outcomesheld. EarlierRoot58+4=62DATA/scans, imageONE, combinedCLOCK4d068(client86ad)/SBox1801(source5136) stayontheiroriginalsources, no blanketinheritance or replaywithoutchangedinput/failure/concern. NEXT actualRoot EXITED-before-C causalwitness/SAMEintegratedreview thenrealSTATUSinstalledidentity+currentCoreHELLO/Runnerconsumer/factory/portal/accountlifecycle/CLIversion-metadata/signedwheel-images/CoreUID/RO/ARM/P0/fullgates/mutations/SIZE/manualclassifier/verifiedmerges/release/deploy/laptop-offacceptance/SI9. MissingactualidentitykeepsSTATUSHELD; no desiredpin-as-measurement/fakeACK/Rootfenceweakening. ParentP5 auditPR76/source445d actual1502PASS/fullGateRUNNING; newP5StoreReads3filesREADY9e292e36/cacheonly, no samefileconcurrentwriter. Both5/6fullscopeOPEN; noLIVE/paid/secrets/user-onlyRouterOSacts.',
    '| P6 R12 cancellation context lifetime |':'| P6 R12 cancellation context lifetime | ROOT01a187fc / win-naji; Runtime02cdsource-reviewCLOSED0 | Original79f36PASS22FAILretained; validclosed-schemahelper+3oldfunctions strongercleanup/no-positive/UNKNOWN/identity/expiry controls, productionunchanged/statics2GREEN. Freshfailed/changed24PASS8458/2178/ZIPf1cb686d/rawb56f4768 withstrictbrackets. NEXT actualRootcausalwitness/SAMEbatchreview/ARM/factory/fullphase; no fullgateclaim. |',
    '- 2026-10-30 (ROOT ':'- 2026-10-30 (ROOT current2026-10-31): UsertransfersstoppedClaude5toROOT; independent5/6parallel. P5audit445d/2024 fresh1502PASS/raw72830f02; fullGate445D RUNNING, ARMrequired. P5Reads3CACHE READY9e292e36/statics/38DATAcases/nativeUNRUN. P6Runtime02cd source-reviewCLOSED0, original36PASS22FAILpreserved; test-onlyrepairfreshfailed/changed24PASS8458/2178/ZIPf1cb686d/rawb56f4768, productionunchanged. ActualRootIR26causalwitness/identity/Runner/factory/portal/ARM/P0/wholegates/release/deploy/SI9remain. Full5/6OPEN, preserved7/8deferred.',
}
for prefix,value in updates.items():
    at=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(at)==1,prefix;lines[at[0]]=value
for i,line in enumerate(lines):
    if line.startswith(('- **P6 R12 SBox STATUS source CURRENT','- **P6 R12 Root STATUS source CURRENT')):
        line=line.replace('Core-onlyIR26repair under e8e50a50(codeauthorRUNNING/cacheonly)','Core-onlyIR26remedy02cd source-reviewCLOSED0/testrepair24PASS; actualRootwitnessOPEN')
        line=line.replace('Core-onlyrepaircodeauthorRUNNING/cacheonly e8e50a50','Core-onlyremedy02cd source-reviewCLOSED0/testrepair24PASS; actualRootwitnessOPEN')
        lines[i]=line
# Preserve the current P5 owner facts as well, without copying any product code.
source=(P5/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
for prefix in ('- **Phase5 CURRENT FULL CLOSURE','| Phase 5 full closure |','| P5 E17 audit ports and service composition |','| P5 E17 Store-backed admin reads |'):
    value=next(x for x in source if x.startswith(prefix));at=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(at)<=1
    if at:lines[at[0]]=value
    else:lines.insert(next(i for i,x in enumerate(lines) if x.startswith('| Phase 5 full closure |'))+1,value)
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): record 24-pass cancellation repair and current parallel work'],['git','push','origin','claude/p6-attestd-runkinds']):subprocess.run(a,cwd=WORK,check=True)
print(json.dumps(receipt),flush=True)
