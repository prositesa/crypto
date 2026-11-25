"""Continue one authorized normal sync; only an actual LOCK_HELD is retried."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
OUT=C/'.cache/integration/p5-continuity-20261124/sync-lock-auto-continue-20261125'
OUT.mkdir(exist_ok=False)
command=[sys.executable,'-I','-X','utf8',str(R/'scripts/sync_state.py'),'sync']
plan={'command':command,'goal':'Complete one already-authorized normal sync','decision':'SYNC-LOCK-AUTO-CONTINUE-20261125','source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'retry_only':'actual normal-command LOCK_HELD','maximum_attempts':20,'retry_pause_s':30,'lock_override':False,'deployment':False}
(OUT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
def save(state,attempt,**extra):
    value={'utc':datetime.now(timezone.utc).isoformat(),'state':state,'attempt':attempt,**extra}
    (OUT/'progress.json').write_text(json.dumps(value,indent=2)+'\n')
    print(json.dumps(value),flush=True)
for attempt in range(1,21):
    save('RUNNING_OFFICIAL_SYNC',attempt)
    result=subprocess.run(command,cwd=R,capture_output=True,check=False)
    stem=f'attempt-{attempt:02d}'
    (OUT/(stem+'.stdout.txt')).write_bytes(result.stdout)
    (OUT/(stem+'.stderr.txt')).write_bytes(result.stderr)
    (OUT/(stem+'.json')).write_text(json.dumps({'exit':result.returncode,'command':command},indent=2)+'\n')
    if result.returncode==0:
        save('COMPLETE',attempt,exit=0,report='Original stdout/stderr retained, including any refused deletion/drift; no broader cleanliness inferred')
        raise SystemExit(0)
    output=(result.stdout+result.stderr).decode('utf-8',errors='replace')
    lines=[line.strip() for line in output.splitlines() if line.strip()]
    busy=len(lines)==1 and lines[0].startswith('sync: the sync lock is held (')
    if not busy:
        save('NEEDS_ANALYSIS_NONLOCK_FAILURE',attempt,exit=result.returncode)
        raise SystemExit(result.returncode)
    save('WAITING_LOCK_RETRY',attempt,exit=result.returncode)
    if attempt<20:
        time.sleep(30)
save('BOUNDED_WINDOW_ENDED_STILL_PENDING',20,exit=1)
raise SystemExit(1)
