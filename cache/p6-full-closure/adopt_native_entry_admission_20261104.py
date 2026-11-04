from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/project-status-remaining-dd262f'
packet = root / '.cache/p6-full-closure/p5-native-entry-admission-20261104'
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
pins = json.loads((packet / 'PREFLIGHT.json').read_text(encoding='utf-8'))['pins']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=work)
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip() == '811a4234ceca78003586bac4c22c33f9cf9f31f7'
subprocess.run(['git', 'switch', '-c', 'codex/p5-native-entry-admission', '51259f0c6'], cwd=work, check=True)
for name, pin in pins.items():
    base = root if name.startswith('.cache/') else work
    assert hashlib.sha256((base / name).read_bytes()).hexdigest() == pin, name
for name, pin in ready['files'].items():
    source = packet / 'files' / name
    target = work / name
    assert not target.exists()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == pin['sha256']
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())
path = work / 'docs/HANDOFF.md'
lines = path.read_text(encoding='utf-8').splitlines()
indices = [i for i, line in enumerate(lines) if line.startswith('- **P5 E17 actual native EntryAdmission bridge CLAIM')]
assert len(indices) == 1
lines[indices[0]] = '- **P5 E17 actual native EntryAdmission bridge CURRENT (ROOT01a187fc / win-naji):** Adopted immutable3e1b packet: source135/test237=372, all15 declared current-main inputs exact; actual ExecEngine protocols, same native RiskEngine.prepare_entry Task/thread/book lease and original atomic NativeEntryPublication, genuine refusal native-published before yield, no evaluate/forged approval/offload/send/LIVE authority. Author static4+strictmypy2 GREEN on exact inputs retained. Root next native12/actual current input qualification/SAME review/full gate/final ALLtracked CORE400; financial callback blocking/whole finite Engine/owned Stack/cash refusal witness remain OPEN. No phase acceptance.'
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
names = list(ready['files']) + ['docs/HANDOFF.md']
subprocess.run(['git', 'add', '--', *names], cwd=work, check=True)
stats = subprocess.check_output(['git', 'diff', '--cached', '--numstat', '51259f0c6'], cwd=work, text=True).splitlines()
count = sum(int(value) for row in stats for value in row.split('\t')[:2])
assert count <= 400, count
(packet / 'ROOT-ADOPTION.json').write_text(json.dumps({'state': 'ADOPTED_NATIVE_PENDING', 'current_inputs_all15_exact': True, 'all_tracked_diff_lines': count, 'author_static_reused_under_exact_inputs': True, 'native': 'UNRUN', 'phase_closed': False}, indent=2) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'commit', '-m', 'feat(service): bind entry admission to actual risk preparation and atomic publication'], cwd=work, check=True)
subprocess.run(['git', 'push', '-u', 'origin', 'HEAD'], cwd=work, check=True)
print(json.dumps({'all_tracked_diff_lines': count, 'native_cases_next': 12}))
