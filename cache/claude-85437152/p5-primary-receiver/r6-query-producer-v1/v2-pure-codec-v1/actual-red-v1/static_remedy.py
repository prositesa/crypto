"""Static-only exact inverse proof for ONE failed negative expectation."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
name = 'tests/unit/store/test_paper_primary_effect_completion_v2.py'
target = E / 'candidate' / name
original = (E / 'original' / name).read_bytes()
receipt = {'commands': [], 'test_before': hashlib.sha256(target.read_bytes()).hexdigest(), 'runtime': 'UNRUN-PENDING-LINUX'}
for operation in ('format', 'check'):
    argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'ruff', operation, '--config', str(W / 'pyproject.toml'), '--stdin-filename', name, '-']
    result = subprocess.run(argv, cwd=W, input=target.read_bytes(), capture_output=True, check=False)
    (E / ('REMEDY_STATIC1_' + operation + '.stdout.log')).write_bytes(result.stdout)
    (E / ('REMEDY_STATIC1_' + operation + '.stderr.log')).write_bytes(result.stderr)
    receipt['commands'].append({'argv': argv, 'exit': result.returncode})
    (E / 'REMEDY_STATIC1.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    if result.returncode:
        print(result.stdout.decode('utf-8'))
        raise SystemExit(result.returncode)
    if operation == 'format':
        target.write_bytes(result.stdout)
raw = target.read_bytes()
old, new = ast.parse(original), ast.parse(raw)
subject = 'test_original_query_terminal_h1_uses_v2_and_original_own_step'
old_fn = next(node for node in old.body if isinstance(node, ast.FunctionDef) and node.name == subject)
new_fn = next(node for node in new.body if isinstance(node, ast.FunctionDef) and node.name == subject)
assert isinstance(old_fn.body[-1], ast.With)
assert isinstance(new_fn.body[-2], ast.With)
assert isinstance(new_fn.body[-1], ast.Assert)
old_with, new_with, added_assert = old_fn.body[-1], new_fn.body[-2], new_fn.body[-1]
assert ast.dump(old_with.body[0]) == ast.dump(new_with.body[0])
assert ast.dump(ast.Module(body=old_fn.body[:-1], type_ignores=[])) == ast.dump(ast.Module(body=new_fn.body[:-2], type_ignores=[]))
assert ast.dump(added_assert) == ast.dump(ast.parse('assert type(refusal.value) is InvalidCommit').body[0])
context = new_with.items[0].context_expr
assert isinstance(context, ast.Call)
assert len(context.args) == 1 and isinstance(context.args[0], ast.Name) and context.args[0].id == 'InvalidCommit'
assert [(item.arg, ast.literal_eval(item.value)) for item in context.keywords] == [('match', '^PAPER_PRIMARY_ORIGIN_FIELDS_CHANGED$')]
restored = copy.deepcopy(new)
imports = [node for node in restored.body if isinstance(node, ast.ImportFrom) and node.module == 'trader.risk.memory_store']
assert len(imports) == 1 and [item.name for item in imports[0].names] == ['InvalidCommit']
restored.body.remove(imports[0])
restored_fn = next(node for node in restored.body if isinstance(node, ast.FunctionDef) and node.name == subject)
restored_fn.body[-2].items = copy.deepcopy(old_with.items)
restored_fn.body.pop()
assert ast.dump(old) == ast.dump(restored)
# Raw source inverse is independent of Ruff's possible wrapping of the with.
rows = raw.decode('utf-8').splitlines(keepends=True)
old_rows = original.decode('utf-8').splitlines(keepends=True)
assert new_with.end_lineno is not None and added_assert.end_lineno is not None and old_with.end_lineno is not None
inverse = ''.join(rows[:new_with.lineno - 1]) + ''.join(old_rows[old_with.lineno - 1:old_with.end_lineno]) + ''.join(rows[added_assert.end_lineno:])
assert inverse.count('from trader.risk.memory_store import InvalidCommit\n') == 1
inverse = inverse.replace('from trader.risk.memory_store import InvalidCommit\n', '')
assert inverse.encode('utf-8') == original
for node in ast.walk(new):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        names = ast.literal_eval(node.args[0])
        assert 'request' not in (names.split(',') if isinstance(names, str) else names)
receipt.update({'test_after': hashlib.sha256(raw).hexdigest(), 'entire_old_module_AST_inverse': True, 'entire_old_module_byte_inverse': True, 'original_positive_prefix_AST_exact': True, 'negative_call_payload_AST_exact': True, 'only_delta': 'original InvalidCommit import and final negative exact type+anchored code', 'physical_test_unchanged': (W / name).read_bytes() == original})
assert receipt['physical_test_unchanged']
(E / 'REMEDY_STATIC1.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt))
