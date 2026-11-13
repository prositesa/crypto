from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-observed-selector-budget-v1'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args], cwd=root, env=env, check=True, capture_output=True).stdout
assert git(W, 'rev-parse', 'HEAD').decode().strip() == 'f6fc4843a3500e7d1b7a107a7e97a7a38d26e140'
assert not git(W, 'status', '--porcelain')
assert not E.exists()
E.mkdir()
plan = R / '.cache/claude-85437152/p5-primary-receiver/STAGE2_DESIGN_R6.md'
stamp = datetime.now(timezone.utc).isoformat()
evidence = {'utc':stamp, 'owner':'SoleRoot01a187fc / win-naji', 'branch':'claude/p5-primary-receiver', 'base':git(W,'rev-parse','HEAD').decode().strip(), 'design_sha256':hashlib.sha256(plan.read_bytes()).hexdigest(), 'scope':'R6 section7 original _primary_observed_saved per-revision read-budget check; no new authority, first-match shortcut or modified uniqueness semantics', 'controls':'Actual Writer/SystemClock and audited PUBLIC transition DATA; deterministic cut after first candidate and unchanged retry. No native economic/READY claim.', 'still_open':['Other S4 enumerators/census/cost','R6 producers/default','Whole phase gates/review/merges/deployment/acceptance']}
(E / 'CLAIM.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
note = f'ANSWER {stamp} TO ROOT: SoleRoot continues SAME PRIMARY PR181 with R6 section7 _primary_observed_saved ancestry scan budget. Original revision comprehension has no Writer checkpoint; replace only with equivalent full uniqueness scan and per-revision check, preserve every match/refusal. Qualify causal interruption after an earlier candidate and retry using actual Writer/SystemClock/audited PUBLIC DATA, no financial/READY claim. Design SHA{evidence["design_sha256"]}; evidence r6-observed-selector-budget-v1. Remaining S4/R6/full acceptance OPEN.'
for root in (W,R):
    h=root/'docs/HANDOFF.md'; raw=h.read_bytes(); text=raw.decode('utf-8').replace('\r\n','\n')
    anchor='## Now (current entries only)\n'; assert text.count(anchor)==1
    text=text.replace(anchor,anchor+'\n'+note+'\n',1)
    prefix='| P5 native PAPER PRIMARY effect receiver/completion |'
    rows=[line for line in text.splitlines() if line.startswith(prefix)]; assert len(rows)<=1
    if rows:
        text=text.replace(rows[0],prefix+' SoleRoot01a187fc / win-naji; PR181 | Current RAM replay controls3PASS plus exact prior1 reuse; ancestry selector budget IN PROGRESS. | No whole S4/R6/ARM/phase acceptance; other loops/census/cost/producers/default remain. |',1)
    assert not git(root,'diff','--cached','--name-only')
    assert h.read_bytes()==raw; h.write_bytes(text.encode('utf-8'))
    git(root,'diff','--check','--','docs/HANDOFF.md'); git(root,'add','--','docs/HANDOFF.md')
    git(root,'commit','-m','Claim original PRIMARY ancestry selector budget continuation')
    branch=git(root,'branch','--show-current').decode().strip(); head=git(root,'rev-parse','HEAD').decode().strip()
    git(root,'push','origin',branch)
    assert git(root,'ls-remote','origin','refs/heads/'+branch).decode().split()[0]==head
    print(branch,head,flush=True)
