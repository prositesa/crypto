"""Record the user's full P5 takeover and disjoint source leases before writing code."""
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
git('fetch', '-q', 'origin', 'main', 'claude/p5-path-merge')
git('merge', '--ff-only', 'origin/main')
handoff = repo / 'docs/HANDOFF.md'
answers = repo / 'docs/spec/readme-answers.md'
before = handoff.read_bytes()
answer_before = answers.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
marker = 'P5-FULL-CLOSURE-SOLE-CODEX-20261123'
assert marker not in before.decode('utf-8')
entry = (
    f'- **ROOT CODEX {stamp} / {marker} (session 01a20925-03a8-7cf0-80ee-4278bf24faab, win-naji): '
    'PHASE 5 FULL CLOSURE OWNED, NO CLAUDE DEPENDENCY.** '
    'User explicitly directs Codex to continue until Phase5 is genuinely complete, Phase5 only, and says '
    'Claude is stopping and nothing may depend on him. This current continuation controls this goal over '
    'the old Codex 98% handover; measured usage 98% is recorded, not used to abandon the authorized work. '
    'No phase6 feature work, LIVE, paid/provider calls, credential entry or RouterOS act is authorized. '
    'All unfinished P5 source/acceptance/integration/release/deployment work and the current native diagnostic '
    'are now owned by Root; no wait for Claude ACK or inbox. SOLO coordination exception applies; unread '
    'inbox state preserved. Continue SAME claude/p5-path-merge 6c383c937c, retaining all source and receipts. '
    'Native NATIVE-SEL51B-6c383c93-B is actually running (wrapper/runner/SSH PIDs observed '
    '511700/746628/359944), frozen .claude/worktrees/fz-claude/nat51-6c383c93; Root monitors it, '
    'does not edit/stop it or start a duplicate. Original NATIVE-SEL51 exit2 remains UNRUN evidence. '
    'Root source lease: NOT_SENT/freshness path in execution/engine.py, execution/settings_writes.py, '
    'adapters/paper/venue.py, sys/service/paper_settings.py, paper_order_records.py, paper_plans.py, '
    'store/repos/paper.py and the native order-records/market-refresh/system-journal fixtures. '
    'Parallel writing leases on separate branches: CORE helper owns remaining S08 SELF_TAMPER removal '
    'in risk/native_paper.py and risk/paper_protection.py with its disjoint tests, excluding Root-owned '
    'test_native_paper_order_records.py; INPUTS helper owns S13 paper_inputs.py, paper_profiles.py, '
    'operating_reader.py and tests test_native_paper_inputs.py, test_paper_profiles.py, '
    'test_native_operating_composition.py. Core does NOT own those input tests or S09 engine/prepared files. '
    'Both use the existing inventory plan and sentence-level supersede table; REAL safety remains. '
    'No source agent edits shared HANDOFF/decisions/ledger/MANIFEST or another lease; Root integrates and gates. '
    'Each branch starts at the preserved P5 head; diagnostic cause measurements are NOT qualification. '
    'Before qualifying any repair/carrier, integrate current main and required accepted prerequisites, '
    'resolve all measured conflicts and freeze that exact candidate. Earlier merge-tree measured 22 '
    'conflicting paths across rules/reports, runner, runtime/composition and tests, so no blind ours/theirs. '
    'Known path evidence reused: native start/order TX1/TX2/restart/recovery 8 passed on 6c383c937c; '
    'PR213 focused x86 2184 passed + native-only skip and native2185 passed on 379d2f3a53. '
    'All 18 P5 exit cells remain OPEN until actual evidence, component obligations, whole x86/router '
    'gates, mutation/hardening, integrated review, verified merges and required official release/deploy '
    'are joined. NEXT: measure one NOT_SENT cause, implement its fix, merge disjoint simplifications, '
    'then complete every remaining P5 obligation in its actual dependency order.\n\n'
)
idx = next(i for i, line in enumerate(lines) if line.startswith('## NOW'))
lines.insert(idx + 2, entry)
for i, line in enumerate(lines):
    if line.startswith('- **CLAIM CLAUDE') and 'NATIVE-SEL51B' in line:
        lines[i] = ('- **ROOT TAKEOVER / P5 native baseline NATIVE-SEL51B-6c383c93-B:** inherited from '
                    'stopped Claude under the user instruction; actual run active since 18:08 UTC, '
                    'frozen .claude/worktrees/fz-claude/nat51-6c383c93 at 6c383c937c. No old-label queue '
                    'dependency remains; Root consumes the canonical terminal receipt and preserves/cleans '
                    'logs only after terminal. No duplicate or dependence on further Claude work.\n')
    if line.startswith('| P5 path line closure ('):
        cols = line.split('|')
        cols[2] = ' Root Codex session01a20925 / win-naji; sole P5 coordinator under explicit user continuation '
        cols[3] = ' ACTIVE on claude/p5-path-merge 6c383c937c: measure/fix NOT_SENT, freshness, remaining waveB, all 18 exits and final train; disjoint CORE/INPUTS leases in Now. '
        lines[i] = '|'.join(cols)
text = ''.join(lines)
header = '|---|---|---|'
assert text.count(header) == 1
rows = (
    '\n| P5 native 51-path baseline | Root Codex01a20925 / win-naji | Inherited actual running '
    'NATIVE-SEL51B-6c383c93-B at frozen6c383c937c; monitor, preserve result, archive/clean after terminal. |'
    '\n| P5 remaining S08 native-core simplification | Root CORE helper / Codex01a20925 / win-naji | '
    'CLAIMED on codex/p5-waveb-core-20261123; native_paper.py + paper_protection.py and disjoint tests; '
    'no Root order-records fixture or INPUTS/S09 files. |'
    '\n| P5 remaining S13 input/profile simplification | Root INPUTS helper / Codex01a20925 / win-naji | '
    'CLAIMED on codex/p5-waveb-inputs-20261123; paper_inputs/profiles/operating_reader plus 3 owned tests. |'
)
text = text.replace(header, header + rows, 1)
decision = (
    '\n\n## P5-FULL-CLOSURE-SOLE-CODEX-20261123\n\n'
    'User 2026-11-23: «مرحلة ٥ بس», then «ابدا ولاتوقف لين تتقفل وتنغلق مرحله ٥ كامله», '
    'then «كلاودي بيوقف الحين لاتعامد عليه بشي». Codex owns the complete Phase5 continuation '
    'without relying on further Claude work or returning routine tasks to him. Continue the SAME '
    'unfinished branches, preserve and monitor already-running jobs, reuse valid checks, and finish '
    'all genuine Phase5 acceptance/integration/release/deployment obligations. This latest explicit '
    'continuation takes precedence over the earlier Codex98 handover for this goal; actual service '
    'limits still apply. Scope remains Phase5 only. Existing safety, file leases, measured fixes, '
    'source receipts, current-main-before-qualification, ONE FINAL TRAIN, independent integrated '
    'review, verified merges and official deployment rules remain. LIVE, paid/provider calls, '
    'credential entry and RouterOS user-only acts are not authorized.\n'
)
assert handoff.read_bytes() == before and answers.read_bytes() == answer_before
with handoff.open('w', encoding='utf-8', newline='') as stream:
    stream.write(text)
with answers.open('w', encoding='utf-8', newline='') as stream:
    stream.write(answer_before.decode('utf-8') + decision)
git('add', '--', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md')
git('commit', '-m', 'docs: Codex owns full Phase5 closure with disjoint source leases and no Claude dependency')
git('push', 'origin', 'main')
base = git('rev-parse', 'refs/heads/claude/p5-path-merge')
assert base == '6c383c937c7d219758e26dc366b321e98d1fe1ef'
assert not git('status', '--porcelain', cwd=workspace)
git('switch', 'claude/p5-path-merge', cwd=workspace)
workers = {}
for name in ('core', 'inputs'):
    branch = f'codex/p5-waveb-{name}-20261123'
    path = workspace / f'.cache/p5-workers/{name}'
    assert not path.exists()
    git('worktree', 'add', '-b', branch, str(path), base)
    workers[name] = {'branch': branch, 'path': str(path), 'base': base}
out = repo / '.cache/integration/p5-closure-20261123'
out.mkdir(parents=True, exist_ok=True)
(out / 'ownership.json').write_text(json.dumps({'utc': stamp, 'workers': workers,
    'root_branch': 'claude/p5-path-merge', 'root_workspace': str(workspace),
    'native_inherited_label': 'NATIVE-SEL51B-6c383c93-B'}, indent=2), encoding='utf-8')
print(git('log', '-1', '--format=%h %s'))
print(json.dumps(workers, indent=2))
