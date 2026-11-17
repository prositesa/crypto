from pathlib import Path
import ast
import copy
import hashlib
import json

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
SOURCE = 'src/trader/admin/ctl/market_source.py'
TEST = 'tests/unit/ctl/test_stage_a_wiring.py'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def xp(path):
    value = str(path)
    return path if value.startswith('\\\\?\\') else Path('\\\\?\\' + value.replace('/', '\\'))

def read(path):
    return xp(path).read_bytes()

def save(name, value):
    path = xp(E / name)
    assert not path.exists(), str(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def dump(node):
    return ast.dump(node, include_attributes=False)

before = read(E / 'original' / SOURCE)
after = read(E / 'candidate' / SOURCE)
held_test = read(E / 'held' / TEST)
assert sha(before) == 'f2ff92b46ea4c376096ca627e5ffe9b31a38ee47528a483030e850585d5d75da'
assert sha(after) == 'a07cf40e0deb6d82af7a1d2aee6c8d1b6a233a3796169796e8329e9d49ba026b'
assert sha(held_test) == '97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'
assert read(W / SOURCE) == before
assert read(W / TEST) == held_test
inverses = [
    ('            cast("FunctionType", globals()[name]).__code__,\n            cast("FunctionType", globals()[name]).__globals__,\n        )\n        for name in (\n            "_nq_root_context",',
     '            cast("FunctionType", globals()[name]).__code__,\n        )\n        for name in (\n            "_nq_root_context",'),
    ('        operation\n        for name, operation, _code, _owner in root_helpers\n        if name == "_native_bundle_values"',
     '        operation for name, operation, _code in root_helpers if name == "_native_bundle_values"'),
    ('                or operation.__globals__ is not owner\n                for name, operation, code, owner in root_helpers',
     '                or operation.__globals__ is not namespace\n                for name, operation, code in root_helpers'),
]
restored = after.decode('utf-8')
for new, old in inverses:
    assert restored.count(new) == 1
    restored = restored.replace(new, old)
assert restored.encode('utf-8') == before
old_tree = ast.parse(before)
new_tree = ast.parse(after)
copy_tree = copy.deepcopy(new_tree)
changed = {'row': 0, 'native_values': 0, 'guard': 0}
for node in ast.walk(copy_tree):
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'root_helpers':
        row = node.value.args[0].elt
        assert isinstance(row, ast.Tuple) and len(row.elts) == 4
        assert isinstance(row.elts[-1], ast.Attribute) and row.elts[-1].attr == '__globals__'
        row.elts.pop()
        changed['row'] += 1
    if isinstance(node, ast.GeneratorExp):
        for gen in node.generators:
            if isinstance(gen.iter, ast.Name) and gen.iter.id == 'root_helpers':
                assert isinstance(gen.target, ast.Tuple) and len(gen.target.elts) == 4
                tail = gen.target.elts.pop()
                if tail.id == '_owner':
                    changed['native_values'] += 1
                else:
                    assert tail.id == 'owner'
                    assert isinstance(node.elt, ast.BoolOp) and len(node.elt.values) == 3
                    last = node.elt.values[-1]
                    assert isinstance(last, ast.Compare) and isinstance(last.comparators[0], ast.Name)
                    assert last.comparators[0].id == 'owner'
                    last.comparators[0].id = 'namespace'
                    changed['guard'] += 1
assert changed == {'row': 1, 'native_values': 1, 'guard': 1}
assert dump(copy_tree) == dump(old_tree)
compile(after, SOURCE, 'exec')
compile(held_test, TEST, 'exec')
old_top = {node.name: dump(node) for node in old_tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
new_top = {node.name: dump(node) for node in new_tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
assert old_top.keys() == new_top.keys()
changed_top = [name for name in old_top if old_top[name] != new_top[name]]
assert changed_top == ['_make_contract_source_context']
old_factory = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == '_make_contract_source_context')
new_factory = next(node for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name == old_factory.name)
def assignment(factory, name):
    return next(node for node in factory.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets))
old_names = assignment(old_factory, 'root_helpers').value.args[0].generators[0].iter
new_names = assignment(new_factory, 'root_helpers').value.args[0].generators[0].iter
assert dump(old_names) == dump(new_names)
assert len(new_names.elts) == 20
assert [item.value for item in new_names.elts].count('_market_blocked') == 1
assert dump(assignment(old_factory, 'candle_observation_helpers')) == dump(assignment(new_factory, 'candle_observation_helpers'))
# Existing direct consumers retain identical source AST and indices.
def indexed_consumers(tree):
    return [dump(node) for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Subscript) and 'root_helpers' in dump(node.func)]
assert indexed_consumers(old_tree) == indexed_consumers(new_tree)
# The inverse includes the entire original factory and complete module, so all public bodies/guards/ABIs remain exact.
test_tree = ast.parse(held_test)
tests = [node for node in test_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_')]
case_count = 0
for node in tests:
    multiplier = 1
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            names = ast.literal_eval(dec.args[0])
            names = [item.strip() for item in names.split(',')] if isinstance(names, str) else names
            assert 'request' not in names, node.name
            values = dec.args[1]
            assert isinstance(values, (ast.List, ast.Tuple)), node.name
            multiplier *= len(values.elts)
    case_count += multiplier
assert len(tests) == 47 and case_count == 101
healthy = 'test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication'
negative = 'test_original_completeness_accessor_refuses_donated_callbacks_before_dispatch'
assert healthy in {node.name for node in tests}
neg_node = next(node for node in tests if node.name == negative)
params = ast.literal_eval(neg_node.decorator_list[0].args[1])
assert 'blocked-alias' in params and 'blocked-code' in params
assert 'CANDLE_COMPLETENESS_DONOR_RAN' in ast.unparse(neg_node)
assert 'world.repository._capture_root() is root' in ast.unparse(neg_node)
assert 'world.source.series_completeness(BTC, Timeframe.H1) == original' in ast.unparse(neg_node)
selectors = {
    'primary_healthy_selector': f'{TEST}::{healthy}',
    'primary_case_count': 1,
    'existing_affected_negative_selectors': [f'{TEST}::{negative}[blocked-alias]', f'{TEST}::{negative}[blocked-code]'],
    'negative_case_count': 2,
    'new_test_count': 0,
    'new_case_count': 0,
    'test_sha256': sha(held_test),
    'all_original_test_functions': len(tests),
    'all_original_literal_cases': case_count,
    'reserved_request_parameters': 0,
    'runtime': 'UNRUN',
}
save('SELECTORS_AST_PREFLIGHT.json', selectors)
proof = {
    'before': sha(before), 'after': sha(after),
    'whole_raw_inverse': True, 'whole_ast_inverse': True,
    'inverse_exact_strings': [{'new': new, 'original': old} for new, old in inverses],
    'ast_inverse_edits': changed,
    'only_changed_top_definition': changed_top,
    'top_definitions_count': len(old_top),
    'root_helper_count': 20, 'root_helper_names_unchanged': True,
    'private_row_arity': {'before': 3, 'after': 4},
    'private_destructuring_sites': 2,
    'all_indexed_direct_consumers_unchanged': True,
    'sibling_full8_candle_observation_helpers_ast_unchanged': True,
    'public_class_bodies_signatures_callbacks_terminal_and_owned_series_unchanged': True,
    'all_other_guard_arms_and_order_restored_by_exact_inverse': True,
    'test_raw_held': sha(held_test),
    'all47_test_function_AST_and_assertions_unchanged': True,
    'compile_only': True, 'product_imports': False, 'runtime': 'UNRUN', 'Mypy': 'UNRUN',
    'physical_source_and_test_before_after_unchanged': True,
    'limits': 'Bounded source correction only; no runtime or whole-phase qualification.',
}
save('SOURCE_SCOPE_PROOF.json', proof)
print(json.dumps({'SOURCE_SCOPE_PROOF.json': sha(read(E/'SOURCE_SCOPE_PROOF.json')), 'SELECTORS_AST_PREFLIGHT.json': sha(read(E/'SELECTORS_AST_PREFLIGHT.json')), 'old47_cases': case_count}, indent=2))
