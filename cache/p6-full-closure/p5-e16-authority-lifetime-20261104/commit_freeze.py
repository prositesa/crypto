import hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');O=pathlib.Path(__file__).parent
assert json.loads((O/'STATIC-FOURTH.json').read_text(encoding='utf-8'))=={'ruff':0,'format':0,'mypy':0}
host=json.loads((O/'HOST-DATA-EXACT.json').read_text(encoding='utf-8'));assert host['exit']==0 and host['source_identity_held']
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert git(W,'branch','--show-current')=='codex/p5-authority-lifetime'
paths=['src/trader/sys/control/authority.py','tests/unit/control/test_authority_lifetime.py']
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E16 AuthorityState RAM lifetime-end CLAIM'):
        lines[i]='- **P5 E16 AuthorityState RAM lifetime-end CURRENT (ROOT01a187fc / win-naji):** Actual179303packet adopted on9cbdeps; RLockwholegrant/restore+permanentRAMend/no durablevoid/audit/capabilityburn. Rootstatic2GREEN+strictmypy2GREEN; restorepreconditions exactORshortcircuit order, aftercallbackendedgetter preservesreentrantguards (mypyfalse-narrow RED retained), alltestconjuncts retained. ExactcandidateWindowsDATA10PASS/sourcefilepinsheld; initialTEMPcollectionstop+wrongcanonicaleditable10F remainUNQUALIFIED hostharness, no nativeupgrade. NEXTfrozenLinux+ARM new10/affectedoldauthority/nativecontrol/SAMEreview/finalactualCORE400/currentgates/servicequiescence; fullphaseOPEN.'
    elif line.startswith('| P5 E16 AuthorityState RAM lifetime-end |'):
        lines[i]='| P5 E16 AuthorityState RAM lifetime-end | ROOT01a187fc / win-naji; codex/p5-authority-lifetime | Source179303+explicitRootmechanics/static3GREEN/exactsourceWindowsDATA10PASS; nativeLinux/ARM unrun/SAMEreview/finalactualSIZE/servicecloseorderingOPEN. No durableconsentvoid/phaseclaim. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line+' AuthorityRAMlifetimeend static3GREEN/exactsourceHOSTDATA10PASS/nativeUNRUN.'
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*(paths if root==W else []));git(root,'commit','-m','feat: permanently retire the process AuthorityState without voiding consent' if root==W else 'docs: record exact source authority lifetime DATA and static checks')
stat=git(W,'diff','--numstat','9cb7b6741e615205d6d821f89cc0ccd9abd043ab','HEAD','--',*paths)
size=sum(int(a)+int(b) for a,b,_ in (line.split('\t',2) for line in stat.splitlines()));assert size<=400,size
proof={'head':git(W,'rev-parse','HEAD'),'source_tests_actual_changed_lines':size,'numstat':stat,'source_pins':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'host_DATA_passed':10,'host_DATA_identity_held':True,'Linux_native_unrun':True,'final_actual_SIZE_HELD_until_dependencies_main':True,'phase_closed':False}
(O/'ROOT-COMMITTED.json').write_text(json.dumps(proof,indent=2),encoding='utf-8');print(json.dumps(proof),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B',str(B/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(B/'.cache/p5-authority-lifetime-first1')],check=True)
