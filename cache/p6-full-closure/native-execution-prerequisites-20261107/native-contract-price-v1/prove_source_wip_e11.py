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
FILES = (
    'src/trader_domain/market_source.py', 'src/trader/marketdata/candle_store.py',
    'src/trader/marketdata/ingest.py', 'src/trader/admin/ctl/market_source.py',
    'src/trader/admin/ctl/paper_clock_binding.py', 'src/trader/risk/market_source.py',
    'src/trader/sys/service/paper_contract_prices.py',
)
ALLOWED = {
    FILES[0]: {'_clone'},
    FILES[1]: {'CandleStore.__init__', 'CandleStore.track', 'CandleStore.on_kline', 'CandleStore._take_closed', 'CandleStore.add_history', 'CandleStore.request_recheck', 'CandleStore.complete'},
    FILES[2]: {'FrameIngest.__init__', 'FrameIngest.handle'},
    FILES[3]: {'_scope_valid', 'BinanceMarketSource._series', 'BinanceMarketSource._series_updates'},
    FILES[4]: set(),
    FILES[5]: {'_changed'},
}

def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)

def functions(tree: ast.AST, prefix: str = '') -> dict[str, ast.AST]:
    result = {}
    for node in getattr(tree, 'body', ()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + node.name
            result[name] = node
            result.update(functions(node, name + '.'))
        elif isinstance(node, ast.ClassDef):
            result.update(functions(node, prefix + node.name + '.'))
    return result

def blob(path: str, ref: str = BASE) -> bytes:
    return subprocess.run(['git', 'show', f'{ref}:{path}'], cwd=R, check=True, capture_output=True).stdout

proof = {'grade': 'WIP_SOURCE_ONLY_NOT_TEST_OR_NATIVE_READY', 'base': BASE, 'files': [], 'inverse': {}}
unchanged = 0
for relative in FILES:
    current = (W / relative).read_bytes()
    parsed = ast.parse(current.decode('utf-8'))
    entry = {'path': relative, 'sha256': hashlib.sha256(current).hexdigest()}
    if relative != FILES[-1]:
        original = blob(relative)
        old_tree = ast.parse(original.decode('utf-8'))
        old = functions(old_tree)
        now = functions(parsed)
        missing = set(old) - set(now)
        assert not missing, (relative, missing)
        changed = {name for name in old if dump(old[name]) != dump(now[name])}
        assert changed == ALLOWED[relative], (relative, changed, ALLOWED[relative])
        unchanged += len(old) - len(changed)
        entry.update({'baseline_sha256': hashlib.sha256(original).hexdigest(), 'old_functions': len(old), 'changed_declared_only': sorted(changed), 'all_other_old_function_AST_exact': True})
        if relative == FILES[4]:
            assert current.startswith(original.rstrip() + b'\n'), 'ClockBinding original whole byte prefix differs'
            entry['original_whole_bytes_prefix_exact'] = True
        if relative == FILES[5]:
            candidate = copy.deepcopy(now['_changed'])
            assert isinstance(candidate, ast.FunctionDef)
            assert isinstance(candidate.body[1], ast.If)
            assert '_SeriesContractPriceUpdate' in dump(candidate.body[1].test)
            del candidate.body[1]
            assert dump(candidate) == dump(old['_changed'])
            proof['inverse']['original_reducer_exact_after_one_scalar_branch_removed'] = True
        if relative == FILES[0]:
            candidate = copy.deepcopy(now['_clone'])
            class RemoveNewKinds(ast.NodeTransformer):
                def visit_Tuple(self, node: ast.Tuple) -> ast.Tuple:
                    self.generic_visit(node)
                    node.elts = [v for v in node.elts if not (isinstance(v, ast.Name) and v.id in {'OwnedContractPrice', '_SeriesContractPriceUpdate'})]
                    return node
            candidate = RemoveNewKinds().visit(candidate)
            assert dump(candidate) == dump(old['_clone'])
            proof['inverse']['original_clone_exact_after_two_fixed_kind_whitelist_entries_removed'] = True
        if relative == FILES[3]:
            candidate = copy.deepcopy(now['BinanceMarketSource._series_updates'])
            assert isinstance(candidate, ast.FunctionDef)
            assert isinstance(candidate.body[0], ast.If) and 'CandleStore.on_kline.contract_price' in dump(candidate.body[0].test)
            del candidate.body[0]
            assert dump(candidate) == dump(old['BinanceMarketSource._series_updates'])
            proof['inverse']['original_series_updates_exact_after_one_scalar_branch_removed'] = True
    proof['files'].append(entry)
proof['unchanged_old_function_nodes'] = unchanged
proof['source_semantics'] = [
    'Same original raw1m decoder/Receipt/handler acceptance; temporary exact Ingest event+Receipt+frame+serving source, unconditional context clear and reentrance refusal.',
    'Scalar uses distinct SERIES(symbol,CONTRACT_PRICE); no forming bar added to closed histories/StageA/ATR, no closed-series fence repair from price.',
    'Only actual existing publisher CAS installs cloned scalar; retained constant-size row/body/EXISTING governing-object witness prevents copy/counter mutation and close/rebind ABA. Governing object has no Root/owner/Task backreference; no new epoch or permission.',
    'Scalar reducer copies only fixed row shell, shares original immutable history/fields and existing bounded mapping-copy machinery; no per-tick history clone or serialization.',
    'Exact native Source/Hub/Repository/Clock and original field/Code/globals checks; actual current serving connection source/generation/frame sequence, rawE/Receipt unchanged.',
    'Closed/native private wrapper plus existing shared-current closure metadata frozen at defining completion; no existing ClockBinding body/registry/lifetime change.',
    'No Runtime/Store/PaperVenue/financial/fee/risk/age/default/body changes; no native, imports, new feed/API, tape, matching policy, ENTRY or readiness grant.',
]
proof['remaining'] = ['Whole new genuine tests NOT YET AUTHORED/UNRUN', 'Full changed-node inverses and actual selector/caller/control preflight', 'Current default pregate', 'One independent integrated review', 'Root-dispatched actual native and whole acceptance']
path = Q / 'SOURCE_WIP_INVERSE_E11.json'
path.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'unchanged_old_function_nodes': unchanged, 'remaining_tests_and_native': 'OPEN'}, indent=2))
