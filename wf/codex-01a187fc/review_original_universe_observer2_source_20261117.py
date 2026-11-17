"""Independent finite stdlib source proof; does not import or execute product/tests."""
from pathlib import Path
import ast
import copy
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
D = Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\original-universe-producer-observer2-test1-v1')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
freeze_raw = (D / 'SOURCE_FREEZE.json').read_bytes()
assert sha(freeze_raw) == 'd3d89c9659032456e18e9edab4d201c7009c0070ab40d8267d4b3b61e38e5ee3'
freeze = json.loads(freeze_raw)
assert len(freeze['delivery']) == 1
item = freeze['delivery'][0]
assert item['logical_path'] == 'tests/unit/service/test_default_paper_execution.py'
candidate_path = D / 'candidate' / item['logical_path']
candidate = candidate_path.read_bytes()
original = (W / item['logical_path']).read_bytes()
assert sha(candidate) == item['sha256'] == 'b921b308bbfdd5638090be2e6ce073f4e3e847defeb2dab764fae6d779a9a345'
assert sha(original) == item['before_sha256'] == '5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'
evidence = {}
for name, row in freeze['evidence'].items():
    raw = (D / name).read_bytes()
    assert sha(raw) == row['sha256'] and len(raw) == row['bytes'], name
    evidence[name] = sha(raw)
old = ast.parse(original.decode('utf-8'))
new = ast.parse(candidate.decode('utf-8'))
projected = copy.deepcopy(new)
added_imports = {'_asyncio', '_thread', 'trader.adapters.binance.market_client', 'trader.marketdata.refresh', 'trader.marketdata.universe', 'trader_domain.market_ports'}
projected.body = [n for n in projected.body if not (isinstance(n, ast.Import) and any(a.name in added_imports for a in n.names)) and not (isinstance(n, ast.ImportFrom) and n.module in added_imports) and not (isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in ('_OriginalUniverseProducerObservation', '_observe_original_universe_producers'))]
for n in ast.walk(projected):
    if isinstance(n, ast.ImportFrom) and n.module == 'contextlib':
        n.names = [a for a in n.names if a.name != 'suppress']
    elif isinstance(n, ast.ImportFrom) and n.module == 'types':
        n.names = [a for a in n.names if a.name == 'FunctionType']
    elif isinstance(n, ast.ImportFrom) and n.module == 'trader.marketdata.session':
        n.names = [a for a in n.names if a.name == 'MarketHub']
    elif isinstance(n, ast.ImportFrom) and n.module == 'collections.abc':
        n.names = [a for a in n.names if a.name != 'Callable']
test_name = 'test_actual_service_primary_submit_has_original_answer_and_unchanged_parent'
selected = next(n for n in projected.body if isinstance(n, ast.FunctionDef) and n.name == test_name)
scenario = next(n for n in selected.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'scenario')
outer = scenario.body[0]
assert isinstance(outer, ast.AsyncWith)
wrapper = outer.body[0]
assert isinstance(wrapper, ast.With) and len(wrapper.items) == 1
assert isinstance(wrapper.items[0].context_expr, ast.Call) and wrapper.items[0].context_expr.func.id == '_observe_original_universe_producers'
assert len(wrapper.body) == 1 and isinstance(wrapper.body[0], ast.Expr) and isinstance(wrapper.body[0].value, ast.Await)
outer.body[:1] = wrapper.body
assert ast.dump(projected, include_attributes=False) == ast.dump(old, include_attributes=False)
helper_start = candidate.index(b'class _OriginalUniverseProducerObservation:')
helper_end = candidate.index(b'@asynccontextmanager', helper_start)
unwrapped = candidate[:helper_start] + candidate[helper_end:]
for before, after in (
    (b'import _asyncio\nimport _thread\n', b''),
    (b'from contextlib import asynccontextmanager, contextmanager, nullcontext, suppress', b'from contextlib import asynccontextmanager, contextmanager, nullcontext'),
    (b'from types import BuiltinFunctionType, CodeType, FunctionType, MemberDescriptorType', b'from types import FunctionType'),
    (b'from trader.adapters.binance.market_client import BinanceMarketClient\n', b''),
    (b'from trader.marketdata.refresh import UniverseRefresher\n', b''),
    (b'from trader.marketdata.session import MarketHub, MarketSession', b'from trader.marketdata.session import MarketHub'),
    (b'from trader.marketdata.universe import UniverseTracker, UniverseUpdate\n', b''),
    (b'from trader_domain.market_ports import MarketRestError, MarketRestFault\n', b''),
    (b'from collections.abc import AsyncIterator, Callable, Iterator', b'from collections.abc import AsyncIterator, Iterator'),
    (b'            with _observe_original_universe_producers(owner):\n                await service.start_execution()', b'            await service.start_execution()'),
):
    assert unwrapped.count(before) == 1, before
    unwrapped = unwrapped.replace(before, after)
# Helper insertion consumed the original two blank lines after the TYPE_CHECKING block.
if unwrapped != original:
    unwrapped = unwrapped.replace(b'from trader.store.connection import WriterConnection\n\n\n@asynccontextmanager', b'from trader.store.connection import WriterConnection\n\n\n@asynccontextmanager')
assert unwrapped == original
tests = [n for n in old.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_')]
count = 0
for node in tests:
    cases = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            names = ast.literal_eval(decorator.args[0])
            assert 'request' not in ({v.strip() for v in names.split(',')} if isinstance(names, str) else set(names))
            cases *= len(ast.literal_eval(decorator.args[1]))
    count += cases
assert len(tests) == 27 and count == 43
source_proof = json.loads((D / 'SOURCE_PROOF.json').read_bytes())
for name, expected in source_proof['product_context'].items():
    assert sha((W / name).read_bytes()) == expected
compile(new, item['logical_path'], 'exec')
assert candidate_path.read_bytes() == candidate and (D / 'SOURCE_FREEZE.json').read_bytes() == freeze_raw
report = {'freeze_sha256': sha(freeze_raw), 'candidate_sha256': sha(candidate), 'original_sha256': sha(original), 'independent_whole_AST_inverse': True, 'independent_whole_RAW_inverse': True, 'old_functions': len(tests), 'old_literal_cases': count, 'request_absent': True, 'actual_product_context': source_proof['product_context'], 'evidence_pins_verified': evidence, 'mode': 'READONLY_STDLIB_AST_COMPILE_NO_IMPORT_NO_RUNTIME_NO_RUFF_REPLAY'}
out = D / 'independent-observer2-review-v1'
out.mkdir(exist_ok=False)
encoded = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
with (out / 'INDEPENDENT_SCOPE_PROOF.json').open('xb') as file:
    file.write(encoded)
print(json.dumps({'proof': str(out / 'INDEPENDENT_SCOPE_PROOF.json'), 'sha256': sha(encoded)}))
