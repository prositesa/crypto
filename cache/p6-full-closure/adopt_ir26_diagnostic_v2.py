from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';HERE=ROOT/'.cache/p6-full-closure/r12-root-cancel-witness-20261031/files/v2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(HERE/'READY.json')=='56a0041a8e6832063f1c0e73e10afa315a0fc7526fab8e855a0a16feb51b1b6b'
ready=json.loads((HERE/'READY.json').read_text(encoding='utf-8'))
for n,pin in ready['artifacts'].items():assert sha(HERE/n)==pin,n
name='tests/unit/deploy/test_brain_status_cancel_native.py';assert sha(WORK/name)=='c492bbb382570cccbb1c34acc09d30850f88c52d5644b95010904d674805a08e'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK,encoding='utf-8').strip()
requirements=json.loads((HERE/'requirements.json').read_text(encoding='utf-8'))
for n,pin in requirements['expected_critical_pins'].items():
    if n!=name:assert sha(WORK/n)==pin,n
(WORK/name).write_bytes((HERE/'test_brain_status_cancel_native.py').read_bytes());assert sha(WORK/name)==ready['source_sha256']
adoption=dict(format='p6.IR26-bounded-diagnostic-parent-adoption.v2',ready_sha256=sha(HERE/'READY.json'),source_sha256=sha(WORK/name),existing_other_critical_inputs_held=True,source_scope='Only new native witness catch diagnostic plus one bounded source-only traceback/context classifier; all real lifecycle/_case/product/native guards unchanged. Original failure cause UNKNOWN until actual new run; no error args/locals/text/profile/trace hooks.',resource='Only cache robust Name(volume-only)/same strict4 mounts and mandatory qualification inspect. Exact ownCID cleanup independent of nativeExit status, ownvolume afterCID. All original qualification predicates retained; cleanup never turns native failure into PASS.',original_first='Pure0e703/2183/ZIP4f52 actual AssertionError before product rows; original flagsfalse retained, externalownCID+volume cleanup strictabsence foreign0 bridge saved. Nonpure preflight refusal also preserved.',native='New actual pure Git freeze/bind/diagnostic only NEXT',phase_closed=False)
(HERE/'parent-adoption.json').write_text(json.dumps(adoption,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,l in enumerate(lines):
    if l.startswith('- **P6 integrated startup CURRENT CLAIM'):lines[i]=l.replace('Same author v2 bounded diagnosis/resource cleanup repair CACHEONLY running;', 'v2 diagnostic witness4565 ADOPTED READY56a004/static ready: one bounded own-source context classifier at existing catch, `_case`/Root guards/lifecycle/product bodies exact; resource378a fixes volume-only Name field and always verifies/removes own failedCID before ownedvolume, all qualification conjunctions retained plus mandatory inspect. Original cause UNKNOWN; new pure source freeze/binding/actual diagnostic NEXT;')
    if l.startswith('| P6 IR26 actual Root cancellation witness |'):lines[i]='| P6 IR26 actual Root cancellation witness | ROOT01a187fc / win-naji; same author v2 SOURCE ADOPTED | Actual firstRoot0e703/2183/ZIP4f52 failed AssertionError before product rows, original inner cleanup/identity held and outerfalse preserved. Parent strictownCID+volume cleanup bridge proved both absent/foreign0. v2 source4565/READY56a004 static ready adds bounded own-source location/context only; `_case` and guards/lifecycle unchanged. Resource378a robust bindName/failed-ownCID cleanup, qualification predicates held. Actual new PURE diagnostic NEXT, causeUNKNOWN/no Root pass. |'
    if l.startswith('- 2026-10-30 (ROOT '):lines[i]+=' IR26 v2 source4565/resource378a adopted/static ready; pure diagnostic freeze next, no actual Root positive.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add',name,'docs/HANDOFF.md'],['git','commit','-m','test(p6): expose bounded cancellation witness failure locations'],['git','push','origin','claude/p6-attestd-runkinds']]:subprocess.run(args,cwd=WORK,check=True)
print(json.dumps(dict(head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip(),source=sha(WORK/name),native='UNRUN')),flush=True)
