from pathlib import Path
import hashlib
import json
import os
import subprocess
import xml.etree.ElementTree as ET

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-p4-hardening'
out = root / '.cache/continuation-20261024/hardening-recovery/shared/compat-five-repaired-r2'
out.mkdir(exist_ok=False)
(out / 'temp').mkdir()
tests = ['test_engine_book_caps.py', 'test_engine_budget_caps.py',
         'test_engine_execution_caps.py', 'test_engine_feasibility.py',
         'test_verify_independence.py', 'test_verify_gates.py', 'test_protection_approval.py']
paths = ['tests/unit/risk/test_engine_execution_caps.py::test_only_the_paying_pool_available_balance_can_fund_the_order[75-.750]', 'tests/unit/risk/test_engine_execution_caps.py::test_only_the_paying_pool_available_balance_can_fund_the_order[100-1.000]', 'tests/unit/risk/test_engine_execution_caps.py::test_pool_room_subtracts_only_own_undispatched_margin_in_that_pool[undispatched]', 'tests/unit/risk/test_engine_execution_caps.py::test_pool_room_subtracts_only_own_undispatched_margin_in_that_pool[dispatched]', 'tests/unit/risk/test_engine_execution_caps.py::test_pool_room_subtracts_only_own_undispatched_margin_in_that_pool[other_pool]']
modules = ['risk_evaluate', 'risk_verify', 'risk_state', 'risk_book', 'risk_money', 'risk_sizing']
pins = lambda: {str(p.relative_to(tree)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in [*sorted((tree / 'src').rglob('*.py')), *(tree / name.split('::', 1)[0] for name in paths)]}
before = pins()
python = root / '.venv/Scripts/python.exe'
env = dict(os.environ, PYTHONPATH=str(tree / 'src') + os.pathsep + str(tree),
           PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8',
           HYPOTHESIS_STORAGE_DIRECTORY=str(out / 'hypothesis'),
           TEMP=str(out / 'temp'), TMP=str(out / 'temp'))
probe = 'import importlib,json; from pathlib import Path; print(json.dumps({n:str(Path(importlib.import_module("trader_domain."+n).__file__).resolve()) for n in ' + repr(modules) + '}))'
proc = subprocess.run([str(python), '-B', '-c', probe], cwd=tree, env=env, capture_output=True, text=True, check=True)
imports = json.loads(proc.stdout)
assert all(Path(value) == tree / 'src/trader_domain' / (key + '.py') for key, value in imports.items())
(out / 'imports.json').write_text(json.dumps(imports, indent=2) + '\n', encoding='utf-8')
command = [str(python), '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
           '--basetemp=' + str(out / 'temp/pytest'), '--junitxml=' + str(out / 'results.xml'), *paths]
with (out / 'run.log').open('w', encoding='utf-8') as log:
    proc = subprocess.run(command, cwd=tree, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=480)
cases = []
for case in ET.parse(out / 'results.xml').getroot().iter('testcase'):
    failure, error = case.find('failure'), case.find('error')
    cases.append({'name': case.attrib['name'], 'classname': case.attrib['classname'],
                  'failure': None if failure is None else failure.text,
                  'error': None if error is None else error.text, 'skipped': case.find('skipped') is not None})
after = pins()
result = {'exit': proc.returncode, 'case_count': len(cases),
          'passed': sum(c['failure'] is None and c['error'] is None and not c['skipped'] for c in cases),
          'failed': sum(c['failure'] is not None for c in cases), 'errors': sum(c['error'] is not None for c in cases),
          'skipped': sum(c['skipped'] for c in cases), 'cases': cases, 'command': command,
          'sources_unchanged': before == after, 'before': before, 'after': after,
          'full_gate': 'PENDING; focused compatibility only'}
(out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in result.items() if k not in {'before', 'after', 'cases'}}, indent=2))
raise SystemExit(proc.returncode if before == after else 3)
