"""Independent full source/oracle and exact original inverse review of funding9."""
import ast
import copy
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
packetfile = here / 'candidate-packet-v6.json'
assert sha(packetfile) == '45961760c713e68ee8b579adc336f28280e37f999ce13b8ec8e11b5618e13cb2'
p = load(packetfile)
assert len(p['evidence_pins']) == 235
for name, digest in p['evidence_pins'].items():
    assert sha(here / name) == digest, name
for name, digest in p['external_pins'].items():
    assert sha(root / name) == digest, name
source = here / p['source']
pins = p['candidate_pins']
assert len(pins) == 9 and all(sha(source / n) == d for n, d in pins.items())
for name, digest in p['base_preimages_unchanged_now'].items():
    assert (not (root / name).exists()) if digest is None else sha(root / name) == digest
dump = lambda n: ast.dump(n, include_attributes=False)
new_imports = {
 'src/trader/adapters/binance/market_client.py': {'COIN_M_FUNDING_HISTORY', 'START_TIME_PARAM', 'parse_coin_m_funding_history', 'FundingHistoryPage', 'FundingHistoryRequest'},
 'src/trader/adapters/binance/parse_market_rest.py': {'cast', 'FundingHistoryPage', 'FundingHistoryRequest', 'FundingHistoryRow'},
 'tests/unit/binance_market/test_market_endpoints.py': {'COIN_M_FUNDING_HISTORY'},
}
proofs = []
for name, before_digest in p['base_preimages_unchanged_now'].items():
    if before_digest is None:
        continue
    before = ast.parse((root / name).read_bytes())
    after = ast.parse((source / name).read_bytes())
    for node in list(after.body):
        if isinstance(node, ast.ImportFrom) and name in new_imports:
            node.names = [a for a in node.names if a.name not in new_imports[name]]
            if not node.names:
                after.body.remove(node)
    if name.endswith('/market_client.py') and name.startswith('src/'):
        kind = next(n for n in after.body if isinstance(n, ast.ClassDef) and n.name == 'BinanceMarketClient')
        kind.body = [n for n in kind.body if not isinstance(n, ast.AsyncFunctionDef) or n.name != 'fetch_coin_m_funding_history']
    elif name.endswith('/parse_market_rest.py'):
        after.body = [n for n in after.body if not isinstance(n, ast.FunctionDef) or n.name not in {'_funding_history_row', 'parse_coin_m_funding_history'}]
    elif name.endswith('/market_endpoints.py') and name.startswith('src/'):
        after.body = [n for n in after.body if not isinstance(n, ast.AnnAssign) or not isinstance(n.target, ast.Name) or n.target.id not in {'START_TIME_PARAM', 'COIN_M_FUNDING_HISTORY'}]
        for node in ast.walk(after):
            if isinstance(node, ast.Tuple):
                node.elts = [n for n in node.elts if not isinstance(n, ast.Name) or n.id != 'COIN_M_FUNDING_HISTORY']
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '__all__' for t in node.targets):
                node.value.elts = [n for n in node.value.elts if not isinstance(n, ast.Constant) or n.value not in {'COIN_M_FUNDING_HISTORY', 'START_TIME_PARAM'}]
    elif name.endswith('/test_market_endpoints.py'):
        after.body = [n for n in after.body if not isinstance(n, ast.FunctionDef) or n.name != 'test_coin_m_funding_history_is_one_explicit_ordinary_weight_one_read']
    elif name.endswith('/test_scope_law.py'):
        removed = 0
        for node in ast.walk(after):
            if isinstance(node, ast.Set):
                removed += sum(isinstance(n, ast.Constant) and n.value == '/dapi/v1/fundingRate' for n in node.elts)
                node.elts = [n for n in node.elts if not isinstance(n, ast.Constant) or n.value != '/dapi/v1/fundingRate']
        assert removed == 2
    elif name.endswith('/test_market_client.py'):
        removed = 0
        for node in ast.walk(after):
            if isinstance(node, ast.Set):
                removed += sum(isinstance(n, ast.Constant) and n.value == 'fetch_coin_m_funding_history' for n in node.elts)
                node.elts = [n for n in node.elts if not isinstance(n, ast.Constant) or n.value != 'fetch_coin_m_funding_history']
        assert removed == 1
    assert dump(before) == dump(after), name
    proofs.append(name)
assert len(proofs) == 6
fixture_tree = ast.parse((source / 'tests/unit/binance_market/test_coin_m_funding_history.py').read_bytes())
literal = copy.deepcopy(next(n.value for n in fixture_tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'CAPTURE' for t in n.targets)))
class SymbolLiteral(ast.NodeTransformer):
    def visit_Name(self, node):
        assert node.id == 'SYMBOL'
        return ast.Constant(value='BTCUSD_PERP')
captured = ast.literal_eval(SymbolLiteral().visit(literal))
assert list(captured) == load(root / '.cache/design/coinm/out/22_fundingRate_perp.json')
ruff = load(here / 'statics-v6-final/receipt.json')
assert len(ruff['tools']) == 18 and all(row['exit'] == 0 for row in ruff['tools'])
for row in ruff['tools']:
    assert pins[row['path']] == row['sha256']
    for stream in ['stdout', 'stderr']:
        assert sha(here / 'statics-v6-final' / row[stream]) == row[stream + '_sha256']
mypy = load(here / 'mypy-v6-final/receipt.json')
assert mypy['exit'] == 0 and mypy['candidate'] == pins and len(mypy['pins']) == 153
assert all(sha(here / 'mypy-v6-final/closure' / n) == d['sha256'] for n, d in mypy['pins'].items())
scan = load(here / 'original-scanners-v6/receipt.json')
assert not scan['product_imports'] and not scan['functional_runtime']
assert scan['scanner_exemptions_or_grants'] == []
assert len(scan['helper_pins']) == 7 and all(sha(root / n) == d for n, d in scan['helper_pins'].items())
assert len(scan['targets']) == 4 and all(not row['findings'] for row in scan['targets'])
out = here / 'source9-static-root-review.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLEAR_SOURCE9_AND_STATICS_ONLY', 'packet_sha256': sha(packetfile),
    'raw235_external7_original13_exact': True, 'paths9_pins': pins,
    'read_full_newdomain_prod3diff_old3diff_NEWtest263plus502lines': True,
    'independent_whole_six_module_and_clientclass_inverse_AST_exact': proofs,
    'historical_capture3_values_exact_without_product_import': True,
    'Windows_Ruff9_format9_strict9_originalASTscanners_pass': True,
    'functional_or_actual_or_whole_acceptance': False, 'new161_cases_forecast_only': True,
    'semantics': 'History-only factual known projection. Original budget/cap/decoder/clock/B2 bound/native source protocols unchanged; tolerate extras without reading values, preserve all rows/order/signed Decimal. No hash/asof/prediction/last/native/coverage authority.',
    'next': 'After independent source9 peer, publish exactactual9claim/adopt and run fullactualnew161 plus old3 affected modules/importHYG/architecture, then combinedwhole.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out)}))
