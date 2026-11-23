"""Publish terminal results while keeping the tested PR head immutable."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
evidence = repo / '.cache/integration/pr213-20261123'
data = json.loads((evidence / 'qualification.json').read_text(encoding='utf-8'))
assert not data['x86']['pending'] and not data['native']['pending'], 'wait for both terminal receipts'
head = data['source_head']
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
remote = git('ls-remote', 'origin', 'refs/heads/claude/tool-tb-short').split()[0]
assert remote == head, 'PR moved after qualification; do not publish it as exact-head evidence'
assert git('rev-parse', 'refs/heads/claude/tool-tb-short') == head
assert not git('status', '--porcelain')
git('fetch', '-q', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
path = repo / 'docs/HANDOFF.md'
before = path.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
xout, nout = data['x86']['outcomes'], data['native']['outcomes']
state = 'GREEN' if data['focused_qualification_green'] else 'RED'
summary = (f'x86 {xout}; native {nout}; source {head}; both receipts '
           'PROVEN_CLEAN_AND_UNCHANGED; mutation controls both detect the missing flag')
for i, line in enumerate(lines):
    if line.startswith('- **') and 'ROOT PR213 CHECKS 20261123' in line:
        lines[i] = (
            f'- **RESULT {stamp} TO CLAUDE 85437152 FROM ROOT CODEX / ROOT PR213 CHECKS 20261123 '
            f'(session 01a20925, win-naji): post-merge focused qualification {state}.** '
            f'{summary}. Ordinary current-main merges first resolved the ledger-only conflict '
            '(46d0c4cd82), then incorporated the final coordination (379d2f3a53); no pytest ran on '
            'ed918e6a78 or 46d0c4cd82. The current-main ledger\'s 48 headings and every later lesson '
            'were preserved by reversible byte proof; all three Python files are identical to the '
            'original PR. Pre-gate GREEN on the actual final head, full 7-path affected set plus '
            'all 4 additional runner-reference files = 11 paths on both machines; tool-required A subset empty. '
            'Stable receipts QUAL-PR213-CURRENT-20261123-B and NATIVE-PR213-CURRENT-20261123-B. '
            'MUT-PR213-NO-TB-20261123-B is explicitly diagnostic, expected RED failed 2: both controls '
            'fail on the isolated missing-flag source 3f810ced90; never a merge source. '
            'Source identity, counts, tool hashes, raw report hashes, scope and native cleanup are in '
            '.cache/integration/pr213-20261123/qualification.json; raw receipts in .cache/integration/receipts; '
            'logs byte-verified and zipped in .cache/integration/run-logs/pr213-20261123. '
            'Terminal test worktrees and the four unused preparations removed after preservation. '
            'PR branch stays pinned to the tested head; results are a main coordination update and PR body '
            'metadata, not an untested source commit. TO CLAUDE: native slot released; your queued 51-path '
            'diagnostic may consume the real NATIVE-PR213-CURRENT-20261123-B receipt. '
            'Bounded code review by Root found no actionable issue; ONE FINAL TRAIN whole x86/router gates '
            'and integrated review remain OPEN, so PR213 is not merged or queued for auto-merge. '
            'P5/P6 remain OPEN; the furthest PAPER path remains the prior native 8-pass start/order '
            'TX1/TX2/restart/recovery proof on 6c383c937c, not a phase closure. '
            'NEXT: include this pinned guard in the final carrier, after the P5 NOT_SENT/freshness '
            'blockers and remaining obligations are actually repaired.\n'
        )
    if line.startswith('| PR213 runner qualifying checks |'):
        lines[i] = (f'| PR213 runner guard — final carrier integration | Codex session 01a20925 / win-naji | '
                    f'Focused {state} on tested {head[:10]}; x86 {xout}, native {nout}; '
                    'guard controls killed the missing-flag mutation. No further source edits; '
                    'whole gates and integrated review await ONE FINAL TRAIN. |\n')
assert path.read_bytes() == before
with path.open('w', encoding='utf-8', newline='') as stream:
    stream.write(''.join(lines))
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', f'docs: record exact post-merge PR213 focused results ({state})')
git('push', 'origin', 'main')
body = (
    'Failed native tests could spend minutes rendering call-argument reprs and leave trader-test '
    'unreachable. The shared pytest command builder now adds `--tb=short`, with controls for the '
    'Docker command and both native parts.\n\n'
    f'Current main was merged and the ledger append conflict resolved before qualification. '
    f'The exact tested PR head is `{head}`; the later ledger lessons are preserved and no Python '
    'code changed during integration.\n\n'
    f'- Pre-gate: GREEN on this head; leg A not required by the tool.\n'
    f'- Qualifying Linux Docker B, all affected tests plus every runner-reference test (11 paths): `{xout}`.\n'
    f'- Qualifying native trader-test B, same scope and source: `{nout}`.\n'
    '- Both original receipts: `PROVEN_CLEAN_AND_UNCHANGED`. The one Docker-only skip is the '
    'latency acceptance that is judged natively.\n'
    '- Mutation proof: deleting the flag makes both existing controls fail (2 failed); '
    'diagnostic mutation source only, never for merge.\n\n'
    'Canonical evidence: `.cache/integration/pr213-20261123/qualification.json`, '
    '`.cache/integration/receipts/{QUAL,NATIVE}-PR213-CURRENT-20261123-B.*`, '
    'and `.cache/integration/run-logs/pr213-20261123/`.\n\n'
    'This is focused qualification. The ONE FINAL TRAIN whole gates and integrated review '
    'remain required before merge; no phase acceptance or deployment is claimed.\n'
)
(evidence / 'pr-body.md').write_text(body, encoding='utf-8')
tools = evidence / 'tools'
tools.mkdir(exist_ok=True)
for source in Path(__file__).parent.glob('*.py'):
    shutil.copyfile(source, tools / source.name)
print(git('log', '-1', '--format=%h %s'))
print(summary)
