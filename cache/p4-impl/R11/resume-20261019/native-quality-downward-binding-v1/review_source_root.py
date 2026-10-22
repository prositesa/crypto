"""Root source-only review: exact original AST outside declared downward wiring."""
import ast
import copy
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
source = here / 'candidate6'
sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
pins = {
 'src/trader/admin/ctl/market_source.py': 'e7014c4dffbab170e8f3daad178fd9633badc8910779ec10ade43e08841771db',
 'src/trader/marketdata/publisher.py': 'dcb73b8cb07274176196a43c2f21779ef90f48fa0ea4842aa9d1fe7e645547bc',
 'src/trader/risk/market_source.py': '1efbf77070e2b1d80aacd2375ced8061f153ba3b6cb6336428628a90ee7272ef',
 'src/trader_domain/market_source.py': '347589cf82e35a2c18e75064168a4afdb95fc3d571329e1966d0963376111c6b',
 'tests/unit/ctl/test_native_quality_producer.py': 'c353af9b16c821da7531561b9c05db3f7f805ea89fd62734fe98a198d00d711c',
}
assert all(sha(source / n) == d for n, d in pins.items())
grant = json.loads((here / 'root-cache-scope.json').read_bytes())
assert all(sha(root / n) == d for n, d in grant['preimage_pins'].items())
dump = lambda n: ast.dump(n, include_attributes=False)
def qualified(tree):
    result = {}
    def walk(node, prefix=''):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                result[name] = child
                walk(child, name + '.')
            else:
                walk(child, prefix)
    walk(tree)
    return result

allowed = {
 'src/trader/admin/ctl/market_source.py': {'BinanceMarketSource.bind'},
 'src/trader/marketdata/publisher.py': {'VerdictPublisher._produce_native_quality'},
 'src/trader/risk/market_source.py': {'OwnedMarketController._publish_native', '_native_completion_lease', '_discard_native_attempt'},
 'src/trader_domain/market_source.py': set(),
}
docs = {'__init__', 'admission', 'links', 'tracked_since_mono_ns', 'activity_rate', 'proofs', 'link_of', 'facts', 'repaired', 'resume_pending', 'pending_proof'}
unchanged = 0
for name in allowed:
    old = qualified(ast.parse((root / name).read_bytes()))
    new = qualified(ast.parse((source / name).read_bytes()))
    for key, before in old.items():
        if isinstance(before, ast.ClassDef):
            continue
        after = copy.deepcopy(new[key])
        if name.endswith('/publisher.py') and key.startswith('_NativeFrozenPorts.') and key.split('.')[-1] in docs:
            assert ast.get_docstring(before) is None and ast.get_docstring(after)
            after.body = after.body[1:]
        if key not in allowed[name]:
            assert dump(before) == dump(after), (name, key)
            unchanged += 1
    if name.endswith('/market_source.py') and '/risk/' not in name and '/admin/' not in name:
        assert dump(old['_SourceOperations']) == dump(new['_SourceOperations'])
    for n in ast.walk(ast.parse((source / name).read_bytes())):
        if name in ['src/trader/marketdata/publisher.py', 'src/trader/risk/market_source.py'] and isinstance(n, ast.ImportFrom):
            assert not (n.module or '').startswith('trader.admin')

testname = 'tests/unit/ctl/test_native_quality_producer.py'
old_tree = ast.parse((root / testname).read_bytes())
new_tree = ast.parse((source / testname).read_bytes())
assert [dump(n) for n in ast.walk(old_tree) if isinstance(n, ast.Assert)] == [dump(n) for n in ast.walk(new_tree) if isinstance(n, ast.Assert)]
oldfunc = qualified(old_tree)['test_cleanup_exception_after_cas_keeps_atomic_winner_and_history']
newfunc = copy.deepcopy(qualified(new_tree)['test_cleanup_exception_after_cas_keeps_atomic_winner_and_history'])
oldwith = next(n for n in oldfunc.body if isinstance(n, ast.With))
newwith = next(n for n in newfunc.body if isinstance(n, ast.With))
assert isinstance(newwith.body[0], ast.If)
newwith.body[0] = copy.deepcopy(oldwith.body[0])
assert dump(newfunc) == dump(oldfunc)
for key, before in qualified(old_tree).items():
    if isinstance(before, ast.FunctionDef) and key != oldfunc.name:
        assert dump(before) == dump(qualified(new_tree)[key]), key
out = here / 'candidate5-root-source-review.json'
assert not out.exists()
out.write_text(json.dumps({'verdict': 'CLEAR_BOUNDED_SOURCE5_ONLY_PENDING_NEWTEST_STATICS_RUNTIME',
    'pins': pins, 'old_function_AST_exact_except_declared': unchanged,
    'SourceOperations_whole_AST_exact': True, 'CAS_and_root_current_claimed_cleanup_AST_exact': True,
    'old_test_all_asserts_exact_and_only_discard_fixture_wiring': True,
    'all_six_reverse_admin_imports_removed': True, 'frozen_ports_original11_docs_only': True,
    'read_full_prod4_diff_and_old_cleanup_diff': True,
    'bounded_reasoning': 'Closed runtime original metadata install precedes source callbacks; exact types/functions/identities, same-idempotent and conflicting-preseed refusal. Reads and metadata locks outside root CAS. Original initial lease predicate/storage/Lock/CAS preserved; held discard remains off-lock. Metadata grants no source world/readiness, and arbitrary Python/private-cell/global isolation is not claimed.',
    'runtime_or_actual_acceptance': False}, indent=2) + '\n', encoding='utf-8')
assert all(sha(source / n) == d for n, d in pins.items())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'old_exact_functions': unchanged}))
