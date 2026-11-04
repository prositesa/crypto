from pathlib import Path
import ast
import json
import os
import subprocess

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-ej-existing-20261104')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
names = ['src/trader/execution/ejournal.py', 'tests/unit/execution/test_ejournal_existing.py']
results = []
for name in names:
    path = out / 'files' / name
    raw = path.read_bytes()
    formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', name, '-'], input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
    path.write_bytes(formatted.stdout)
    result = subprocess.run([python, '-I', '-m', 'ruff', 'check', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', name, '-'], input=path.read_bytes(), capture_output=True, check=False)
    results.append({'name': name, 'exit': result.returncode, 'stdout': result.stdout.decode('utf-8'), 'stderr': result.stderr.decode('utf-8')})
(out / 'ruff-first.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results))
env = dict(os.environ)
env['MYPYPATH'] = ';'.join(str(path) for path in (out / 'files/src', out / 'files', work / 'src', work))
command = [python, '-I', '-B', '-m', 'mypy', '--strict', '--explicit-package-bases', '--config-file', str(work / 'pyproject.toml'), '--cache-dir', str(out / 'mypy-cache'), *(str(out / 'files' / name) for name in names)]
result = subprocess.run(command, cwd=work, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
(out / 'mypy-first.log').write_text(result.stdout + result.stderr, encoding='utf-8')
(out / 'mypy-first.json').write_text(json.dumps({'argv': command, 'MYPYPATH': env['MYPYPATH'], 'exit': result.returncode}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'mypy_exit': result.returncode, 'tail': (result.stdout + result.stderr)[-2200:]}))
