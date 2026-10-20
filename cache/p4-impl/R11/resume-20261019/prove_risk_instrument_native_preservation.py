"""Read-only AST/byte proof for the declared native producer hooks; no imports."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
BASE = HERE / 'risk-instrument-root-baseline/before'
FILES = ('src/trader/admin/ctl/market_source.py', 'src/trader/adapters/binance/market_client.py')


def dump(node):
    return ast.dump(node, include_attributes=False)


def method(tree, owner, name):
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner)
    return next(node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


def assigned(node):
    if isinstance(node, ast.AnnAssign):
        return node.target
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        return node.targets[0]
    return None


def named_assignment(body, name):
    return next(node for node in body if isinstance(assigned(node), ast.Name) and assigned(node).id == name)


def remove_dict_key(node, key):
    assert isinstance(node, ast.Dict)
    found = [i for i, item in enumerate(node.keys) if ast.literal_eval(item) == key]
    assert len(found) == 1
    i = found[0]
    node.keys.pop(i)
    node.values.pop(i)


def risk_test(node):
    return isinstance(node, ast.If) and any(
        isinstance(item, ast.Attribute) and item.attr == 'RISK_LISTING' for item in ast.walk(node.test)
    )


def functions(tree, raw):
    lines = raw.splitlines(keepends=True)
    result = {}

    def visit(body, prefix):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, prefix + (node.name,))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = '.'.join(prefix + (node.name,))
                start = min([node.lineno, *(item.lineno for item in node.decorator_list)]) - 1
                result[name] = b''.join(lines[start:node.end_lineno])
                visit(node.body, prefix + (node.name,))

    visit(tree.body, ())
    return result


results = {}
for name in FILES:
    old_raw = (BASE / name).read_bytes()
    current_raw = (ROOT / name).read_bytes()
    old = ast.parse(old_raw)
    actual = ast.parse(current_raw)
    restored = copy.deepcopy(actual)
    if name.endswith('market_client.py'):
        owner = 'BinanceMarketClient'
        restored.body = [node for node in restored.body
                         if not (isinstance(node, ast.ImportFrom) and node.module == 'trader_domain.market_source')]
        cls = next(node for node in restored.body if isinstance(node, ast.ClassDef) and node.name == owner)
        cls.body = [node for node in cls.body if not (isinstance(node, ast.FunctionDef) and node.name == '_live_risk_terminal')]
        init = method(restored, owner, '__init__')
        keep = []
        removed = []
        for node in init.body:
            target = assigned(node)
            if isinstance(target, ast.Name) and target.id == 'previous_operations':
                removed.append('bound guard local')
            elif isinstance(node, ast.If) and any(isinstance(item, ast.Constant) and item.value == 'a bound native market client cannot be reinitialized' for item in ast.walk(node)):
                removed.append('bound-only guard')
            elif isinstance(target, ast.Attribute) and target.attr in ('_source_operations', '_risk_source_terminal'):
                removed.append(target.attr)
            else:
                keep.append(node)
        assert len(removed) == 4
        init.body = keep
        assert dump(init) == dump(method(old, owner, '__init__'))
        before = method(old, owner, 'fetch_instrument_risk')
        after = method(restored, owner, 'fetch_instrument_risk')
        assert dump(before.args) == dump(after.args)
        assert dump(before.body[0]) == dump(after.body[0])
        assert dump(before.body[1]) == dump(after.body[1])
        attempt = next(node for node in after.body if isinstance(node, ast.Try))
        assert dump(before.body[2]) == dump(attempt.body[0])
        assert dump(before.body[3]) == dump(attempt.body[1])
        assert isinstance(attempt.body[2], ast.Assign) and isinstance(before.body[4], ast.Return)
        assert dump(before.body[4].value) == dump(attempt.body[2].value)
        # Only the validated producer wrapper is reversed after checking all old IO/parser operands.
        after.body = copy.deepcopy(before.body)
        changed = {'BinanceMarketClient.__init__', 'BinanceMarketClient.fetch_instrument_risk'}
        declared = ['one L0 private import', 'bound-only constructor guard and private operations/terminal',
                    'actual risk invocation wrapper around exact old endpoint/read/stamp/parser', 'private live-terminal unwind helper']
    else:
        owner = 'BinanceMarketSource'
        restored.body = [node for node in restored.body if not (
            isinstance(node, ast.ImportFrom) and node.module in (
                'trader.adapters.binance.client', 'trader.adapters.binance.market_client', 'trader_domain.risk_inputs'))]
        imported = next(node for node in restored.body if isinstance(node, ast.ImportFrom) and node.module == 'trader_domain.market_source')
        imported.names = [item for item in imported.names if item.name not in ('OwnedRiskListing', '_RiskListingUpdate')]
        sites = named_assignment(restored.body, '_CALLSITES')
        remove_dict_key(sites.value.args[0], 'BinanceMarketClient.fetch_instrument_risk')
        scope = next(node for node in restored.body if isinstance(node, ast.FunctionDef) and node.name == '_scope_valid')
        remove_dict_key(named_assignment(scope.body, 'dynamic').value, 'risk_listing')
        cls = next(node for node in restored.body if isinstance(node, ast.ClassDef) and node.name == owner)
        new_methods = {'_check_risk_client', '_check_risk_terminal', '_source_validate', '_risk_listing_updates', '_complete_risk_listing'}
        cls.body = [node for node in cls.body if not (isinstance(node, ast.FunctionDef) and node.name in new_methods)]
        init = method(restored, owner, '__init__')
        added_fields = [node for node in init.body if isinstance(assigned(node), ast.Attribute) and assigned(node).attr.startswith('_risk_')]
        assert len(added_fields) == 7
        init.body = [node for node in init.body if node not in added_fields]
        registry = method(restored, owner, '_registry')
        producers = named_assignment(registry.body, 'producers').value
        kinds = named_assignment(registry.body, 'kinds').value
        assert ast.unparse(producers.elts[-1]) == 'self._risk_client'
        assert ast.unparse(kinds.elts[-1]) == 'BinanceMarketClient'
        producers.elts.pop()
        kinds.elts.pop()
        bind = method(restored, owner, 'bind')
        bind.body = [node for node in bind.body if not (
            isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == '_check_risk_client')]
        registered = method(restored, owner, '_registered')
        assert sum(risk_test(node) for node in registered.body) == 1
        registered.body = [node for node in registered.body if not risk_test(node)]
        begin = method(restored, owner, '_source_begin')
        assert sum(risk_test(node) for node in begin.body) == 1
        begin.body = [node for node in begin.body if not risk_test(node)]
        close = next(node for node in begin.body if isinstance(node, ast.If) and ast.unparse(node.test) == 'control is not None')
        old_close = next(node for node in method(old, owner, '_source_begin').body if isinstance(node, ast.If) and ast.unparse(node.test) == 'control is not None')
        assert len(close.body) == 3 and isinstance(close.body[0], ast.Assign)
        assert dump(close.body[0].value) == dump(old_close.body[0].value)
        close.body = copy.deepcopy(old_close.body)
        dispatch = method(restored, owner, '_updates')
        mapping = named_assignment(dispatch.body, 'capture').value
        ix = next(i for i, key in enumerate(mapping.keys) if isinstance(key, ast.Attribute) and key.attr == 'RISK_LISTING')
        mapping.keys.pop(ix)
        mapping.values.pop(ix)
        complete = method(restored, owner, '_source_complete')
        assert sum(risk_test(node) for node in complete.body) == 1
        complete.body = [node for node in complete.body if not risk_test(node)]
        changed = {'_scope_valid', *(owner + '.' + item for item in (
            '__init__', '_registry', 'bind', '_registered', '_source_begin', '_updates', '_source_complete'))}
        declared = ['native imports/one fixed callsite/key', 'seven private capture/held-slot fields',
                    'exact original-function/collaborator validation and active invocation guard',
                    'actual client registry/bind', 'risk-only begin close/complete dispatch',
                    'five new private risk terminal helpers']
    assert dump(restored) == dump(old), name
    original_functions, actual_functions = functions(old, old_raw), functions(actual, current_raw)
    untouched = {key: original_functions[key] == actual_functions[key]
                 for key in original_functions if key not in changed}
    assert all(untouched.values()), [key for key, exact in untouched.items() if not exact]
    results[name] = {'baseline_sha256': hashlib.sha256(old_raw).hexdigest(),
                     'current_sha256': hashlib.sha256(current_raw).hexdigest(),
                     'whole_old_module_AST_exact_after_declared_reversal': True,
                     'other_old_function_bytes_exact': untouched,
                     'declared_changed_functions': sorted(changed), 'declared_edits': declared}
    with (HERE / (Path(name).name + '.risk-instrument-native.diff')).open('x', encoding='utf-8', newline='\n') as stream:
        stream.writelines(difflib.unified_diff(old_raw.decode('utf-8').splitlines(True), current_raw.decode('utf-8').splitlines(True),
                                              fromfile='baseline/' + name, tofile='current/' + name))

api = json.loads((HERE / 'risk-instrument-source-api.json').read_bytes())
genesis = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
           for name, digest in api['genesis_nine_frozen_after'].items()}
assert all(genesis.values())
report = {'status': 'CACHE_AST_AND_FUNCTION_BYTE_PROOF_ONLY_NO_PRODUCT_IMPORT_OR_RUNTIME',
          'files': results, 'genesis_nine_exact': genesis, 'runtime_tests': False}
with (HERE / 'risk-instrument-native-preservation.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(report, stream, indent=2)
    stream.write('\n')
print(json.dumps({'source_proof': results, 'genesis9_exact': True}))
