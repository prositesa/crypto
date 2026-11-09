from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
Q = Path(__file__).parent
BASE = '773b8c329743dedbcea861eb483c9149f09c4fe3'
FILES = [
    'src/trader_domain/market_source.py', 'src/trader/marketdata/candle_store.py',
    'src/trader/marketdata/ingest.py', 'src/trader/admin/ctl/market_source.py',
    'src/trader/admin/ctl/paper_clock_binding.py', 'src/trader/risk/market_source.py',
    'src/trader/sys/service/paper_contract_prices.py',
    'tests/unit/service/test_native_paper_contract_prices.py',
]

def dump(node):
    return ast.dump(node, include_attributes=False)

def nodes(tree, prefix=''):
    result = {}
    for node in getattr(tree, 'body', ()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            result[name] = node
            result.update(nodes(node, name + '.'))
    return result

def blob(path):
    return subprocess.run(['git', 'show', f'{BASE}:{path}'], cwd=R, check=True, capture_output=True).stdout

def target(node, name):
    return any(isinstance(part, ast.Attribute) and part.attr == name for part in ast.walk(node))

def strip_field_assignment(body):
    result = []
    for stmt in body:
        if isinstance(stmt, ast.Assign) and any(target(t, 'contract_price') for t in stmt.targets):
            continue
        if isinstance(stmt, ast.If) and len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Assign) and any(target(t, 'contract_price') for t in stmt.body[0].targets):
            continue
        for _name, value in ast.iter_fields(stmt):
            if isinstance(value, list) and value and all(isinstance(v, ast.stmt) for v in value):
                value[:] = strip_field_assignment(value)
        result.append(stmt)
    return result

def inverse(path, name, node):
    candidate = copy.deepcopy(node)
    if path == FILES[0] and name == '_clone':
        class RemoveKinds(ast.NodeTransformer):
            def visit_Tuple(self, item):
                self.generic_visit(item)
                item.elts = [v for v in item.elts if not (isinstance(v, ast.Name) and v.id in {'OwnedContractPrice', '_SeriesContractPriceUpdate'})]
                return item
        return RemoveKinds().visit(candidate)
    if path == FILES[0] and name == 'OwnedSeries':
        candidate.body = [n for n in candidate.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'contract_price')]
    elif path == FILES[1]:
        if name == '_Frame':
            candidate.body = [n for n in candidate.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id in {'contract_price', 'contract_published'})]
        elif name == 'CandleStore.__init__':
            candidate.body = [n for n in candidate.body if not (isinstance(n, ast.If) and 'PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED' in dump(n)) and not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute) and n.target.attr in {'_source_raw_contract', '_source_contract_terminal'})]
        elif name in {'CandleStore.track', 'CandleStore.add_history', 'CandleStore.request_recheck', 'CandleStore.complete'}:
            candidate.body = strip_field_assignment(candidate.body)
        elif name == 'CandleStore._take_closed':
            block = next(n for n in candidate.body if isinstance(n, ast.Try))
            assert '_CONTRACT_CANDLE_ROLES' in dump(block.body[-3])
            assert isinstance(block.body[-2], ast.If)
            assert isinstance(block.body[-1], ast.Expr)
            del block.body[-3:]
        elif name == 'CandleStore.on_kline':
            assert isinstance(candidate.body[-1], ast.Try)
            assert '_CONTRACT_CANDLE_LOOKUPS' in dump(candidate.body[-4])
            added = candidate.body[-1]
            assert not added.handlers and added.finalbody
            forming = added.body[1]
            assert isinstance(forming, ast.If)
            assert 'frame' in dump(forming.body[-2]) and isinstance(forming.body[-2], ast.If)
            del forming.body[-2]
            candidate.body = candidate.body[:-4] + added.body
    elif path == FILES[2]:
        if name == 'FrameIngest.__init__':
            assert isinstance(candidate.body[-2], ast.If)
            assert isinstance(candidate.body[-1], ast.AnnAssign)
            del candidate.body[-2:]
        elif name == 'FrameIngest.handle':
            case = next(n for n in ast.walk(candidate) if isinstance(n, ast.match_case) and isinstance(n.pattern, ast.MatchClass) and isinstance(n.pattern.cls, ast.Name) and n.pattern.cls.id == 'KlineEvent')
            assert len(case.body) == 6 and isinstance(case.body[4], ast.Try)
            call = case.body[4].body[0]
            assert isinstance(call, ast.Expr) and isinstance(call.value, ast.Call)
            assert isinstance(call.value.args[1], ast.Name) and call.value.args[1].id == 'receipt'
            call.value.args[1] = ast.parse('Receipt.from_frame(frame)', mode='eval').body
            case.body = [case.body[0], call, case.body[-1]]
    elif path == FILES[3]:
        if name == '_scope_valid':
            dynamic = next(n.value for n in candidate.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict) and any(isinstance(t, ast.Name) and t.id == 'dynamic' for t in n.targets))
            index = next(i for i, k in enumerate(dynamic.keys) if isinstance(k, ast.Constant) and k.value == 'contract_price')
            del dynamic.keys[index]
            del dynamic.values[index]
        elif name == 'BinanceMarketSource._series_updates':
            assert 'CandleStore.on_kline.contract_price' in dump(candidate.body[0])
            del candidate.body[0]
        elif name == 'BinanceMarketSource._series':
            assert isinstance(candidate.body[-1], ast.Return)
            assert isinstance(candidate.body[-2], ast.If)
            assert isinstance(candidate.body[-3], ast.Assign)
            del candidate.body[-3:-1]
            call = candidate.body[-1].value
            assert isinstance(call, ast.Call) and isinstance(call.args[-1], ast.Name) and call.args[-1].id == 'price'
            call.args.pop()
    elif path == FILES[5] and name == '_changed':
        assert '_SeriesContractPriceUpdate' in dump(candidate.body[1])
        del candidate.body[1]
    return candidate

proof = {'grade':'SOURCE_AND_TEST_STATIC_PREPARATION_ONLY', 'base':BASE, 'files':[], 'changed_nodes':[], 'inverses':[], 'native':'ALL8_UNRUN', 'cache_owner':str(R)}
unchanged_functions = 0
for relative in FILES:
    raw = (W/relative).read_bytes()
    tree = ast.parse(raw.decode('utf-8'), filename=relative)
    entry = {'path':relative, 'sha256':hashlib.sha256(raw).hexdigest()}
    if relative not in FILES[-2:]:
        old_raw = blob(relative)
        old = nodes(ast.parse(old_raw.decode('utf-8')))
        now = nodes(tree)
        for name, previous in old.items():
            assert name in now, (relative, name, 'removed')
            current = now[name]
            if dump(previous) == dump(current):
                unchanged_functions += isinstance(previous, (ast.FunctionDef, ast.AsyncFunctionDef))
                continue
            if isinstance(previous, ast.ClassDef) and name not in {'OwnedSeries', '_Frame'}:
                continue  # Individual original methods are verified independently below.
            restored = inverse(relative, name, current)
            assert dump(restored) == dump(previous), (relative, name, 'inverse differs')
            proof['changed_nodes'].append(relative + ':' + name)
            proof['inverses'].append({'path':relative, 'node':name, 'restored_AST_sha256':hashlib.sha256(dump(restored).encode()).hexdigest(), 'original_AST_exact':True})
        if relative == FILES[4]:
            assert raw.startswith(old_raw.rstrip() + b'\n')
            entry['original_whole_byte_prefix_exact'] = True
        entry['baseline_sha256'] = hashlib.sha256(old_raw).hexdigest()
    proof['files'].append(entry)

test = ast.parse((W/FILES[-1]).read_text(encoding='utf-8'))
child = next(n.value.value for n in test.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_PREIMPORT_CLOCK_CONTROL' for t in n.targets))
compile(child, '<fixed-native-child>', 'exec')  # Compilation ONLY, not product imports or execution.
tests = [n for n in test.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
assert len(tests) == 3
assert 'parents[3]' in (W/FILES[-1]).read_text(encoding='utf-8')
parameters = []
for n in ast.walk(test):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize':
        names = ast.literal_eval(n.args[0])
        assert 'request' not in [v.strip() for v in names.split(',')]
        parameters.append({'names': names, 'values': ast.literal_eval(n.args[1])})
proof['unchanged_old_function_nodes'] = unchanged_functions
proof['literal_selectors'] = [FILES[-1]+'::'+n.name for n in tests]
proof['parameters'] = parameters
proof['case_count'] = 1 + sum(len(row['values']) for row in parameters)
assert proof['case_count'] == 8
proof['raw_read_contract'] = 'Original same decoder event/Receipt/frame/active IngestSource; distinct scalar scope. Witness retains original price identity/body and existing CANDLE_BINDING fence stamp, not unrelated governing/Root pointer. No history-copy/tick, no price restamp, age/default/math/grant change.'
proof['test_limits'] = 'Actual SystemClock/real GR1/native PaperClock/Source and max1500 closed-history scenario; synthetic external peer DATA only. Five isolated native interpreter controls import real packages and preserve original unissued-owner refusal. ALL native8 UNRUN; no timing/priceProtect/whole phase acceptance.'
out = Q/'SOURCE_AND_TEST_PROOF_E11.json'
out.write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'old_function_nodes_exact':unchanged_functions,'inverses':len(proof['inverses']),'new_cases':proof['case_count']}, indent=2))
