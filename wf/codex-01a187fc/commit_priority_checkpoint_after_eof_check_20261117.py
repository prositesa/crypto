from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
p=W/'docs/spec/readme-answers.md';b=p.read_bytes();q=TA/'READMEA_W_BEFORE_EOF_NORMALIZATION_20261117.bin';assert not q.exists();q.write_bytes(b);p.write_bytes(b.rstrip(b'\r\n')+b'\n')
files=['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/readme-answers.md']
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*files],cwd=W,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: prioritize the full PAPER path and three-container integration','--',*files],cwd=W,env=env,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip();names=['P5_DEFAULT_BOOTSTRAP_FULL_PATH3_CACHE_LEASE_20261117.json','P5_CANDLE_RAISE_BRANCH_OBSERVER_TEST1_CACHE_ADDENDUM_20261117.json'];pins={n:sha((TA/n).read_bytes()) for n in names}
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':datetime.now(timezone.utc).isoformat(),'action':'userpause7to20actualidle_threeSSHonline_PR206_fullpathB3_branchdiagclaims_A4actualRED102checkpoint','source_head':head,'claims':pins,'prior_precommit_failure':'diff-check newblankatEOF; originalbytespreserved; no dependentcommit/push ran; fixedEOFonly','canonical_main_unmodified_publicationhold':True,'phase5':'OPEN'})+'\n')
print(json.dumps({'head':head,'claims':pins},sort_keys=True),flush=True)
