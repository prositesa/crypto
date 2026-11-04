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
    command = [python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', name, '-']
    result = subprocess.run(command, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(result.stdout.decode('utf-8')))
    path.write_bytes(result.stdout)
    for mode in [('check',), ('format', '--check')]:
        command = [python, '-I', '-m', 'ruff', *mode, '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', name, '-']
        result = subprocess.run(command, input=path.read_bytes(), capture_output=True, check=False)
        results.append({'name': name, 'mode': mode, 'exit': result.returncode, 'stdout': result.stdout.decode('utf-8'), 'stderr': result.stderr.decode('utf-8')})
(out / 'ruff-completed-green.json').write_bytes((json.dumps(results, indent=2) + '\n').encode('utf-8'))
print(json.dumps(results))
assert all(result['exit'] == 0 for result in results)
env = dict(os.environ)
env['MYPYPATH'] = ';'.join(str(path) for path in (out / 'files/src', out / 'files', out / 'baseline-v3', work / 'src', work))
command = [python, '-I', '-B', '-m', 'mypy', '--strict', '--explicit-package-bases', '--config-file', str(work / 'pyproject.toml'), '--cache-dir', str(out / 'mypy-cache'), *(str(out / 'files' / name) for name in names), str(out / 'baseline-v3/test_safety_existing_race.py')]
result = subprocess.run(command, cwd=work, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
(out / 'mypy-final.log').write_bytes((result.stdout + result.stderr).encode('utf-8'))
(out / 'mypy-final.json').write_bytes((json.dumps({'argv': command, 'MYPYPATH': env['MYPYPATH'], 'exit': result.returncode}, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'mypy_exit': result.returncode, 'tail': (result.stdout + result.stderr)[-1800:]}))
assert result.returncode == 0
