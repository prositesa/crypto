from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-safety-admin-binding-20261104'
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()
assert not git('status', '--porcelain') and git('rev-parse', 'HEAD') == 'bbe785f00a4a84f1a7e4bc4086ac703b861fe3dd'
assert sha(packet / 'SOURCE_READY.json') == 'f1c1f1f884b99566000076c00badd6c66fa1595764afa4f4f64cf9af3ece67db'
subprocess.run(['git', 'switch', '-c', 'codex/p5-safety-admin-binding', '34e2689d995c060984514900015e2f48960bfec7'], cwd=work, check=True)
inputs = json.loads((packet / 'readonly-input-pins.json').read_text(encoding='utf-8'))
for name, expected in inputs['sha256'].items():
    assert sha(work / name) == expected, name
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name, item in ready['files'].items():
    path = work / name
    assert (sha(path) if path.exists() else None) == item['before_sha256'], name
    candidate = packet / 'files' / name
    assert sha(candidate) == item['after_sha256'], name
    raw = candidate.read_bytes()
    formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
    path.write_bytes(formatted.stdout)
results = []
for mode in [('ruff', 'check', '--no-cache'), ('ruff', 'format', '--no-cache', '--check'), ('mypy', '--cache-dir', str(packet / 'root-mypy-cache'))]:
    command = [python, '-I', '-m', *mode, *ready['files']]
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
    tag = mode[0] + ('-format' if 'format' in mode else '')
    (packet / ('ROOT-' + tag + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    results.append({'command': command, 'exit': result.returncode, 'tail': (result.stdout + result.stderr)[-1200:]})
    if result.returncode:
        break
data = {'checks': results, 'all_green': len(results) == 3 and all(item['exit'] == 0 for item in results), 'all_inputs_held': True, 'all_candidate_AST_held': True, 'files': {name: sha(work / name) for name in ready['files']}, 'native': 'NEXT', 'phase_closed': False, 'dependent_kernel_ARM_approval': 'OPEN; Safety34e native parent custody refusal eight cases preserved'}
(packet / 'ROOT-ACTUAL-STATIC.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
assert data['all_green']
