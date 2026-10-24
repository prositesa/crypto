from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
h4 = root / '.cache/continuation-20261024/h4-execution'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((h4 / 'acceptance/first302.json').read_bytes()) == '1ca34125920b6f9c2963dbd7a84cd387c2234ef19ce9435f34cc38f7a65ac049'
assert sha((h4 / 'obligations/current-inventory.json').read_bytes()) == 'eb95d8d9421664d11f059eadc19b7da3f0aa849aff5180918d50a2dec6417f83'
states = []
for tree, expected in [(root, '77f74d7cd0feec102ddde00d1f53841bed96c26c'), (root / '.claude/worktrees/codex-phase4-integration', 'ca74bb004879eac184a0b2ec33c3af4c24595b54')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert not git('status', '--porcelain=v1')
    assert git('rev-parse', 'HEAD') == expected
    states.append({'branch': git('branch', '--show-current'), 'head': expected, 'clean': True})
    text = (tree / 'docs/HANDOFF.md').read_text(encoding='utf-8')
    assert 'H4 FIRST302 BOUNDED CAUSAL KILLS ACCEPTED' in text
integration = root / '.claude/worktrees/codex-phase4-integration'
delta = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--name-only', 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79', 'HEAD'], cwd=integration, text=True).strip()
assert delta == 'docs/HANDOFF.md'
native = []
for label in ['OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127', 'R9-041-BOUNDARY', 'SMALL-CONTRACTS-CEF']:
    data = json.loads((h4 / 'launchers' / (label + '-result.json')).read_bytes())
    assert data['source_unchanged'] and data['private_fully_restored'] and data['completed_selected_rows']
    native.append({'label': label, 'terminal_exit': data['exit'], 'summary': data['summary']})
prs = json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe', 'pr', 'list', '--repo', 'prositesa/crypto', '--state', 'open', '--json', 'number,headRefName,baseRefName,isDraft'], cwd=root, text=True))
main = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'origin/main'], cwd=root, text=True).strip()
mirrors = []
for rel, local in [
    ('cache/continuation-20261024/h4-execution/acceptance/first302.json', h4 / 'acceptance/first302.json'),
    ('cache/continuation-20261024/h4-execution/obligations/current-inventory.json', h4 / 'obligations/current-inventory.json'),
    ('cache/continuation-20261024/h4-execution/obligations/acceptance-overlay302.json', h4 / 'obligations/acceptance-overlay302.json'),
    ('claude-memory/project_pr-workflow.md', Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')),
]:
    response = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'show', 'origin/sync-state:' + rel], cwd=root, capture_output=True)
    local_pin = sha(local.read_bytes())
    remote_pin = sha(response.stdout) if response.returncode == 0 else None
    mirrors.append({'path': rel, 'local_sha256': local_pin, 'remote_sha256': remote_pin, 'matches': remote_pin == local_pin})
print(json.dumps({'checkpoints': states, 'source_since_CEF': delta, 'native_terminal': native,
                  'open_prs': prs, 'origin_main': main, 'sync_state_critical_receipts': mirrors,
                  'accepted': 302, 'H4_full_acceptance': False}))
