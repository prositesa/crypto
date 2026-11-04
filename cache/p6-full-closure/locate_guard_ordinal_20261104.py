from pathlib import Path
import ast
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/p5-admin-risk-status-current1')
path = root / 'source/tests/unit/ctl/test_native_guard_policy_binding.py'
total = 0
for node in ast.parse(path.read_text(encoding='utf-8')).body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert len(decorator.args) >= 2 and isinstance(decorator.args[1], (ast.List, ast.Tuple))
            count *= len(decorator.args[1].elts)
    if total <= 74 < total + count:
        print(json.dumps({'inferred_function': node.name, 'ordinal_start': total + 1, 'case_count': count, 'line': node.lineno, 'all_literal_parameter_names_not_request': all(not (isinstance(item, ast.Constant) and item.value == 'request') for decorator in node.decorator_list for item in ast.walk(decorator))}))
    total += count
print(json.dumps({'AST_case_count': total, 'native_collected_file_count': 91, 'exact_counts_match': total == 91}))
