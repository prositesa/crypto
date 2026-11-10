import ast
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');B=Path(__file__).parent
F=R/'.claude/worktrees/run-routeb-exec4-e277-x86-a'
HEAD='e277a4c78fb386b6ca7da2072f6bb9126c166428'
mode=sys.argv[1];assert mode in ('x86','arm')
O=B/('exec4-e277-'+mode);assert not O.exists();O.mkdir()
LABEL='DIAG-SI9B-EXEC4-E277A4C7-'+('X86-A' if mode=='x86' else 'ARM-A')
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=F)
if mode=='x86':
    (O/'CLAIM.json').write_text(json.dumps({'owner':'UID/uid_peer_causal_repair/win-naji','head':HEAD,'worktree':str(F),'status':'CLAIM_BEFORE_DETACHED_CREATE','authority':'Root diagnostic4 x86 then iffPASS clean ARM; no roles/useract'},indent=2)+'\n',encoding='utf-8')
    assert not F.exists()
    subprocess.run(['git','worktree','add','--detach',str(F),HEAD],cwd=R,check=True)
else:
    previous=json.loads((B/'ROOT_EXEC4_E277_X86_ACTUAL_RESULT.json').read_text(encoding='utf-8'))
    assert previous['exit']==0 and previous['outcomes']=={'passed':4}
    assert previous['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
def identity():
    assert git('rev-parse','--show-object-format').decode().strip()=='sha1'
    assert git('rev-parse','HEAD').decode().strip()==HEAD
    assert not git('status','--porcelain')
    rows=[]
    for item in git('ls-tree','-rz','--full-tree','HEAD').split(b'\0'):
        if not item:continue
        meta,name=item.split(b'\t',1);mode_bits,kind,oid=meta.decode().split();p=F/name.decode('utf-8')
        assert kind=='blob' and mode_bits in ('100644','100755')
        assert not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(F.resolve())
        raw=p.read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()==oid
        rows.append({'path':name.decode('utf-8'),'mode':mode_bits,'blob':oid,'sha256':hashlib.sha256(raw).hexdigest()})
    return rows
packet=json.loads((B/'UID_VAULT_LINK_FIXED_FROZEN.json').read_text(encoding='utf-8'))
assert packet['head']==HEAD and len(packet['selectors'])==4
for selector in packet['selectors']:
    path,name=selector.split('::');tree=ast.parse((F/path).read_text(encoding='utf-8'))
    assert any(isinstance(n,ast.FunctionDef) and n.name==name for n in tree.body)
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):assert 'request' not in n.args[0].value.replace(' ','').split(',')
before=identity()
assert hashlib.sha256((F/'tests/unit/deploy/test_si9_route_b_controls.py').read_bytes()).hexdigest()==packet['source_sha256']
wrapper=R/'_wf/claude-85437152/run_with_receipt.py';wrapper_sha='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest()==wrapper_sha
command=[sys.executable,'-I','-B','-X','utf8',str(wrapper),str(F),LABEL,'--diagnostic','pytest' if mode=='x86' else 'router-pytest','--leg','A','--label',LABEL,'--','-rP',*packet['selectors']]
(O/'START.json').write_text(json.dumps({'head':HEAD,'tree':packet['tree'],'command':command,'before':before,'wrapper_sha256':wrapper_sha,'status':'START_AUTHORIZED_DIAGNOSTIC_NOT_RESULT','scope':'ONLY4changed; no rawpressure270/14/7136 replay'},indent=2)+'\n',encoding='utf-8')
print('START '+LABEL,flush=True)
with (O/'wrapper.stdout.log').open('x',encoding='utf-8') as out,(O/'wrapper.stderr.log').open('x',encoding='utf-8') as err:
    done=subprocess.run(command,cwd=R,stdout=out,stderr=err)
after=identity();assert before==after
assert hashlib.sha256(wrapper.read_bytes()).hexdigest()==wrapper_sha
run=F/'.cache/linux-gate'/LABEL;shutil.copytree(run,O/'run-archive')
receipt_path=R/'.cache/integration/receipts'/f'{LABEL}.json';shutil.copyfile(receipt_path,O/'canonical-receipt.json')
receipt=json.loads(receipt_path.read_text(encoding='utf-8'));assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
summaries=list(run.glob('run-*/summary.json'));assert len(summaries)==1
summary=json.loads(summaries[0].read_text(encoding='utf-8'))
reports=[s['report'] for s in summary['steps'].values() if isinstance(s,dict) and isinstance(s.get('report'),dict)]
outcomes=reports[-1]['outcomes'] if reports else {}
scalars=[]
for log in summaries[0].parent.glob('*.log'):
    for line in log.read_text(encoding='utf-8',errors='replace').splitlines():
        if line.startswith('SI9B-STEP4-FD '):scalars.append(json.loads(line.removeprefix('SI9B-STEP4-FD ')))
(O/'PHYSICAL_PROOF.json').write_text(json.dumps({'before':before,'after':after,'raw_equal':True},indent=2)+'\n',encoding='utf-8')
result={'format':'root.routeb.exec4.actual-diagnostic.v1','head':HEAD,'tree':packet['tree'],'mode':mode,'label':LABEL,'exit':done.returncode,'identity':receipt['identity'],'outcomes':outcomes,'scalar_records':scalars,'summary':summary,'receipt':receipt,'qualification':'DIAGNOSTIC_ONLY_NOT_WHOLEGATE; historicalwholeambientFDcauseUNKNOWN','roles_or_operator_acts':False}
target=B/('ROOT_EXEC4_E277_'+mode.upper()+'_ACTUAL_RESULT.json')
with target.open('x',encoding='utf-8') as f:f.write(json.dumps(result,indent=2,sort_keys=True)+'\n')
print('TERMINAL',done.returncode,outcomes,hashlib.sha256(target.read_bytes()).hexdigest(),scalars,flush=True)
if done.returncode!=0:raise SystemExit(done.returncode)
assert outcomes=={'passed':4}
if mode=='arm':assert summary.get('complete') is True and summary['router']['removed'] is True
