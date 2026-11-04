from pathlib import Path
import hashlib
import json
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
out = root / '.cache/p6-full-closure/p5-native-kernel-boot-20261104/current-main-union'
out.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work)
head = git('rev-parse', 'HEAD').decode().strip()
incoming = git('rev-parse', 'MERGE_HEAD').decode().strip()
assert head == '34b1b73f0fd2d80d2ecdd7bd747ffacdb50ac421'
path = work / 'docs/HANDOFF.md'
conflict = path.read_bytes()
(out / 'conflicted-HANDOFF.txt').write_bytes(conflict)
for stage in (1, 2, 3):
    (out / f'HANDOFF-stage-{stage}.txt').write_bytes(git('show', f':{stage}:docs/HANDOFF.md'))
text = conflict.decode('utf-8')
pattern = re.compile(r'^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> main\n', re.M | re.S)
matches = list(pattern.finditer(text))
assert len(matches) == 1 and matches[0][1].strip() == ''
result = pattern.sub(lambda match: match[2], text)
assert not any(marker in result for marker in ('<<<<<<<', '>>>>>>>', '\n=======\n'))
assert path.read_bytes() == conflict
path.write_bytes(result.encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=work, check=True)
subprocess.run(['git', 'commit', '--no-edit'], cwd=work, check=True)
after = git('rev-parse', 'HEAD').decode().strip()
parents = git('rev-list', '--parents', '-n', '1', after).decode().strip().split()[1:]
assert parents == [head, incoming]
changed = git('diff', '--name-only', head, after).decode('utf-8').splitlines()
pins = {}
for name in ('src/trader/sys/service/kernel_boot.py', 'tests/unit/service/test_kernel_boot.py', 'pyproject.toml', 'requirements.lock', 'requirements-dev.lock', 'src/trader_domain/exec_journal.py'):
    before = git('show', f'{head}:{name}')
    current = (work / name).read_bytes()
    assert before == current, name
    pins[name] = hashlib.sha256(current).hexdigest()
proof = {'head_before': head, 'incoming_main': incoming, 'merge': after, 'parents': parents, 'all_conflicting_sides_preserved': True, 'resolution': 'Only one empty-ours/additional-main-current-claims conflict; retain incoming existing-only EJ and blocking binding rows, every other line unchanged', 'changed_inputs': changed, 'kernel_complete_declared_import_config_closure_byte_exact': pins, 'new_global_architecture_qualification': 'NEXT; source product Bybit and venue test harness input union must be explicitly qualified before expensive gate', 'old_native_kernel19_retained_only': True, 'current_whole_gate': False}
(out / 'INPUT-UNION-PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
