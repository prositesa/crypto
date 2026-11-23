from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
workspace = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, cwd=repo):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain')
git('fetch', '-q', 'origin', 'main', 'codex/p5-waveb-core-20261123')
git('merge', '--ff-only', 'origin/main')
assert git('rev-parse', 'origin/codex/p5-waveb-core-20261123') == 'c4f83c7a5adfa671351d35ab622e39b2248740e2'
path = repo / 'docs/HANDOFF.md'
before = path.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
idx = next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines[idx] = lines[idx].rstrip('\r\n') + (
    f' UPDATE {stamp}: S08 CORE delivered/pushed c4f83c7a5a (539 additions/3479 deletions in nine paths), '
    'static preparation GREEN, runtime UNRUN. CORE now claims S09 on the SAME branch: risk/paper_prepared.py, '
    'risk/engine.py, risk/__init__.py and native_paper operating declaration bridge/EOF; exclude S14-owned '
    'store/runtime.py and service/paper_runtime.py. May ordinary-merge delivered S13 2262260e51 first; '
    'S13 input test may then be edited by CORE for S09-only consumers, no S14 tests. '
    'Root releases store/repos/paper.py to new STORE helper for S11: store/repos/paper.py, paper_risk.py, '
    'paper_protection.py, risk_publication.py, order_machine.py, configuration.py and service/paper_recovery.py; '
    'tests/store/test_native_paper_flat_root.py, test_paper_primary_effect_completion_v2_full.py, '
    'test_paper_primary_effect_index.py and service operating_recovery/initial_port_custody/nonflat_recovery tests. '
    'Exclude Root system_journal/order_records/market_refresh, CORE protection test and INPUTS query_lifecycle. '
    'Root handles remaining callers/tests after deliveries. Native execution tuple/Work operating methods '
    'remain real lifetime contracts; delete canceled code/issuer authentication only. '
    'Diagnostics D2/D3 prove pre-task funding pair age4706-4713ms exceeds configured4000ms, all other predicates true. '
    'LIVESETTING causal experiment resumes real loopback peer: funding refusal clears but market then rejects a '
    'newer publication against an older operation-clock cut (top/contract receipt > captured mono). RED1, '
    'identity proven, not qualification. No TTL change. Next measure clock capture/read ordering before fixing.\n')
for i,line in enumerate(lines):
    if line.startswith('| P5 remaining S08 native-core simplification |'):
        lines[i] = '| P5 S08/S09 native core and prepared cleanup | Root CORE helper / Codex01a20925 / win-naji | S08 delivered c4f83c7a5a; S09 newly claimed, excluding S14 store/runtime and service/paper_runtime. Static only, runtime pending. |\n'
header = '|---|---|---|'
text = ''.join(lines)
assert text.count(header) == 1
text = text.replace(header, header + '\n| P5 S11 Store and recovery cleanup | Root STORE helper / Codex01a20925 / win-naji | Newly claimed disjoint seven source paths and six test families in Now; base c4f83c7a5a. No runtime runs by helper. |', 1)
assert path.read_bytes() == before
with path.open('w', encoding='utf-8', newline='') as output:
    output.write(text)
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: record measured funding and clock failures and claim S09 S11 cleanup')
git('push', 'origin', 'main')
data = json.loads((repo/'.cache/claude-85437152/simplify/inventory-plan-wf_6afc22ae.json').read_text(encoding='utf-8'))
evidence = repo/'.cache/integration/p5-closure-20261123'
for name in ('S09','S11'):
    section = next(s for s in data['plan']['slices'] if name in s['id'])
    (evidence/f'{name}.json').write_text(json.dumps(section, indent=2),encoding='utf-8')
    print(name, json.dumps(section, ensure_ascii=False))
store = workspace/'.cache/p5-workers/store'
assert not store.exists()
git('worktree','add','-b','codex/p5-waveb-store-20261123',str(store),'c4f83c7a5adfa671351d35ab622e39b2248740e2')
ownership = json.loads((evidence/'ownership.json').read_text(encoding='utf-8'))
ownership['workers']['store'] = {'branch':'codex/p5-waveb-store-20261123','path':str(store),'base':'c4f83c7a5adfa671351d35ab622e39b2248740e2'}
(evidence/'ownership.json').write_text(json.dumps(ownership,indent=2),encoding='utf-8')
print(git('log','-1','--format=%h %s'))
