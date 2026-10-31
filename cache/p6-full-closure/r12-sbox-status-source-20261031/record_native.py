from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
path=ROOT/'.cache/p6-sbox-status1/P6-SBOX-STATUS-FIRST70-AFFECTED20-result.json'
data=json.loads(path.read_text(encoding='utf-8'))
assert data['qualified'] and data['exit']==0 and not data['before'] and not data['after']
assert data['head']=='5136e7d910c7e81bb3e0f5cd6045da5000723cc3' and data['file_count']==2177
assert data['archive_sha256']=='35728375ab9b24c0b3aeaec1bbc73a73293c336b9a5acc872ca869f174f19951'
assert data['image_before']==data['image_after']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
report=data['summary']['steps']['pytest-B']['report']
assert report['outcomes']=={'passed':1801} and report['deselected']==0 and not report['failures'] and not report['skips']
ready=json.loads((HERE/'READY.json').read_text(encoding='utf-8'))
for name,pin in ready['source_pins'].items():assert sha(WORK/name)==pin
review=ROOT/'.cache/p6-full-closure/integrated-ir26-status-source-review.json'
assert sha(review)=='93f073382188f2d847de1a9a56810944de208a680c1ce29072f37a1098937110'
receipt=dict(format='p6.sbox-status-first-native-result.v1',source=data['head'],files=data['file_count'],archive_sha256=data['archive_sha256'],result_sha256=sha(path),raw_sha256=data['log_sha256'],passed=1801,new_DATA_and_FD_seal_cases=70,actually_affected_architecture_boundary_and_old_callers_cases=1731,strict_source_ZIP_image_AST_collection_outcomes=True,integrated_review_IR26_OPEN=sha(review),review_finding='STATIC_CAUSAL_PATH_NEEDS_NATIVE_WITNESS: cancellation/permit lifetime; claimed Core-only repair e8e50a50 actually RUNNING/cache-only.',whole_phase_or_factory_or_ARM_or_P0_acceptance=False)
target=HERE/'NATIVE-RESULT.json';assert not target.exists();target.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';original=p.read_bytes();lines=original.decode('utf-8').splitlines()
result_short=sha(path)[:16]
for i,line in enumerate(lines):
    if line.startswith(('- **P6 integrated startup CURRENT CLAIM','- **P6 R12 SBox STATUS source CURRENT','| P6 R12 SBox STATUS binding','- 2026-10-30 (ROOT ')):
        line=line.replace('FIRST70nativeUNRUN','FIRST70+affected20 actual1801PASS')
        line=line.replace('FIRSTnativeUNRUN','FIRSTactualx86B1801PASS=70newDATA/FD/seal+1731affectedarchitecture12/frozenboundary/oldaccounts/helper/EOF/protocol/server on5136/2177/ZIP35728375/result'+result_short+'/raw34981215; strictsourceZIP/image/collection/alloutcomesheld')
        line=line.replace('FIRST20functions/70casesnativeUNRUN','FIRSTx86B1801PASS=70new+1731affected on5136/2177/ZIP35728375/result'+result_short)
        line=line.replace('FIRST70+actuallyaffectednativeUNRUN','FIRSTx86B1801PASS=70new+1731actuallyaffected on5136/2177/ZIP35728375/result'+result_short)
        line=line.replace('SAMEintegratedIR26reviewerRUNNING','SAMEintegratedIR26OPEN93f07338 cancellation-lifetimefinding/nativecausalwitnesspending')
        line=line.replace('SAMEintegratedIR26RUNNING','SAMEintegratedIR26OPEN93f07338 cancellation-lifetimefinding/nativecausalwitnesspending')
        line=line.replace('SAMEintegratedrevieweractuallyRUNNING IR26','SAMEintegratedIR26 completedreceipt93f07338butOPEN cancellation-lifetimefinding/nativecausalwitnesspending')
        line=line.replace('FirstSBox70+affected20 actualnativeRUNNING on5136/2177/ZIP35728375; no finalverdict.','FirstSBox70+affected20 actualx86B1801PASS on5136/2177/ZIP35728375/result'+result_short+'/raw34981215, allsourceZIP/image/collection/outcomesheld; no nativeRootSTATUS/fullfactory/ARM/P0/phaseacceptance. Core-onlycancelrepaircodeauthorRUNNING/cacheonly under e8e50a50; no Rootfence/unknown weakening.')
        lines[i]=line
at=next(i for i,line in enumerate(lines) if line.startswith('| P6 R12 cancellation context lifetime |'))
lines[at]=lines[at].replace('No source edits yet; parentfirstSBoxnative running.','CodeauthoractuallyRUNNING/cacheonly, no adoptedrepairyet; firstSBoxnative1801PASS on5136 doesNOTprovefix oractualcausalwitness.')
assert p.read_bytes()==original;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): record STATUS 1801-pass focused acceptance and open review'],['git','push','origin','claude/p6-attestd-runkinds']):subprocess.run(argv,cwd=WORK,check=True)
print(json.dumps(receipt),flush=True)
