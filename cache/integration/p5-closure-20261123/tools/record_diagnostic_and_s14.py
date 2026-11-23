from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert not git('status', '--porcelain')
git('fetch', '-q', 'origin', 'main', 'codex/p5-waveb-inputs-20261123')
git('merge', '--ff-only', 'origin/main')
assert git('rev-parse', 'origin/codex/p5-waveb-inputs-20261123') == '2262260e514f40cf71ce47c1ee22afd313636b39'
path = repo / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines(keepends=True)
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
idx = next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
lines[idx] = lines[idx].rstrip('\r\n') + (
    ' UPDATE ' + stamp + ': S13 delivered/pushed 2262260e51 (204 additions/2953 deletions in six leased files), '
    'AST/Ruff/format/diff-check preparation GREEN, runtime UNRUN-PENDING-LINUX. INPUTS helper now owns '
    'S14 bridge/service cleanup on the SAME branch: paper_service.py, execution_bootstrap.py, '
    'paper_runtime.py, store/runtime.py, ctl/paper_clock_binding.py, clock_service.py, market_real_wiring.py, '
    'service/paper_clock.py and runtime_inputs.py; tests native_paper_service, default_paper_full_path, '
    'default_paper_bootstrap, native_paper_market_clock, native_paper_plans, native_paper_system_settings '
    '(worker cases), native_paper_query_lifecycle (boot-role case). test_paper_runtime.py remains CORE-owned. '
    'Root does not edit these new leases until delivery. Coordinator decision P5-COMPAT-CLEANUP-20261123: '
    'temporary compatibility may retain only real callable/data shape; no code/globals/issued-authentication '
    'checks. Weak collections remain only for actual resource close/consume/cancellation, not proof of minting. '
    'Root handles S11 Store consumer cleanup; S09 follows CORE release. '
    'DIAG-P5-SETTING-20261123-B at af8f9acc16 (one real leverage case) terminal RED 1 failed/0 passed, '
    'PROVEN_CLEAN_AND_UNCHANGED, diagnostic only; logs archived and frozen worktree removed. '
    'Actual measured SystemReport is RECORDED with INDETERMINATE, then consumer SettingsVerdict.NOT_SENT '
    '(LIMIT_LEVERAGE). Correct the earlier inference: SettingsVerdict.NOT_SENT forbids the ENTRY and does '
    'not prove SYSTEM never handed off. No market diagnostic was reached in that run; no absence inference. '
    'NEXT measurement DIAG-P5-SETTING-EXC-20261123-B at f08d1ee0e9 logs the actual exception caught by '
    'dispatch as unclassified_write_failure, preserving the original outcome semantics. No guessed fix.\n'
)
for i,line in enumerate(lines):
    if line.startswith('| P5 remaining S13 input/profile simplification |'):
        lines[i] = ('| P5 S13/S14 input and service bridge simplification | Root INPUTS helper / Codex01a20925 / win-naji | '
                    'S13 delivered2262260e51, static preparation GREEN/runtime unrun; S14 service/bridge consumers '
                    'now claimed on same branch, excluding CORE test_paper_runtime.py. See current Now leases. |\n')
assert path.read_bytes() == original
with path.open('w',encoding='utf-8',newline='') as output:
    output.write(''.join(lines))
git('add','--','docs/HANDOFF.md')
git('commit','-m','docs: record measured SYSTEM outcome and claim S14 continuation after S13 delivery')
git('push','origin','main')
d=json.loads((repo/'.cache/claude-85437152/simplify/inventory-plan-wf_6afc22ae.json').read_text(encoding='utf-8'))
(repo/'.cache/integration/p5-closure-20261123/S14.json').write_text(json.dumps(next(s for s in d['plan']['slices'] if 'S14' in s['id']),indent=2),encoding='utf-8')
print(git('log','-1','--format=%h %s'))
