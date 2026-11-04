import ast
import hashlib
import json
from pathlib import Path

base = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure')
source = base / 'p6-main84-failed15-fixtures-20261104/repair-five-v2/root-final-two/frozen_final2_router.py'
target = base / 'p6-main84-failed15-fixtures-20261104/repair-five-v2/root-final-two/frozen_owner_two_router.py'
text = source.read_text(encoding='utf-8')
tree = ast.parse(text)
node = next(node for node in tree.body if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) and node.test.left.id == 'selectors')
selector = 'tests/unit/service/test_brain_status_listener.py::test_real_production_factory_same_owner_order_and_all_owners_released_even_on_swap'
lines = text.splitlines(keepends=True)
lines[node.lineno - 1:node.end_lineno] = [f'assert selectors == {[selector]!r}\n']
result = ''.join(lines)
assert not target.exists()
target.write_text(result, encoding='utf-8')
original_functions = [ast.dump(item) for item in tree.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))]
new_functions = [ast.dump(item) for item in ast.parse(result).body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))]
assert original_functions == new_functions
proof = {'scope': [selector], 'expected_parameter_cases': 2, 'reason': 'SAME independent review found actual live installation _sample caller consumes changed installed_snapshot DATA fixture', 'all_runner_functions_AST_identical': True, 'only_top_level_selector_allowlist_changed': True, 'base_sha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'runner_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'production_policy_resources_commands_unchanged': True}
(target.parent / 'OWNER-TWO-PREFLIGHT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
