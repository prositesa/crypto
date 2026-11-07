import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent / 'uid-merge-stages'
q.mkdir(exist_ok=True)
for stage in (1, 2, 3):
    raw = subprocess.check_output(['git', '-C', str(root), 'show', f':{stage}:docs/HANDOFF.md'])
    (q / f'HANDOFF.stage{stage}.md').write_bytes(raw)
lines = (root / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
out = []
i = 0
conflicts = []
while i < len(lines):
    if not lines[i].startswith('<<<<<<< '):
        out.append(lines[i]); i += 1; continue
    begin = i
    i += 1
    ours = []
    while lines[i] != '=======':
        ours.append(lines[i]); i += 1
    i += 1
    incoming = []
    while not lines[i].startswith('>>>>>>> '):
        incoming.append(lines[i]); i += 1
    i += 1
    ourkeys = {line.split('|')[1].strip() for line in ours if line.startswith('|')}
    theirkeys = {line.split('|')[1].strip() for line in incoming if line.startswith('|')}
    repeated = ourkeys & theirkeys
    assert repeated <= {'E13/E17 native reconciliation runtime'}, repeated
    out.extend(ours)
    out.extend(line for line in incoming if line not in ours and not (line.startswith('|') and line.split('|')[1].strip() in repeated))
    conflicts.append({'start_line': begin + 1, 'ours_lines': len(ours), 'incoming_lines': len(incoming), 'duplicate_row_keys': sorted(repeated), 'duplicate_resolution': 'Retain newer P6 cb7 current Source row; older incoming P6 row is preserved in stage3. Keep incoming current UID native10 entry.'})
text = '\n'.join(out) + '\n'
assert not any(mark in text for mark in ('<<<<<<< ', '\n=======\n', '>>>>>>> '))
text = text.replace('Ordinary integrate UID b626 first.', 'UID b626 is now ordinarily integrated; only HANDOFF conflicted, and all three stages plus both current owner entries are retained.')
(root / 'docs/HANDOFF.md').write_text(text, encoding='utf-8', newline='\n')
(q / 'RESOLUTION.json').write_text(json.dumps({'parents': ['5f6ad4312', 'b626096b38dbdcd3af238d9e76c4754ac59c4133'], 'product_conflicts': [], 'conflicts': conflicts, 'stages': {str(stage): hashlib.sha256((q / f'HANDOFF.stage{stage}.md').read_bytes()).hexdigest() for stage in (1, 2, 3)}}, indent=2) + '\n', encoding='utf-8')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Merge current UID graph before native predispatch source'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
