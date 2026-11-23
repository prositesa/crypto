from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

repo=Path('C:/Users/NSDAA/CRYPTO')
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert not git('status','--porcelain')
git('fetch','-q','origin','main','codex/p5-waveb-inputs-20261123')
git('merge','--ff-only','origin/main')
assert git('rev-parse','origin/codex/p5-waveb-inputs-20261123')=='a5a58a151283907539fc234f162e39ded5954857'
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode('utf-8').splitlines(keepends=True)
idx=next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines[idx]=lines[idx].rstrip('\r\n') + (
    f' UPDATE {stamp}: INPUTS S14 delivered/pushed a5a58a1512 (317 additions/5769 deletions,16 files), '
    'static preparation GREEN and all S14 leases released; runtime UNRUN. Same helper now claims S10 '
    'source service/paper_order_records.py, paper_plans.py, paper_protection_records.py, paper_protection_source.py, '
    'paper_entry.py, paper_entry_publication.py and paper_settings.py, plus S10-only edits to already-owned '
    'native_paper_plans and native_paper_system_settings tests. Root releases those source paths; Root retains '
    'all order_records/system_journal/market_refresh tests and funding/venue/execution fixes. CORE owns risk '
    'prepared/native code; STORE owns store/recovery. No helper shared docs/ledger edits or runtime runs. '
    'Current real setting clock experiment READCLOCK runs frozen6e99d5569b diagnostically; original limits '
    'and physical source remain unchanged outside that isolated experiment.\n')
for i,line in enumerate(lines):
    if line.startswith('| P5 S13/S14 input and service bridge simplification |'):
        lines[i]='| P5 S10/S13/S14 service cleanup | Root INPUTS helper / Codex01a20925 / win-naji | S13 delivered2262260e51 and S14 delivereda5a58a1512; S10 now claimed on same branch, Root retains order-records/system-journal/market-refresh tests. Runtime unrun. |\n'
assert path.read_bytes()==before
with path.open('w',encoding='utf-8',newline='') as output: output.write(''.join(lines))
git('add','--','docs/HANDOFF.md')
git('commit','-m','docs: record S14 delivery and claim disjoint S10 service cleanup')
git('push','origin','main')
data=json.loads((repo/'.cache/claude-85437152/simplify/inventory-plan-wf_6afc22ae.json').read_text(encoding='utf-8'))
section=next(s for s in data['plan']['slices'] if 'S10' in s['id'])
(repo/'.cache/integration/p5-closure-20261123/S10.json').write_text(json.dumps(section,indent=2),encoding='utf-8')
print(git('log','-1','--format=%h %s'))
print(json.dumps({k:section[k] for k in ('id','files','depends_on')},ensure_ascii=False))
