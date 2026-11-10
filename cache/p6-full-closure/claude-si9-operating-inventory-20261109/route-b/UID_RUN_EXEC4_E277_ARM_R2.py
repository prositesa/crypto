import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final
R=Path('C:/Users/NSDAA/CRYPTO');B=Path(__file__).parent
F=R/'.claude/worktrees/run-routeb-exec4-e277-x86-a';O=B/'exec4-e277-arm-r2'
HEAD='e277a4c78fb386b6ca7da2072f6bb9126c166428';LABEL='DIAG-SI9B-EXEC4-E277A4C7-ARM-R2-A'
assert not O.exists();O.mkdir()
packet=json.loads((B/'UID_VAULT_LINK_FIXED_FROZEN.json').read_text(encoding='utf-8'))
previous=json.loads((B/'ROOT_EXEC4_E277_X86_ACTUAL_RESULT.json').read_text(encoding='utf-8'))
assert previous['outcomes']=={'passed':4} and previous['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=F)
def physical():
    assert git('rev-parse','--show-object-format').decode().strip()=='sha1'
    assert git('rev-parse','HEAD').decode().strip()==HEAD
    assert not git('status','--porcelain')
    rows=[]
    for item in git('ls-tree','-rz','--full-tree','HEAD').split(b'\0'):
        if not item:continue
        meta,name=item.split(b'\t',1);mode,kind,oid=meta.decode().split();p=F/name.decode('utf-8')
        assert kind=='blob' and mode in ('100644','100755')
        assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(F.resolve())
        raw=p.read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()==oid
        rows.append({'path':name.decode('utf-8'),'mode':mode,'blob':oid,'sha256':hashlib.sha256(raw).hexdigest()})
    return rows
scope=packet['selectors'];assert packet['head']==HEAD and len(scope)==4
tree=ast.parse((F/'scripts/linux_gate.py').read_text(encoding='utf-8'));nodes=[]
for node in tree.body:
    if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in {'UsageError','validate_router_pytest_args'}:nodes.append(node)
    if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id in {'ROUTER_PYTEST_FLAGS','ROUTER_PYTEST_VALUED','_NODE_PATH_RE'}:nodes.append(node)
space={'re':re,'Final':Final,'Sequence':Sequence}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'<original-frozen-router-argument-preflight>','exec'),space)
assert space['validate_router_pytest_args'](scope)==tuple(scope)
for selector in scope:
    path,name=selector.split('::');tree=ast.parse((F/path).read_text(encoding='utf-8'))
    assert any(isinstance(n,ast.FunctionDef) and n.name==name for n in tree.body)
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):assert 'request' not in n.args[0].value.replace(' ','').split(',')
before=physical()
assert hashlib.sha256((F/'tests/unit/deploy/test_si9_route_b_controls.py').read_bytes()).hexdigest()==packet['source_sha256']
wrapper=R/'_wf/claude-85437152/run_with_receipt.py';sha='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest()==sha
command=[sys.executable,'-I','-B','-X','utf8',str(wrapper),str(F),LABEL,'--diagnostic','router-pytest','--leg','A','--label',LABEL,'--',*scope]
(O/'START.json').write_text(json.dumps({'head':HEAD,'tree':packet['tree'],'command':command,'before':before,'original_argument_validator_accepted':True,'status':'START_AUTHORIZED_NOT_RESULT'},indent=2)+'\n',encoding='utf-8')
print('START '+LABEL,flush=True)
with (O/'wrapper.stdout.log').open('x',encoding='utf-8') as out,(O/'wrapper.stderr.log').open('x',encoding='utf-8') as err:
    done=subprocess.run(command,cwd=R,stdout=out,stderr=err)
after=physical();assert before==after
assert hashlib.sha256(wrapper.read_bytes()).hexdigest()==sha
run=F/'.cache/linux-gate'/LABEL
if run.exists():shutil.copytree(run,O/'run-archive')
receipt_path=R/'.cache/integration/receipts'/f'{LABEL}.json'
receipt=json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.exists() else None
if receipt_path.exists():shutil.copyfile(receipt_path,O/'canonical-receipt.json')
summaries=list(run.glob('run-*/summary.json')) if run.exists() else []
summary=json.loads(summaries[0].read_text(encoding='utf-8')) if len(summaries)==1 else None
reports=[x['report'] for x in (summary or {}).get('steps',{}).values() if isinstance(x,dict) and isinstance(x.get('report'),dict)]
outcomes=reports[-1]['outcomes'] if reports else None
scalars=[]
if summaries:
    for log in summaries[0].parent.glob('*.log'):
        for line in log.read_text(encoding='utf-8',errors='replace').splitlines():
            if line.startswith('SI9B-STEP4-FD '):scalars.append(json.loads(line.removeprefix('SI9B-STEP4-FD ')))
(O/'PHYSICAL_PROOF.json').write_text(json.dumps({'before':before,'after':after,'raw_equal':True},indent=2)+'\n',encoding='utf-8')
record={'format':'root.routeb.exec4.arm-r2.actual.v1','head':HEAD,'tree':packet['tree'],'label':LABEL,'exit':done.returncode,'outcomes':outcomes,'summary':summary,'receipt':receipt,'physical2508_raw_before_after_exact':True,'scalar_records':scalars if scalars else None,'scalar_status':'OBSERVED_ORIGINAL_ARM_OUTPUT' if scalars else 'NOT_EXPOSED_UNMEASURED; never substitute x86 values','qualification':'DIAGNOSTIC_NOT_WHOLEGATE; old usage d17a33f4 preserved; no role/operatoract'}
target=B/'ROOT_EXEC4_E277_ARM_R2_ACTUAL_RESULT.json';target.write_text(json.dumps(record,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print('TERMINAL',done.returncode,outcomes,hashlib.sha256(target.read_bytes()).hexdigest(),flush=True)
if done.returncode!=0:raise SystemExit(done.returncode)
assert receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert summary and summary.get('complete') is True and summary['router']['removed'] is True
assert outcomes=={'passed':4}
