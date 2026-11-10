import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO')
B=Path(__file__).parent
F=R/'.claude/worktrees/run-routeb-e36-failed14-x86-a'
HEAD='e36a176424c7d93de7d03233cc5e23bbe3cc81db'
LABEL='DIAG-SI9B-FAILED14-E36-X86-A'
def git(*args,cwd=R):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=cwd)
def save(name,data):
    with (B/name).open('x',encoding='utf-8') as out:
        out.write(json.dumps(data,indent=2,sort_keys=True)+'\n')
summary=json.loads((R/'.claude/worktrees/run-routeb-bcf-current/.cache/linux-gate/PRE-SI9B-BCFDEB5B-A/run-0001/summary.json').read_text(encoding='utf-8'))
selectors=[r['id'] for r in summary['steps']['pytest-A']['report']['failures'] if r['kind']=='failed']
assert len(selectors)==14 and len(set(selectors))==14
save('UID_E36_FAILED14_RECEIPT_CLAIM.json',{'owner':'UID/uid_peer_causal_repair/win-naji','head':HEAD,'detached_worktree':str(F),'scope':selectors,'authorization':'Root mechanical local diagnostic leg A only; no native router/roles/whole acceptance','status':'CLAIM_BEFORE_DETACHED_CREATE'})
assert not F.exists()
subprocess.run(['git','worktree','add','--detach',str(F),HEAD],cwd=R,check=True)
def identity():
    assert git('rev-parse','HEAD',cwd=F).decode().strip()==HEAD
    assert not git('status','--porcelain',cwd=F)
    rows=[]
    for line in git('ls-files','-s',cwd=F).decode().splitlines():
        meta,p=line.split('\t',1)
        mode,blob,stage=meta.split()
        data=(F/p).read_bytes()
        # Checkout LF/CRLF conversion is recorded separately; Git hashes canonical bytes.
        actual=git('hash-object','--',p,cwd=F).decode().strip()
        assert actual==blob,(p,actual,blob)
        rows.append({'path':p,'blob':blob,'sha256_physical':hashlib.sha256(data).hexdigest()})
    return rows
before=identity()
packet=json.loads((B/'UID_CURRENT_FIX_SOURCE_PACKET.json').read_text(encoding='utf-8'))
for path,sha in packet['file_hashes'].items():
    assert hashlib.sha256((F/path).read_bytes()).hexdigest()==sha
for selector in selectors:
    path,qualified=selector.split('::',1)
    name=qualified.split('[',1)[0]
    tree=ast.parse((F/path).read_text(encoding='utf-8'))
    assert any(isinstance(n,ast.FunctionDef) and n.name==name for n in tree.body)
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
            if n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):
                assert 'request' not in n.args[0].value.replace(' ','').split(',')
wrapper=R/'_wf/claude-85437152/run_with_receipt.py'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest()=='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
command=[sys.executable,'-I','-B','-X','utf8',str(wrapper),str(F),LABEL,'--diagnostic','pytest','--leg','A','--label',LABEL,'--',*selectors]
save('UID_E36_FAILED14_START.json',{'head':HEAD,'tree':git('rev-parse','HEAD^{tree}',cwd=F).decode().strip(),'command':command,'before':before,'status':'START_AUTHORIZED_DIAGNOSTIC_NOT_RESULT','old_whole_red':'Retained; fresh lowFD pass cannot establish old whole FD cause','selectors':selectors})
print('START '+LABEL,flush=True)
with (B/'UID_E36_FAILED14_WRAPPER.stdout.txt').open('x',encoding='utf-8') as out, (B/'UID_E36_FAILED14_WRAPPER.stderr.txt').open('x',encoding='utf-8') as err:
    done=subprocess.run(command,cwd=R,stdout=out,stderr=err)
after=identity()
assert before==after
receipt=json.loads((R/'.cache/integration/receipts'/f'{LABEL}.json').read_text(encoding='utf-8'))
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
summary_paths=list((F/'.cache/linux-gate'/LABEL).glob('run-*/summary.json'))
assert len(summary_paths)==1
raw_summary=summary_paths[0].read_bytes()
(B/'UID_E36_FAILED14_ACTUAL_SUMMARY.json').write_bytes(raw_summary)
log=summary_paths[0].parent/'pytest-A.log'
raw=log.read_bytes()
(B/'UID_E36_FAILED14_ACTUAL.log').write_bytes(raw)
fd=[line for line in raw.decode('utf-8',errors='replace').splitlines() if 'SI9B-STEP4-FD ' in line or 'SELFTEST_FAILED' in line]
save('UID_E36_FAILED14_RESULT.json',{'head':HEAD,'exit':done.returncode,'receipt':receipt,'summary':json.loads(raw_summary),'fd_and_failure_lines':fd,'before_after_physical_manifest_equal':True,'qualification':'DIAGNOSTIC_NOT_QUALIFYING; old wholeRED retained, no causal resolution from fresh lowFD pass'})
print('TERMINAL',done.returncode,fd,flush=True)
raise SystemExit(done.returncode)
