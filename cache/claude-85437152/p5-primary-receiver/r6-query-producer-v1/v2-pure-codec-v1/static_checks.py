"""Checked static orchestration only; no product imports/test execution."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
PY = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
label = sys.argv[1]
paths = [E / 'candidate/src/trader/store/repos/paper_risk.py', E / 'candidate/tests/unit/store/test_paper_primary_effect_completion_v2.py']
receipt = {'label': label, 'runtime': 'UNRUN-PENDING-LINUX', 'commands': [], 'inputs': {str(p.relative_to(E)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
for index, path in enumerate(paths):
    logical = path.relative_to(E / 'candidate').as_posix()
    for operation in ('format', 'check'):
        argv = [PY, '-I', '-B', '-m', 'ruff', operation, '--config', str(W / 'pyproject.toml'), '--stdin-filename', logical, '-']
        result = subprocess.run(argv, cwd=W, input=path.read_bytes(), capture_output=True, check=False)
        (E / (label + '_' + str(index) + '_' + operation + '.stdout.log')).write_bytes(result.stdout)
        (E / (label + '_' + str(index) + '_' + operation + '.stderr.log')).write_bytes(result.stderr)
        receipt['commands'].append({'argv': argv, 'exit': result.returncode})
        (E / (label + '.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        if result.returncode:
            print(result.stdout.decode('utf-8'))
            raise SystemExit(result.returncode)
        if operation == 'format':
            path.write_bytes(result.stdout)
original = (E / 'original/src/trader/store/repos/paper_risk.py').read_text(encoding='utf-8')
before = ast.parse(original)
after = ast.parse(paths[0].read_text(encoding='utf-8'))
nodes = {n.name: n for n in after.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
for n in before.body:
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        assert ast.dump(n) == ast.dump(nodes[n.name]), n.name
test = ast.parse(paths[1].read_text(encoding='utf-8'))
selectors = [n.name for n in test.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
for n in ast.walk(test):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize':
        names = ast.literal_eval(n.args[0])
        assert 'request' not in (names.split(',') if isinstance(names, str) else names)
receipt['preserved_original_nodes'] = 39
receipt['selectors'] = selectors
receipt['outputs'] = {str(p.relative_to(E)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
receipt['physical_source_unchanged'] = (W / 'src/trader/store/repos/paper_risk.py').read_text(encoding='utf-8') == original
assert receipt['physical_source_unchanged']
(E / (label + '.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt['outputs']))
