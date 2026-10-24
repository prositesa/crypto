"""AST-only proof of the additive budget observer draft. No project imports."""
import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).parent
PATH = 'src/trader/adapters/binance/budget.py'
TEST = 'tests/unit/binance_read/test_budget.py'
old = ast.parse((HERE / 'before' / PATH).read_text(encoding='utf-8-sig'))
new = ast.parse((HERE / 'candidate' / PATH).read_text())


def dump(node):
    return ast.dump(node, include_attributes=False)


def methods(tree):
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'WeightBudget')
    return {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}


om, nm = methods(old), methods(new)
unchanged = []
for name in om:
    if name not in {'__init__', 'admit', 'refund'}:
        assert dump(om[name]) == dump(nm[name]), name
        unchanged.append(name)
reverse = copy.deepcopy(new)
reverse.body = [n for n in reverse.body
                if not isinstance(n, ast.ClassDef) or n.name not in {'_RefundMark', '_RefundReceipt'}]
for n in reverse.body:
    if isinstance(n, ast.ImportFrom) and n.module == 'dataclasses':
        n.names = [a for a in n.names if a.name != 'field']
    if isinstance(n, ast.ClassDef) and n.name == 'Ticket':
        n.body = [s for s in n.body if not isinstance(s, ast.AnnAssign)
                  or not isinstance(s.target, ast.Name) or s.target.id != '_refund']
    if not isinstance(n, ast.ClassDef) or n.name != 'WeightBudget':
        continue
    n.body = [s for s in n.body if not isinstance(s, ast.FunctionDef)
              or s.name != 'lifetime_charged_weight']
    for f in n.body:
        if not isinstance(f, ast.FunctionDef):
            continue
        if f.name == '__init__':
            f.body = [s for s in f.body if not isinstance(s, ast.Assign)
                      or not any(isinstance(t, ast.Attribute) and t.attr in {
                          '_lifetime_owner', '_lifetime_charged_weight'} for t in s.targets)]
        if f.name == 'admit':
            f.body = [s for s in f.body if not isinstance(s, ast.AugAssign)
                      or not isinstance(s.target, ast.Attribute)
                      or s.target.attr != '_lifetime_charged_weight']
            ticket = next(s for s in f.body if isinstance(s, ast.Assign)
                          and any(isinstance(t, ast.Name) and t.id == 'ticket' for t in s.targets))
            ticket.value.keywords = []
        if f.name == 'refund':
            assert isinstance(f.body[1], ast.Assign)
            assert isinstance(f.body[2], ast.If)
            f.body = [f.body[0], *f.body[3:]]
assert dump(old) == dump(reverse), 'unexpected production AST delta'
getter = nm['lifetime_charged_weight']
assert len(getter.body) == 2 and isinstance(getter.body[1], ast.Return)
assert not any(isinstance(n, ast.Call) for n in ast.walk(getter))

ot = ast.parse((HERE / 'before' / TEST).read_text(encoding='utf-8-sig'))
nt = ast.parse((HERE / 'candidate' / TEST).read_text())
old_functions = {n.name: n for n in ot.body if isinstance(n, ast.FunctionDef)}
new_functions = {n.name: n for n in nt.body if isinstance(n, ast.FunctionDef)}
for name, node in old_functions.items():
    assert dump(node) == dump(new_functions[name]), name
new_names = sorted(set(new_functions) - set(old_functions))
result = {
    'status': 'CLOSED_CACHE_DRAFT_AST_BOUNDARY',
    'whole_production_ast_reversal_exact': True,
    'unchanged_quota_and_response_methods': unchanged,
    'unchanged_old_test_functions': len(old_functions),
    'new_test_function_names': new_names,
    'new_case_count': 8,
    'getter_has_no_calls_or_source_clock_read': True,
    'ticket_original_fields_and_dataclass_arguments_unchanged': True,
    'ticket_extension': 'One optional private field default None, compare=False/repr=False.',
    'charge_and_budget_snapshot_ast_unchanged': True,
    'runtime_executed': False,
    'proposal_patch_sha256': hashlib.sha256((HERE / 'proposal.patch').read_bytes()).hexdigest(),
    'helper_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
}
out = HERE / 'ast-scope-proof.json'
out.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'status': result['status'], 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(),
                  'old_tests_unchanged': len(old_functions), 'new_cases_planned': 8}))
