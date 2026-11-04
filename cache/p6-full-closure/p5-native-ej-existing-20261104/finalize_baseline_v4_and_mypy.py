from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-ej-existing-20261104')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
target = out / 'baseline-v4'
target.mkdir()
text = (out / 'baseline-v3/test_safety_existing_race.py').read_text(encoding='utf-8')
text = text.replace('from trader.sys.service import safety_runtime as safety\n', 'from trader.execution.ejournal import EmergencyJournal\nfrom trader.sys.service import safety_runtime as safety\n')
text = text.replace('    from trader.execution.ejournal import EmergencyJournal\n', '')
text = text.replace('    original = safety.EmergencyJournal\n', '    original = EmergencyJournal\n')
path = target / 'test_safety_existing_race.py'
formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', 'tests/unit/service/test_safety_existing_race.py', '-'], input=text.encode('utf-8'), capture_output=True, check=True)
assert ast.dump(ast.parse(text)) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
path.write_bytes(formatted.stdout)
check = subprocess.run([python, '-I', '-m', 'ruff', 'check', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', 'tests/unit/service/test_safety_existing_race.py', '-'], input=path.read_bytes(), capture_output=True, check=False)
(target / 'ruff.log').write_bytes(check.stdout + check.stderr)
assert check.returncode == 0
env = dict(os.environ)
env['MYPYPATH'] = ';'.join(str(path) for path in (out / 'files/src', out / 'files', target, work / 'src', work))
names = ['src/trader/execution/ejournal.py', 'tests/unit/execution/test_ejournal_existing.py']
command = [python, '-I', '-B', '-m', 'mypy', '--strict', '--explicit-package-bases', '--config-file', str(work / 'pyproject.toml'), '--cache-dir', str(out / 'mypy-cache'), *(str(out / 'files' / name) for name in names), str(path)]
result = subprocess.run(command, cwd=work, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
(out / 'mypy-completed-green.log').write_bytes((result.stdout + result.stderr).encode('utf-8'))
(out / 'mypy-completed-green.json').write_bytes((json.dumps({'argv': command, 'MYPYPATH': env['MYPYPATH'], 'exit': result.returncode}, indent=2) + '\n').encode('utf-8'))
ready = json.loads((out / 'baseline-v3/SOURCE_READY.json').read_text(encoding='utf-8'))
ready.update(test_file=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), static={'ruff_exit': check.returncode, 'format_AST_held': True, 'strict_mypy_3_files_exit': result.returncode}, typed_binding='Direct original public EmergencyJournal class, same pinned actual Safety import; avoids implicit-reexport typing error, no fake class/positive seam')
(target / 'SOURCE_READY.json').write_bytes((json.dumps(ready, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'baseline': ready, 'mypy_tail': result.stdout + result.stderr}))
assert result.returncode == 0
