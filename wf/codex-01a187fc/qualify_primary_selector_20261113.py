from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-observed-selector-budget-v1'
names=['src/trader/store/repos/paper.py','tests/unit/store/test_paper_primary_effect_index.py']
commands=[('RUFF',[str(R/'.venv/Scripts/ruff.exe'),'check',*names]),('FORMAT',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*names]),('MYPY',[str(R/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy',*names])]
summary=[]
for label,argv in commands:
    with (E/(label+'.stdout.log')).open('xb') as out, (E/(label+'.stderr.log')).open('xb') as err:
        result=subprocess.run(argv,cwd=W,stdout=out,stderr=err)
    summary.append({'check':label,'exit':result.returncode,'argv':argv})
    print(label,result.returncode,(E/(label+'.stdout.log')).read_text(encoding='utf-8')[-2000:],(E/(label+'.stderr.log')).read_text(encoding='utf-8')[-1000:],flush=True)
    if result.returncode:
        (E/'STATIC_FAILURE.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
        raise SystemExit(result.returncode)
# Verify no reserved names and literal selector before any runtime.
module=ast.parse((W/names[1]).read_text(encoding='utf-8'))
for node in ast.walk(module):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str):
        assert 'request' not in [part.strip() for part in node.args[0].value.split(',')]
selector='test_observed_ancestry_budget_scans_past_earlier_candidate_and_retries'
matches=[node for node in module.body if isinstance(node,ast.FunctionDef) and node.name==selector]
assert len(matches)==1
summary.append({'literal_selector':selector,'cases':4,'reserved_request_absent':True})
(E/'STATIC_RESULT.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
assert not git('diff','--cached','--name-only')
h=W/'docs/HANDOFF.md'; original=h.read_bytes(); s=original.decode('utf-8')
old='Static/defaultPG/runtime UNRUN; no full S4/native/phase acceptance.'
assert s.count(old)==1
s=s.replace(old,'Ruff/format2/strict-Mypy2 PASS. Current defaultPG and four runtime controls UNRUN; no full S4/native/phase acceptance.',1)
assert h.read_bytes()==original; h.write_bytes(s.encode('utf-8'))
paths=names+['AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md']
git('diff','--check','--',*paths);git('add','--',*paths);git('commit','-m','Bound original PRIMARY ancestry selection with Writer budget checkpoints')
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
branch=git('branch','--show-current').decode().strip();git('push','origin',branch)
assert git('ls-remote','origin','refs/heads/'+branch).decode().split()[0]==head
(E/'SOURCE_COMMIT.json').write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'head':head,'tree':tree,'branch':branch,'files':{n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in names},'scope':'STATIC_PASS_RUNTIME_UNRUN'},indent=2)+'\n',encoding='utf-8')
print('SOURCE_COMMIT',head,tree,flush=True)
