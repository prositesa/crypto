"""TEST-only review-gap static proof, no product imports/native/runtime."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

E = Path(__file__).parent
C = E / 'control-gap-repair-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
name = 'tests/unit/store/test_paper_primary_effect_completion_v2.py'
test = C / 'candidate' / name
source = W / 'src/trader/store/repos/paper_risk.py'
source_pin = hashlib.sha256(source.read_bytes()).hexdigest()
assert source_pin == '91b68cb3aad9fe0c32720aaccbdb942b5964d90584cba81cd4e292f92c57c1de'
label = sys.argv[1]
receipt = {'source_sha256': source_pin, 'test_before': hashlib.sha256(test.read_bytes()).hexdigest(), 'commands': [], 'runtime': 'UNRUN-PENDING-LINUX'}
for operation in ('format', 'check'):
    argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'ruff', operation, '--config', str(W / 'pyproject.toml'), '--stdin-filename', name, '-']
    result = subprocess.run(argv, cwd=W, input=test.read_bytes(), capture_output=True, check=False)
    (C / (label + '_' + operation + '.stdout.log')).write_bytes(result.stdout)
    (C / (label + '_' + operation + '.stderr.log')).write_bytes(result.stderr)
    receipt['commands'].append({'argv': argv, 'exit': result.returncode})
    (C / (label + '.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    if result.returncode:
        print(result.stdout.decode('utf-8'))
        raise SystemExit(result.returncode)
    if operation == 'format':
        test.write_bytes(result.stdout)
old = ast.parse((E / 'delivery' / name).read_text(encoding='utf-8'))
new = ast.parse(test.read_text(encoding='utf-8'))
old_nodes = {node.name: ast.dump(node) for node in old.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_nodes = {node.name: ast.dump(node) for node in new.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert all(value == new_nodes[key] for key, value in old_nodes.items())
added = [node.name for node in new.body if isinstance(node, ast.FunctionDef) and node.name not in old_nodes]
assert len(added) == 2
for node in ast.walk(new):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        names = ast.literal_eval(node.args[0])
        assert 'request' not in (names.split(',') if isinstance(names, str) else names)
receipt['test_after'] = hashlib.sha256(test.read_bytes()).hexdigest()
receipt['old_test_definitions_ast_exact'] = len(old_nodes)
receipt['added_selectors'] = [name + '::' + item for item in added]
receipt['physical_source_after'] = hashlib.sha256(source.read_bytes()).hexdigest()
assert receipt['physical_source_after'] == source_pin
receipt['physical_changes_by_agent'] = False
(C / (label + '.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt))
