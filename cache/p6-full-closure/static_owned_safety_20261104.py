from pathlib import Path
import ast
import hashlib
import json
import subprocess

work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-owned-safety-runtime-20261104')
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
names = ['src/trader/sys/service/safety_runtime.py', 'tests/unit/service/test_safety_runtime.py']
results = []
for name in names:
    path = work / name
    before = path.read_bytes()
    formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=before, capture_output=True, check=True)
    assert ast.dump(ast.parse(before.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
    path.write_bytes(formatted.stdout)
for mode in [('ruff', 'check', '--no-cache'), ('ruff', 'format', '--no-cache', '--check'), ('mypy', '--cache-dir', str(out / 'root-mypy-cache'))]:
    command = [python, '-I', '-m', *mode, *names]
    run = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
    tag = mode[0] + ('-format' if 'format' in mode else '')
    (out / f'root-{tag}-actual.log').write_text(run.stdout + run.stderr, encoding='utf-8')
    results.append({'command': command, 'exit': run.returncode, 'tail': (run.stdout + run.stderr)[-1500:]})
    if run.returncode:
        break
data = {'checks': results, 'all_green': len(results) == 3 and all(item['exit'] == 0 for item in results), 'files': {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in names}, 'source_test_lines': sum(len((work / name).read_text(encoding='utf-8').splitlines()) for name in names), 'SIZE': 'HELD pending genuine independent kernel producer goal integration'}
(out / 'ROOT-ACTUAL-STATIC.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
assert data['all_green']
