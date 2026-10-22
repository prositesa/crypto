"""Freeze cache source/statics provenance without importing or running any product/test code."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE/'candidates-v6'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
scope_path = HERE/'root-cache-scope.json'
scope = json.loads(scope_path.read_bytes())
assert sha(scope_path.read_bytes()) == '312fc8f6d9aa3b0bc5a17c17bdbdab9740130dc00fb105a532b06b2b376c5684'
paths = scope['paths9']
assert sorted(paths) == sorted(p.relative_to(SOURCE).as_posix() for p in SOURCE.rglob('*.py'))
actual = {}
for relative, expected in scope['base_preimages'].items():
    path = ROOT/relative
    if expected is None:
        assert not path.exists(), relative
    else:
        assert sha(path.read_bytes()) == expected, relative
    actual[relative] = expected

contract_path = ROOT/scope['contract_path']
contract = json.loads(contract_path.read_bytes())
external = {}
for item in [*contract['reference_pins'],
             {'path':scope['contract_path'], 'sha256':scope['contract_sha256']},
             {'path':scope['peer_path'], 'sha256':scope['peer_sha256']}]:
    raw = (ROOT/item['path']).read_bytes()
    assert sha(raw) == item['sha256'], item['path']
    external[item['path']] = item['sha256']
protected = []
for item in contract['selective_read_pins_and_AST_anchors']:
    path = ROOT/item['path']
    assert sha(path.read_bytes()) == item['sha256'], item['path']
    protected.append({'path':item['path'], 'sha256':item['sha256']})

# Restricted literal evaluation only; the candidate module is never imported or executed.
test_relative = 'tests/unit/binance_market/test_coin_m_funding_history.py'
tree = ast.parse((SOURCE/test_relative).read_bytes())
capture = next(node.value for node in tree.body if isinstance(node, ast.Assign)
               and any(isinstance(target, ast.Name) and target.id == 'CAPTURE' for target in node.targets))
class Symbols(ast.NodeTransformer):
    def visit_Name(self, node):
        assert node.id == 'SYMBOL', node.id
        return ast.Constant(value='BTCUSD_PERP')
capture_value = ast.literal_eval(Symbols().visit(capture))
capture_raw = (ROOT/'.cache/design/coinm/out/22_fundingRate_perp.json').read_bytes()
assert list(capture_value) == json.loads(capture_raw)
assert json.dumps(list(capture_value), separators=(',',':')).encode() == capture_raw
assert (ROOT/'.cache/design/coinm/out/23_fundingRate_dlv.json').read_bytes() == b'[]'
fixture_provenance = {'source_capture_sha256':sha(capture_raw), 'rows':len(capture_value),
                      'candidate_literal_full_values_and_canonical_bytes_equal':True,
                      'evaluation':'AST native literal only; substitute the declared symbol constant, no code execution'}

forecasts = {}
for relative in ('tests/unit/domain/test_funding_history.py', test_relative):
    tests = []
    for node in ast.parse((SOURCE/relative).read_bytes()).body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
            continue
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                values = decorator.args[1]
                assert isinstance(values, ast.List | ast.Tuple), node.name
                count *= len(values.elts)
        tests.append({'name':node.name, 'static_case_forecast':count})
    forecasts[relative] = {'functions':len(tests), 'static_case_forecast':sum(t['static_case_forecast'] for t in tests), 'tests':tests}

proof = json.loads((HERE/'ast-v6-final/proof.json').read_bytes())
assert len(proof['paths']) == 9
assert all(row.get('whole_module_inverse_exact') for row in proof['paths'] if row['preimage'] is not None)
ruff = json.loads((HERE/'statics-v6-final/receipt.json').read_bytes())
assert len(ruff['tools']) == 18 and all(row['exit'] == 0 for row in ruff['tools'])
mypy = json.loads((HERE/'mypy-v6-final/receipt.json').read_bytes())
assert mypy['exit'] == 0 and len(mypy['candidate']) == 9
scanners = json.loads((HERE/'original-scanners-v6/receipt.json').read_bytes())
assert len(scanners['targets']) == 4 and all(not row['findings'] for row in scanners['targets'])
for relative in paths[:4]:
    assert (SOURCE/relative).read_bytes() == (HERE/'candidates-v4'/relative).read_bytes()

evidence = {}
folders = ['candidates-v6', 'preimages', 'ast-v6-final', 'statics-v6-final',
           'original-scanners-v6', 'mypy-v6-final/closure']
for folder in folders:
    for path in sorted((HERE/folder).rglob('*')):
        if path.is_file():
            assert '__pycache__' not in path.parts and path.suffix != '.pyc'
            evidence[path.relative_to(HERE).as_posix()] = sha(path.read_bytes())
for path in sorted(HERE.glob('*.py')):
    evidence[path.name] = sha(path.read_bytes())
for name in ['root-cache-scope.json', 'preimage-pins-v1.json', 'production4-review-v4.json',
             'mypy-v6-final/receipt.json', 'mypy-v6-final/stdout.txt', 'mypy-v6-final/stderr.txt']:
    evidence[name] = sha((HERE/name).read_bytes())

packet = {
 'status':'CACHE9_SOURCE_AST_STATICS_COMPLETE_PENDING_ROOT_SOURCE_REVIEW_NO_FUNCTIONAL_RUNTIME',
 'author':'worker_failure_review / SAME R11 / 01a16039',
 'source':'candidates-v6', 'paths9':paths,
 'candidate_pins':{p:sha((SOURCE/p).read_bytes()) for p in paths},
 'base_preimages_unchanged_now':actual,
 'selective_original_dependencies_unchanged_now':protected,
 'root_scope_sha256':sha(scope_path.read_bytes()), 'external_pins':external,
 'AST_proof':{'path':'ast-v6-final/proof.json','sha256':sha((HERE/'ast-v6-final/proof.json').read_bytes()),
              'six_whole_module_declared_inverse_exact':True,'whole_MarketClient_class_exact_after_only_method_removal':True,
              'all_original_assertions_restored':True},
 'statics':{'ruff9_check_and_format18_all_pass':'statics-v6-final/receipt.json',
            'strict9_pass':'mypy-v6-final/receipt.json', 'strict_private_original_closure_files':len(mypy['pins']),
            'original_HYG_scope_prod4_zero_findings':'original-scanners-v6/receipt.json',
            'original_helpers_raw_exact':7,'no_scanner_grants_or_exemptions':True,
            'architecture_scope':'AST scanner projection only; metadata-only tests.conftest, no original conftest/Hypothesis or product module executed; no actual architecture acceptance'},
 'historical_fixture_provenance':fixture_provenance,
 'test_forecast_only_not_collection_or_passes':forecasts,
 'epoch_history':[
    'v1 draft preserved; v2 formatting found finite lint issues; v3 repairs preserved into v4 formatted draft.',
    'Direct shadow of absent new actual target stopped with Cannot read file before checking code; no product/runtime failure claim.',
    'v4 private closure strict: three test-only typing findings, no production findings; v4 source4 frozen dbc6050a.',
    'v5 test-only repairs/additional oracles; v6 formatted final9; production4 raw exact v4; strict9 and exact final Ruff18 pass.',
    'No pytest, product import, mutant, socket/API/network, account/model/SSH/router, actual/source/docs/memory/git/sync action executed.'
 ],
 'limitations':[
    'Known decoded wire projection only. Unknown native-string-key values ignored; semantic completeness, Regular/Special/current/prediction/last/coverage remain unclaimed.',
    'Existing json.loads duplicate object member collapse cannot be recovered or proven absent here; top-level row duplicates retained.',
    'Page contains request and rows only: no invented hash, fetched/as_of, chronology, scalar funding pair or native authority.',
    'Original configured ORDINARY cap/shared weight1/bans/refunds/no-retry pipeline is reused; no budget/cap/protocol/MarketRest/B2-bound changes.',
    'Functional test oracles are source only; no collection, functional passes, runtime/adoption/actual/gate acceptance claim.',
    'Selective unchanged source pins only; no current HEAD/fulltree/SAME2/clean inventory or old whole-freeze continuity assertion.'
 ],
 'evidence_pins':evidence,
 'next':'Root fullsource/new-oracle review and independent review, then explicit bounded runtime grant. Do not adopt or run functional code from this packet automatically.'
}
out=HERE/'candidate-packet-v6.json'
assert not out.exists()
out.write_bytes((json.dumps(packet,indent=2,ensure_ascii=True)+'\n').encode())
print(json.dumps({'packet':str(out),'sha256':sha(out.read_bytes()),'evidence_pins':len(evidence),
                  'static_new_case_forecast':{p:x['static_case_forecast'] for p,x in forecasts.items()},
                  'candidate_pins':packet['candidate_pins']}))
