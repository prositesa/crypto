from pathlib import Path
import ast
import hashlib
import json
import subprocess

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-ej-existing-20261104')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
source = (out / 'baseline-v1/test_safety_existing_race.py').read_text(encoding='utf-8')
source = source.replace('    made: list[EmergencyJournal] = []\n', '    made: list[EmergencyJournal] = []\n    opened: list[safety.SafetyRuntime] = []\n')
source = source.replace('            safety.SafetyRuntime.open_existing(settings, store, directory)\n', '            opened.append(safety.SafetyRuntime.open_existing(settings, store, directory))\n')
source = source.replace('    finally:\n        for actual in made:\n', '    finally:\n        for owner in opened:\n            owner.close()\n        for actual in made:\n')
target = out / 'baseline-v2'
target.mkdir()
path = target / 'test_safety_existing_race.py'
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', 'tests/unit/service/test_safety_existing_race.py', '-'], input=source.encode('utf-8'), capture_output=True, check=True)
assert ast.dump(ast.parse(source)) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
path.write_bytes(formatted.stdout)
check = subprocess.run([python, '-I', '-m', 'ruff', 'check', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', 'tests/unit/service/test_safety_existing_race.py', '-'], input=path.read_bytes(), capture_output=True, check=False)
(target / 'ruff.log').write_bytes(check.stdout + check.stderr)
ready = json.loads((out / 'baseline-v1/SOURCE_READY.json').read_text(encoding='utf-8'))
ready.update(test_file=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), static={'ruff_exit': check.returncode, 'format_AST_held': True, 'mypy': 'not yet run; Root/static follow-up'}, cleanup='Capture and close actual returned Safety owner (RAM/fallback/EJ) as well as idempotent actual EJ; v1 superseded cleanup omission preserved')
(target / 'SOURCE_READY.json').write_text(json.dumps(ready, indent=2) + '\n', encoding='utf-8')
print(json.dumps(ready))
assert check.returncode == 0
