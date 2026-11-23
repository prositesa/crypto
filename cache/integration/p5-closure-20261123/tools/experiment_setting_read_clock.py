"""Diagnostic only: capture SYSTEM funding/operation clock after the awaited venue load."""
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
workspace = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
working = workspace/'.cache/p5-diag-setting-age'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS':'0'}
def git(*args, cwd=repo):
    return subprocess.run(['git','-C',str(cwd),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert not git('status','--porcelain',cwd=working)
venue = working/'src/trader/adapters/paper/venue.py'
old = venue.read_text(encoding='utf-8')
new = old.replace('                if native is not None:\n                    methods["capture_economic_clock"](native, self, clock)\n','',1)
needle = '                before, plan = await self._local_plan(clock)\n'
assert new.count(needle)==1
new = new.replace(needle, needle + '                clock = self._local_clock(deadline_ns)\n                plan = self._plan(before, clock)\n                if native is not None:\n                    methods["capture_economic_clock"](native, self, clock)\n',1)
ast.parse(new)
venue.write_text(new,encoding='utf-8',newline='')
source = working/'src/trader/sys/service/paper_financial_source.py'
old = source.read_text(encoding='utf-8')
needle = '        origin.funding.validate(cut, max_age_ns=origin.max_age_ns)\n        return PaperOperationClock(cut.utc_ns, cut.mono_ns)\n'
assert old.count(needle)==1
new = old.replace(needle,'        cut = origin.funding.capture(max_age_ns=origin.max_age_ns)\n        origin.funding.validate(cut, max_age_ns=origin.max_age_ns)\n        operation.phase.funding = cut\n        return PaperOperationClock(cut.utc_ns, cut.mono_ns)\n',1)
ast.parse(new)
source.write_text(new,encoding='utf-8',newline='')
git('add','--','src/trader/adapters/paper/venue.py','src/trader/sys/service/paper_financial_source.py',cwd=working)
git('commit','-m','DIAGNOSTIC NEVER MERGE: recapture SYSTEM clock at actual synchronous market read',cwd=working)
head=git('rev-parse','HEAD',cwd=working)
git('push','origin','codex/p5-diag-setting-age-20261123',cwd=working)
frozen=workspace/f'.cache/p5-diag-setting-frozen-{head[:8]}'
git('worktree','add','--detach',str(frozen),head)
label='DIAG-P5-READCLOCK-20261123-B'
selector='tests/unit/service/test_native_paper_system_journal.py::test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history[none]'
metadata={'utc':datetime.now(timezone.utc).isoformat(),'head':head,'label':label,'frozen':str(frozen),'selector':selector,'scope':'DIAGNOSTIC_NOT_QUALIFYING','changed_input':'re-capture actual funding and venue operation clock after awaited load, same age/period/deadline limits'}
(repo/'.cache/integration/p5-closure-20261123/read-clock-experiment.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
print(json.dumps(metadata),flush=True)
raise SystemExit(subprocess.run([sys.executable,'-I',str(repo/'_wf/claude-85437152/run_with_receipt.py'),str(frozen),label,'--diagnostic','pytest','--leg','B','--label',label,'--','--capture=tee-sys',selector],cwd=repo,env=env).returncode)
