from pathlib import Path
import ast
import hashlib
import json
import subprocess

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-ej-existing-20261104')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
target = out / 'baseline-v3'
target.mkdir()
text = (out / 'baseline-v2/test_safety_existing_race.py').read_text(encoding='utf-8')
text = text.replace('from pathlib import Path\nfrom typing import Any\n', 'from __future__ import annotations\n\nfrom typing import TYPE_CHECKING, Any\n')
text = text.replace('from tests.unit.service.test_safety_runtime import Inputs\n', '')
text = text.replace('from trader.execution.ejournal import EmergencyJournal\n', '')
text = text.replace('from trader_domain.exec_journal import SinkFailureError\n', 'from trader_domain.exec_journal import SinkFailureError\n\nif TYPE_CHECKING:\n    from pathlib import Path\n\n    from tests.unit.service.test_safety_runtime import Inputs\n    from trader.execution.ejournal import EmergencyJournal\n')
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
path = target / 'test_safety_existing_race.py'
formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', 'tests/unit/service/test_safety_existing_race.py', '-'], input=text.encode('utf-8'), capture_output=True, check=True)
assert ast.dump(ast.parse(text)) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
path.write_bytes(formatted.stdout)
check = subprocess.run([python, '-I', '-m', 'ruff', 'check', '--no-cache', '--config', str(work / 'pyproject.toml'), '--stdin-filename', 'tests/unit/service/test_safety_existing_race.py', '-'], input=path.read_bytes(), capture_output=True, check=False)
(target / 'ruff.log').write_bytes(check.stdout + check.stderr)
ready = json.loads((out / 'baseline-v2/SOURCE_READY.json').read_text(encoding='utf-8'))
ready.update(test_file=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), static={'ruff_exit': check.returncode, 'format_AST_held': True, 'mypy': 'not yet run; Root/static follow-up'})
(target / 'SOURCE_READY.json').write_text(json.dumps(ready, indent=2) + '\n', encoding='utf-8')
print(json.dumps(ready))
assert check.returncode == 0
