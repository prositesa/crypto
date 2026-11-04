from pathlib import Path
import ast
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/p5-venue-refusal-classification-20261104'
python = str(root / '.venv/Scripts/python.exe')
names = ['src/trader/adapters/bybit/outcomes.py', 'src/trader/adapters/okx/outcomes.py', 'tests/unit/adapters/bybit/test_write_refusal_catalogue.py', 'tests/unit/adapters/okx/test_write_refusal_catalogue.py']
results = []
for name in names:
    path = out / 'files' / name
    raw = path.read_bytes()
    command = [python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config', str(root / 'pyproject.toml'), '--stdin-filename', name, '-']
    result = subprocess.run(command, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(result.stdout.decode('utf-8')))
    path.write_bytes(result.stdout)
    for mode in [('check',), ('format', '--check')]:
        command = [python, '-I', '-m', 'ruff', *mode, '--no-cache', '--config', str(root / 'pyproject.toml'), '--stdin-filename', name, '-']
        result = subprocess.run(command, input=path.read_bytes(), capture_output=True, check=False)
        results.append({'name': name, 'mode': mode, 'exit': result.returncode, 'stdout': result.stdout.decode('utf-8'), 'stderr': result.stderr.decode('utf-8')})
(out / 'ruff-first.json').write_bytes((json.dumps(results, indent=2) + '\n').encode('utf-8'))
print(json.dumps(results))
env = dict(os.environ)
env['MYPYPATH'] = ';'.join(str(path) for path in (out / 'files/src', out / 'files', root / 'src', root))
command = [python, '-I', '-B', '-m', 'mypy', '--strict', '--explicit-package-bases', '--config-file', str(root / 'pyproject.toml'), '--cache-dir', str(out / 'mypy-cache'), *(str(out / 'files' / name) for name in names)]
result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
(out / 'mypy-first.log').write_bytes((result.stdout + result.stderr).encode('utf-8'))
(out / 'mypy-first.json').write_bytes((json.dumps({'argv': command, 'MYPYPATH': env['MYPYPATH'], 'exit': result.returncode}, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'mypy_exit': result.returncode, 'tail': (result.stdout + result.stderr)[-2200:]}))
