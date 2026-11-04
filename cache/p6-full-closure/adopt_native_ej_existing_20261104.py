from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-native-ej-existing-20261104'
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()
assert git('rev-parse', 'HEAD') == '994528e134e817cc444b169717671894b8060d47' and not git('status', '--porcelain')
assert sha(packet / 'SOURCE_READY.json') == 'db10dcc6b20ddbbdfe53e28c4660bdeda74cde35a9d7c67a0d86a64616d2b3fe'
actual_baseline = json.loads((root / '.cache/p5-safety-ej-race-baseline1/P5-SAFETY-EJ-RACE-BASELINE-X86-result.json').read_text(encoding='utf-8'))
assert actual_baseline['exit'] == 1 and actual_baseline['after'] == [] and actual_baseline['image_before'] == actual_baseline['image_after']
assert actual_baseline['summary']['steps']['pytest-B']['report']['outcomes'] == {'failed': 1}
subprocess.run(['git', 'switch', '-c', 'codex/p5-native-ej-existing', 'main'], cwd=work, check=True)
inputs = json.loads((packet / 'readonly-input-pins.json').read_text(encoding='utf-8'))
for name, expected in inputs['sha256'].items():
    assert sha(work / name) == expected, name
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name, item in ready['files'].items():
    path = work / name
    assert (sha(path) if path.exists() else None) == item['before_sha256'], name
    raw = (packet / 'files' / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item['after_sha256']
    formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
    path.write_bytes(formatted.stdout)
checks = []
for mode in [('ruff', 'check', '--no-cache'), ('ruff', 'format', '--no-cache', '--check'), ('mypy', '--cache-dir', str(packet / 'root-mypy-cache'))]:
    command = [python, '-I', '-m', *mode, *ready['files']]
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
    (packet / ('ROOT-static-' + str(len(checks)) + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    checks.append({'command': command, 'exit': result.returncode, 'tail': (result.stdout + result.stderr)[-1000:]})
    if result.returncode:
        break
proof = {'checks': checks, 'all_green': len(checks) == 3 and all(item['exit'] == 0 for item in checks), 'all_inputs_held': True, 'all_candidate_AST_held': True, 'causal_baseline': actual_baseline['log_sha256'], 'source_files': {name: sha(work / name) for name in ready['files']}, 'native_remedy': 'NEXT', 'phase_closed': False}
(packet / 'ROOT-ACTUAL-STATIC.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
assert proof['all_green']
for base in (root, work):
    handoff = base / 'docs/HANDOFF.md'
    old = handoff.read_bytes()
    lines = old.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E5 existing-only EJ race CAUSAL BASELINE'):
            lines[index] = '- **P5 E5 existing-only native EJ owner CURRENT (ROOT01a187fc / win-naji):** Actual994528/2047ZIP269f ONE1FAIL2376ea atDIDNOTRAISE proves realpostpreflightlostjournalwasrecreated; originalsource/cleanup/imageheld. Adopteddb10 existing_only nativebool/EJ+lock+sparesunderSAMEflock/no creation/fallocate/fsync/promotion; originaldefault43methodASTheldexceptdeclaredinit/acquire+newverifier. Source+tests201/static3GREEN; new14+actualoldEJ/affectedarchitectureNEXT. Safetycallerkeyword notyetintegrated/raceremedyunqualified; no rollback/privilegedRoot/phaseclaim.'
        elif line.startswith('| P5 E5 existing-only native EJ owner |'):
            lines[index] = '| P5 E5 existing-only native EJ owner | ROOT01a187fc / win-naji; codex/p5-native-ej-existing | Causalold1FAIL2376ea preserved; actualdb10/201diff/static3GREEN/native14+oldEJnext. SAMEflock/no-createactualpath; Safetycaller/raceremedy/review/gatesOPEN. |'
    assert handoff.read_bytes() == old
    handoff.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + (list(ready['files']) if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'feat(execution): open native emergency state without creating files' if base == work else 'docs: record proven journal race and native existing-only adoption'], cwd=base, check=True)
head = git('rev-parse', 'HEAD')
(packet / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'proof': proof, 'native': 'NEXT', 'ready': False}, indent=2) + '\n', encoding='utf-8')
print(head)
