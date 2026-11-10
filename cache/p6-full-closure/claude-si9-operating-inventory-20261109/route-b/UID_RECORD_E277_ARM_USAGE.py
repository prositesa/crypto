import ast
import hashlib
import json
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Final
R=Path('C:/Users/NSDAA/CRYPTO');B=Path(__file__).parent;O=B/'exec4-e277-arm';F=R/'.claude/worktrees/run-routeb-exec4-e277-x86-a'
start=json.loads((O/'START.json').read_text(encoding='utf-8'));before={x['path']:x for x in start['before']}
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=F)
assert git('rev-parse','--show-object-format').decode().strip()=='sha1'
assert not git('status','--porcelain')
after=[]
for item in git('ls-tree','-rz','--full-tree','HEAD').split(b'\0'):
    if not item:continue
    meta,name=item.split(b'\t',1);mode,kind,oid=meta.decode().split();p=F/name.decode('utf-8')
    assert kind=='blob' and mode in ('100644','100755')
    assert not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(F.resolve())
    raw=p.read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()==oid
    sha=hashlib.sha256(raw).hexdigest();assert before[name.decode('utf-8')]['sha256']==sha
    after.append({'path':name.decode('utf-8'),'blob':oid,'sha256':sha})
assert len(after)==len(before)==2508
tree=ast.parse((F/'scripts/linux_gate.py').read_text(encoding='utf-8'));nodes=[]
for node in tree.body:
    if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in {'UsageError','validate_router_pytest_args'}:nodes.append(node)
    if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id in {'ROUTER_PYTEST_FLAGS','ROUTER_PYTEST_VALUED','_NODE_PATH_RE'}:nodes.append(node)
space={'re':re,'Final':Final,'Sequence':Sequence}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'<original-closed-router-argv-validator>','exec'),space)
try:space['validate_router_pytest_args'](['-rP'])
except space['UsageError'] as error:usage=str(error)
else:raise AssertionError('Expected actual argument refusal')
receipt=json.loads((O/'canonical-receipt.json').read_text(encoding='utf-8'))
assert receipt['exit']==2 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
(O/'PHYSICAL_PROOF.json').write_text(json.dumps({'before':start['before'],'after':after,'raw_equal':True},indent=2)+'\n',encoding='utf-8')
result={'format':'root.routeb.exec4.arm-usage-refusal.v1','head':start['head'],'label':'DIAG-SI9B-EXEC4-E277A4C7-ARM-A','exit':2,'identity':receipt['identity'],'outcomes':None,'tests_executed':0,'qualification':'USAGE_REFUSAL_BEFORE_ROUTER_RUN_SOURCE_CLEAN_NO_ARM_PASS','actual_original_validator_DATA_message':usage,'wrapper_limitation':'Underlying stderr is not forwarded by canonical845; do not invent rawstderr. Exact original purevalidator reproduces cause.','orchestration_error':'Recorder assumed summary exists after wrapper; missing-summary assertion retained. No subject test or source changes.','receipt':receipt,'source_or_role_changes':False,'full2508raw_beforeafter':True,'next':'Root exact flag disposition/newlabel required, no retry or silent option removal.'}
p=B/'ROOT_EXEC4_E277_ARM_ACTUAL_RESULT.json';p.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(hashlib.sha256(p.read_bytes()).hexdigest(),usage)
