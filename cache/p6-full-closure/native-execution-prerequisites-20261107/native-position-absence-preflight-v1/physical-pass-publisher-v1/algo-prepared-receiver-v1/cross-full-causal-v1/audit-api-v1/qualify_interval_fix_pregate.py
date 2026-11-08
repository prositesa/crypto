"""Qualify exact clean Source head/current pre-gate; no native dispatch here."""
from pathlib import Path
import subprocess
import os
import hashlib
import json
from datetime import datetime, timezone

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
TOOL=ROOT/'_wf/claude-85437152/pregate.py'
EXPECTED='ecb37b90aced5073879c9e0363824428fd0643e0'
PLANS=['.cache/p5-design/PLAN.md','.cache/brain-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md']

def sha(data): return hashlib.sha256(data).hexdigest()
def git(*args): return subprocess.check_output(['git','-C',str(WT),*args]).decode('utf-8').strip()
def ident():
    return {
        'head':git('rev-parse','HEAD'), 'tree':git('rev-parse','HEAD^{tree}'),
        'index_sha256':sha(git('ls-files','-s').encode()),
        'status':git('status','--porcelain=v1'),
        'merge_base':git('merge-base','origin/main','HEAD'),
        'tool_sha256':sha(TOOL.read_bytes()),
        'plans':{p:sha((ROOT/p).read_bytes()) for p in PLANS},
        'runner_sha256':sha((ROOT/'_wf/claude-85437152/run_with_receipt.py').read_bytes()),
    }

before=ident()
assert before['head']==EXPECTED and not before['status'],before
(Q/'PG_INTERVAL_FIX_BEFORE.json').write_text(json.dumps(before,indent=2)+'\n',encoding='utf-8',newline='\n')
cmd=['C:/Python314/python.exe','-I','-B','-X','utf8',str(TOOL),str(WT)]
result=subprocess.run(cmd,cwd=ROOT,env=dict(os.environ,PYTHONPATH=str(WT/'src')),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
log=result.stdout
(Q/'PG_INTERVAL_FIX.log').write_bytes(log)
after=ident()
same=before==after
clean=same and not after['status'] and after['head']==EXPECTED
text=log.decode('utf-8',errors='replace')
printed=next((l.strip() for l in text.splitlines() if 'run_with_receipt.py' in l),'')
data={
    'utc':datetime.now(timezone.utc).isoformat(),'command':cmd,'before':before,'after':after,
    'exit':result.returncode,'identity':'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' if clean else 'IDENTITY_UNQUALIFIED',
    'log_sha256':sha(log),'printed_affected_command':printed,
    'grade':'STATIC_ONLY_NATIVE_AFTER_UNRUN','prior_tool_refusal':'Earlier c5->de21 launch refusal retained; not native result.'
}
(Q/'PG_INTERVAL_FIX_RECEIPT.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8',newline='\n')
if printed:
    (Q/'PRINTED_ALL_OWNER_INTERVAL_FIX_LEG.txt').write_text(printed+'\n',encoding='utf-8',newline='\n')
print(text[-14000:])
print('CURRENT_PREGATE_RECEIPT',data['identity'],result.returncode)
raise SystemExit(result.returncode if result.returncode else (0 if clean and printed else 1))
