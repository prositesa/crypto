from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-core-healthz'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-healthz-author-v1'
source = (W / 'src/trader_dash/core.py').read_text(encoding='utf-8')
tests = (W / 'tests/architecture/test_tripwires.py').read_text(encoding='utf-8')
tree = ast.parse(source)
client = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'PortalCoreClient')
health = next(n for n in client.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'health')
assert health.end_lineno is not None
lines = source.splitlines(keepends=True)
span = ''.join(lines[health.lineno-1:health.end_lineno])
test = next(n for n in ast.parse(tests).body if isinstance(n, ast.FunctionDef) and n.name == 'test_portal_health_third_owned_channel_refuses_same_raw_mutants')
rep = next(n.value for n in test.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'replacements' for t in n.targets))
payloads = ast.literal_eval(rep)
deco = next(n for n in test.decorator_list if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize')
assert ast.literal_eval(deco.args[0]) == 'fault'
faults = ast.literal_eval(deco.args[1])
assert faults == list(payloads)
assert 'request' not in [ast.literal_eval(deco.args[0])]
rows = []
for fault, (before, after) in payloads.items():
    count = span.count(before)
    assert count == (2 if fault == 'closed_owner' else 1), (fault, count)
    changed_span = span.replace(before, after, 1)
    assert changed_span.replace(after, before, 1) == span
    changed = ''.join(lines[:health.lineno-1]) + changed_span + ''.join(lines[health.end_lineno:])
    compile(ast.parse(changed), '<AST_ONLY_LITERAL_MUTANT>', 'exec')
    rows.append({'fault': fault, 'matches': count, 'inverse_exact': True, 'parse_compile_ast_only': True, 'changed_source_sha256': hashlib.sha256(changed.encode('utf-8')).hexdigest()})
out = E / 'NEW_ARCHITECTURE_LITERAL_MUTANTS.json'
assert not out.exists()
d = {'status': 'LITERAL_AST_PARSE_INVERSE_ONLY_NOT_CONTEXT_CALLBACK_NOT_SCANNER_NOT_PYTEST', 'core_sha256': hashlib.sha256(source.encode('utf-8')).hexdigest(), 'architecture_sha256': hashlib.sha256(tests.encode('utf-8')).hexdigest(), 'cases': rows, 'count': len(rows), 'runtime_product_imports': False}
out.write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'count': len(rows)}, indent=2))
