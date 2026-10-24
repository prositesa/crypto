from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
kind = sys.argv[1]
assert kind in {'R14', 'H3'}
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/phase4-integration'
incoming = {'R14': '34c90a8c645719f728a59da04abfe19f7e6a41af', 'H3': 'eddc7c58651af3f6a8599eebb02a91d56c6658c8'}[kind]
assert git('rev-parse', 'MERGE_HEAD') == incoming
assert not git('diff', '--name-only', '--diff-filter=U')
property_pins = json.loads((cache / 'r14-property-domains/source-commit.json').read_text(encoding='utf-8'))['source_pins']
h3_pins = json.loads((cache / 'h3-recovery/source-commit.json').read_text(encoding='utf-8'))['files_sha256']
pins = property_pins if kind == 'R14' else property_pins | h3_pins
expected = set(property_pins if kind == 'R14' else h3_pins) | {'docs/HANDOFF.md'}
assert set(git('diff', '--cached', '--name-only').splitlines()) == expected
for name, pin in pins.items():
    assert hashlib.sha256((tree / name).read_bytes()).hexdigest() == pin
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
message = cache / 'h4-inventory' / ('merge-' + kind + '-message.txt')
message.write_text('merge: integrate reviewed ' + ('property domains' if kind == 'R14' else 'H3 risk hardening') + '\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
for name, pin in pins.items():
    assert hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + name], cwd=tree)).hexdigest() == pin
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
record = {'kind': kind, 'head': head, 'incoming': incoming, 'pins_preserved': pins, 'main_merged': False}
(cache / 'h4-inventory' / ('merge-' + kind + '-result.json')).write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
