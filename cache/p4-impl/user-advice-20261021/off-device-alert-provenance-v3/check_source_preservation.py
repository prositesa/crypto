import ast
import hashlib
import json
from pathlib import Path

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p4-impl/user-advice-20261021/off-device-alert-provenance-v3/")
REL = 'src/trader/config/keys.py'
NAMES = ('NOTIFY_TELEGRAM_ENABLED', 'NOTIFY_EMAIL_ENABLED', 'NOTIFY_OFFPC_ACCEPTED')
before = (BASE / 'before' / REL).read_bytes()
after = (BASE / 'candidate' / REL).read_bytes()
old, new = ast.parse(before), ast.parse(after)
changes = []
for tree, expected_side in ((old, 'before'), (new, 'after')):
    found = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in NAMES:
            assert isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == 'bool_key'
            keywords = {k.arg: k for k in node.value.keywords}
            assert isinstance(keywords['default'].value, ast.Constant) and keywords['default'].value.value is False
            literal = keywords['source'].value
            assert isinstance(literal, ast.Constant) and isinstance(literal.value, str)
            found[node.target.id] = literal.value
            literal.value = '<AUTHORIZED_PROVENANCE_ONLY>'
    assert set(found) == set(NAMES)
    changes.append({expected_side: found})
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
definitions = lambda tree, raw: {(type(n).__name__, n.name, n.lineno): ast.get_source_segment(raw.decode(), n) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert definitions(ast.parse(before), before) == definitions(ast.parse(after), after)
result = {'schema': 'notify-provenance-static-ast/v1', 'status': 'PASS', 'sha256_before': hashlib.sha256(before).hexdigest(), 'sha256_after': hashlib.sha256(after).hexdigest(), 'source_literal_changes': changes, 'normalized_module_ast_equal': True, 'all_old_definitions_source_equal': True, 'defaults_false_unchanged': True, 'product_imports': False, 'functional_tests': False}
out = BASE / 'ast-preservation-receipt.json'
with out.open('x', encoding='utf-8', newline='\n') as f:
    json.dump(result, f, indent=2)
    f.write('\n')
print(json.dumps({'status': 'PASS', 'receipt': str(out)}))
