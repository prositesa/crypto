from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/ancestry-budget-v1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-observed-selector-budget-v1'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
raw=io(B/'current-pregate/RESULT.json').read_bytes(); pg=json.loads(raw)
assert pg['head']=='b47057fb7c2373c6f14de2633558b43cb6b96d76' and pg['exit']==0
assert pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['git_metadata_count']==2584 and pg['physical_included_count']==2583
selector=['tests/unit/store/test_paper_primary_effect_index.py::test_observed_ancestry_budget_scans_past_earlier_candidate_and_retries']
with io(B/'SELECTORS.json').open('x',encoding='utf-8',newline='\n') as f: json.dump(selector,f,indent=2);f.write('\n')
stamp=datetime.now(timezone.utc).isoformat()
release={'utc':stamp,'head':pg['head'],'tree':pg['tree'],'pregate_result_sha256':hashlib.sha256(raw).hexdigest(),'scope':'FOUR_NEW_CAUSAL_CONTROLS_LINUX_A_DIAGNOSTIC_ONLY','receipt_sha256':'845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db','caller_sha256':'c50fae5415ba25ca38d6413ff3de7d04f50d4415c46e47a238fb89d5faac71be','selector':selector,'runtime':'UNRUN','native_maintenance':'No overlap or changed native identity; original image join pending'}
(E/'RELEASE.json').write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
(E/'NORMAL_SYNC_RESULT.json').write_text(json.dumps({'utc_recorded':stamp,'actual_exec_chunk':'429706','session':84843,'exit':1,'result':'LOCK_HELD','override':False,'code_push':'VERIFIED','cache_mirror':'UNCONFIRMED'},indent=2)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
h=R/'docs/HANDOFF.md';old=h.read_bytes();s=old.decode('utf-8').replace('\r\n','\n')
lines=[line for line in s.splitlines() if not (line.startswith('ANSWER ') and 'SoleRoot continues SAME PRIMARY PR181 with R6 section7 _primary_observed_saved ancestry scan budget' in line)]
s='\n'.join(lines)+'\n';anchor='## Now (current entries only)\n';assert s.count(anchor)==1
note=f'ANSWER {stamp} TO ROOT: PRIMARYb47057fb7 ancestry selector/source statics PASS and current original defaultPG GREEN0/{len(pg["actual_affected_paths"])}/CLEAN2584metadata2583public, result{release["pregate_result_sha256"]}. RELEASE exactly four new PUBLIC-history/MODEL-selector causal controls Linux A through unchanged845/c50, frozen source; no previous pass replay or native maintenance overlap. Product complete uniqueness scan unchanged except original Writer budget per revision. Normal sync84843 TERMINAL1 LOCK_HELD, no override or cache-mirror-success claim; source push/PR181 head verified. Full S4/R6/native/phase acceptance OPEN.'
s=s.replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| P5 native PAPER PRIMARY effect receiver/completion |';rows=[line for line in s.splitlines() if line.startswith(prefix)];assert len(rows)==1
s=s.replace(rows[0],prefix+' SoleRoot01a187fc / win-naji; Draft PR181 | b470 ancestry selector originalPG GREEN; four new causal controls RELEASED/UNRUN. Replay3+prior1 and history1/native21/H5 retained. | Other S4 loops/census/cost/ARM and R6 producers/default/integrated acceptance OPEN. |',1)
assert not git('diff','--cached','--name-only');assert h.read_bytes()==old;h.write_bytes(s.encode('utf-8'))
git('diff','--check','--','docs/HANDOFF.md');git('add','--','docs/HANDOFF.md');git('commit','-m','Release current ancestry selector controls after original pre-gate')
head=git('rev-parse','HEAD').decode().strip();git('push','origin','main');assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
print('RELEASE',head,release['pregate_result_sha256'],len(pg['actual_affected_paths']),flush=True)
