"""Root source-only facts9 review; no offered product import or collection."""
import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
assert ROOT.name == 'CRYPTO'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)
packetpath = HERE / 'source-static-packet-v4.json'
assert sha(packetpath) == '9a8b3acee6141dbc11e20866baa6a4c7df82b20aa3d9ea531b8ff372365d4de9'
p = load(packetpath)
assert len(p['evidence_pins']) == 541 and len(p['external_pins']) == 3
for base, values in [(HERE, p['evidence_pins']), (ROOT, p['external_pins']), (ROOT, p['preimage_pins']), (HERE / 'preimages', p['preimage_pins']), (HERE / p['source'], p['candidate_pins'])]:
    for name, digest in values.items():
        assert (base / name).resolve().is_relative_to(base.resolve())
        assert sha(base / name) == digest, name
assert len(p['candidate_pins']) == 9 and len(p['preimage_pins']) == 7
assert len(set(p['candidate_pins']) - set(p['preimage_pins'])) == 2

new_top = {'FundingHistoryObservation', '_ObservedJson', '_BODY_SHA256_HEX_CHARS', 'RULE_OBSERVATION_MISSING', 'RULE_OBSERVATION_SIGNED'}
new_methods = {'get_observed', '_get_observed', 'fetch_coin_m_funding_history_observed'}
oldfunctions = 0
for rel in p['preimage_pins']:
    before = ast.parse((HERE / 'preimages' / rel).read_bytes())
    after = ast.parse((HERE / p['source'] / rel).read_bytes())
    inverse = copy.deepcopy(after)
    for node in list(inverse.body):
        name = getattr(node, 'name', None)
        target = node.target.id if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) else None
        if name in new_top or target in new_top:
            inverse.body.remove(node)
        elif isinstance(node, ast.ImportFrom):
            additions = {'sha256', 'FundingHistoryObservation', '_ObservedJson'}
            if rel.endswith('/client.py'): additions.add('dataclass')
            node.names = [n for n in node.names if n.name not in additions]
            if not node.names: inverse.body.remove(node)
    for cls in [n for n in inverse.body if isinstance(n, ast.ClassDef)]:
        cls.body = [n for n in cls.body if getattr(n, 'name', None) not in new_methods]
        if cls.name == 'HttpResponse':
            cls.body = [n for n in cls.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'body_available_mono_ns')]
        if cls.name in {'Httpx2Transport', 'StdlibHttpTransport'}:
            collect = next(n for n in cls.body if getattr(n, 'name', None) == '_collect')
            assignments = [n for n in collect.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in {'frozen_body', 'body_available_mono_ns'}]
            assert len(assignments) == 2
            assert [dump(n.value) for n in assignments] == [dump(ast.parse('bytes(body)', mode='eval').body), dump(ast.parse('self._clock.monotonic_ns()', mode='eval').body)]
            collect.body = [n for n in collect.body if n not in assignments]
            call = collect.body[-1].value
            assert isinstance(call, ast.Call)
            kws = {n.arg: n for n in call.keywords}
            assert dump(kws['body'].value) == dump(ast.parse('frozen_body', mode='eval').body)
            kws['body'].value = ast.parse('bytes(body)', mode='eval').body
            assert dump(kws['elapsed_ms'].value.left.left) == dump(ast.parse('body_available_mono_ns', mode='eval').body)
            kws['elapsed_ms'].value.left.left = ast.parse('self._clock.monotonic_ns()', mode='eval').body
            assert dump(kws['body_available_mono_ns'].value) == dump(ast.parse('body_available_mono_ns', mode='eval').body)
            call.keywords.remove(kws['body_available_mono_ns'])
    if rel.startswith('tests/'):
        removed = 0
        for node in ast.walk(inverse):
            if isinstance(node, ast.Set):
                xs = [n for n in node.elts if isinstance(n, ast.Constant) and n.value == 'fetch_coin_m_funding_history_observed']
                removed += len(xs)
                node.elts = [n for n in node.elts if n not in xs]
        assert removed == 1
    assert dump(inverse) == dump(before), rel
    oldfunctions += sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(before))

statics = load(HERE / p['static_evidence']['ruff_check9_and_format9'])
assert len(statics) == 9
for row in statics:
    final = [v for v in row['runs'] if v['label'] in {'v4-check', 'v4-format'}]
    assert len(final) == 2 and all(v['exit'] == 0 for v in final)
mypy = load(HERE / p['static_evidence']['strict9_closure128'])
assert mypy['exit'] == 0 and len(mypy['pins']) == 128
for name, row in mypy['pins'].items(): assert sha(HERE / 'mypy-v4/closure' / name) == row['sha256']
hyg = load(HERE / p['static_evidence']['original_hyg_scope6'])
assert len(hyg['records']) == 6 and all(r['candidate'] == r['original'] and r['new_findings'] == [] for r in hyg['records'])
assert sum(len(r['original']) for r in hyg['records']) == 3
newtests = []
for rel in set(p['candidate_pins']) - set(p['preimage_pins']):
    tree = ast.parse((HERE / p['source'] / rel).read_bytes())
    forecast = 0
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef) or not function.name.startswith('test_'): continue
        count = 2 if any(a.arg == 'harness' for a in function.args.args) else 1
        for decorator in function.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize': count *= len(decorator.args[1].elts)
        forecast += count
    newtests.append({'path': rel, 'static_forecast': forecast, 'assertions': sum(isinstance(n, ast.Assert) for n in ast.walk(tree))})
assert sum(v['static_forecast'] for v in newtests) == 40 and sum(v['assertions'] for v in newtests) == 79
out = HERE / 'source-static-completed-root-review-v1.json'
assert not out.exists()
result = {
    'status': 'ROOT_FACTS9_SOURCE_STATIC_CLOSED_DIFFERENT_PEER_AND_ACTUAL_CLAIM_REQUIRED',
    'packet_sha256': sha(packetpath), 'evidence541_external3_raw_exact': True,
    'preimages7_actual_raw_exact': True, 'candidate9_raw_exact': True,
    'whole_module_inverse_AST7_exact': True, 'original_function_nodes_preserved': oldfunctions,
    'new_test_forecast_not_runtime': newtests, 'statics9_and_strict9_closure128_clear': True,
    'original_HYG_SCOPE6_existing3_findings_unchanged_new0_projection_not_actual_gate': True,
    'semantics_reviewed': [
        'Only two original collectors: freeze immutable bounded bytes once, then reuse original end sample for elapsed and optional metadata',
        'Legacy None serialization omitted; repr unchanged; optional schema property explicit',
        'New unsigned direct path calls original admission/send/interpret once; original paths exact',
        'Private response shallow copy before budget callbacks; locally held same bytes determine hash, not later donated response.body',
        'Observed history uses original COIN-M request/parser/weight1/ordinary cap; second sample after accepted full page parse',
        'Pure exact Page/int/order/digest facts; negative monotonic origin legal; safe fixed repr/errors',
        'Real loopback/controlled freeze sequence, raw-vs-canonical digest, mutation, accepted parser ordering, status/budget precedence and interleaved request oracles reviewed'],
    'KCF01_native_provenance_shared_Clock_UTC_currentness_authority': 'UNRESOLVED_NOT_CLAIMED',
    'product_import_collection_runtime_or_actual_edits_by_reviewer': 0,
    'preserved_root_auditor_v1_STOP': 'Wrongly required pre-format v3 diagnostics to be GREEN as well as final v4; v1 retained. Only auditor checks narrowed to exact final-v4 labels; no product/source/static rerun.',
    'next': 'Independent source/static review; publish exact actual9 claim before adoption; focused affected regressions and ordinary whole gate before acceptance.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': result['status']}))
