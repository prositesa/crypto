"""Independent read-only source/AST/raw/pin audit; never run author builders."""
import ast
import base64
import copy
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
packet = here / 'packet.json'
assert sha(packet) == '5841a01d9b6d2cf2796161b3e3d03d0eaa20993c629fb82efd362f442cf93ded'
p = load(packet)
assert len(p['source_pins']) == 29 and len(p['evidence_pins']) == 600 and len(p['external_pins']) == 4
for key, base in [('evidence_pins', here), ('external_pins', root)]:
    for name, row in p[key].items():
        file = base / name
        assert sha(file) == row['sha256'] and file.stat().st_size == row['bytes'], name
source, test = p['source'], p['tests']
for name, digest in p['source_pins'].items():
    assert sha(here / 'source' / name) == digest, name
    if name not in (source, test):
        assert sha(root / name) == digest, name
assert not any('providers/' in name or 'conftest.py' in name for name in p['source_pins'])
old = ast.parse((here / 'runs/run0009/source' / source).read_bytes())
final = ast.parse((here / 'source' / source).read_bytes())
original_final = copy.deepcopy(final)
assert sha(here / 'runs/run0009/source' / source) == '59b9f58c420c7234445ab67bdca2a410a1c9dc8910ca32e5e304f771806f42dc'
final.body = [node for node in final.body if not (isinstance(node, ast.FunctionDef) and node.name == '_known_cell_flags')]
for before, after in [(old, final)]:
    old_join = next(node for node in before.body if isinstance(node, ast.ClassDef) and node.name == '_Join')
    new_join = next(node for node in after.body if isinstance(node, ast.ClassDef) and node.name == '_Join')
    old_init = next(node for node in old_join.body if isinstance(node, ast.FunctionDef) and node.name == '__init__')
    new_join.body = [copy.deepcopy(old_init) if isinstance(node, ast.FunctionDef) and node.name == '__init__' else node for node in new_join.body]
    old_obs = next(node for node in before.body if isinstance(node, ast.FunctionDef) and node.name == '_observation')
    after.body = [copy.deepcopy(old_obs) if isinstance(node, ast.FunctionDef) and node.name == '_observation' else node for node in after.body]
assert dump(final) == dump(old)
old72 = ast.parse((here / 'runs/run0008/source' / test).read_bytes())
final74 = ast.parse((here / 'source' / test).read_bytes())
assert sha(here / 'runs/run0009/source' / test) == p['source_pins'][test]
new_tests = [node for node in final74.body if isinstance(node, ast.FunctionDef) and node.name == 'test_known_cell_scope_flags_survive_ambiguous_prediction']
assert len(new_tests) == 1
final74.body.remove(new_tests[0])
assert dump(final74) == dump(old72)
old65 = ast.parse((here / 'runs/run0005/source' / test).read_bytes())
nonimports = lambda tree: [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
old_nodes, new_nodes = nonimports(old65), nonimports(old72)
assert [dump(node) for node in new_nodes[:len(old_nodes)]] == [dump(node) for node in old_nodes]
for node in old65.body:
    if isinstance(node, ast.ImportFrom):
        names = {(item.name, item.asname) for item in node.names}
        offered = {(item.name, item.asname) for other in old72.body if isinstance(other, ast.ImportFrom) and other.module == node.module for item in other.names}
        assert names <= offered
    elif isinstance(node, ast.Import):
        assert any(dump(node) == dump(other) for other in old72.body)

details = {}
for run, machine, cases, failures in [('run0009', 'x86_64', 2, 2),
    ('run0010', 'x86_64', None, 0), ('run0011', 'x86_64', 74, 0), ('run0012', 'aarch64', 74, 0)]:
    directory = here / 'runs' / run
    receipt = load(directory / 'receipt.json')
    assert receipt['network'] == 'none' and not receipt['root_repo_mount'] and not receipt['account_mounts']
    expected = receipt['source_before']
    assert receipt['source_after'] == expected
    if run != 'run0009':
        assert expected == p['source_pins']
    else:
        assert expected[source] == '59b9f58c420c7234445ab67bdca2a410a1c9dc8910ca32e5e304f771806f42dc'
        assert expected[test] == p['source_pins'][test]
    checked = []
    for row in receipt['results']:
        label = row['label']
        stdout = (directory / (label + '.stdout.txt')).read_bytes()
        stderr = (directory / (label + '.stderr.txt')).read_bytes()
        assert hashlib.sha256(stdout).hexdigest() == row['stdout_sha256']
        assert hashlib.sha256(stderr).hexdigest() == row['stderr_sha256']
        markers = [line.removeprefix('DISPATCH_RESULT ') for line in stdout.decode().splitlines() if line.startswith('DISPATCH_RESULT ')]
        assert len(markers) == 1
        proof = json.loads(markers[0])
        assert proof == row['proof']
        assert proof['source_pins'] == expected and proof['machine'] == machine
        assert proof['python'].startswith('3.14.8 ') and proof['uid'] == 1000 and proof['home'] == '/home/tester'
        assert not proof['external_account_network_or_model_access'] and not proof['old_suite_rerun']
        if label == 'statics':
            assert row['exit'] == 0 and len(proof['tools']) == 3 and all(tool['exit'] == 0 for tool in proof['tools'])
        else:
            assert proof['cases'] == len(proof['collected']) == len(set(proof['collected'])) == cases
            assert all(node.startswith('::test_') for node in proof['collected'])
            assert proof['failures'] == failures and proof['errors'] == proof['skips'] == 0
            assert row['exit'] == (1 if failures else 0)
            assert proof['utf8_mode'] == (0 if label == 'pytest-A' else 1)
            assert ('2 failed' if failures else '74 passed') in stdout.decode()
            if failures:
                assert 'AssertionError' in stdout.decode()
                assert 'UNSUPPORTED_FORECAST_HORIZON' in stdout.decode() and 'UNSUPPORTED_TARGET_VERSION' in stdout.decode()
        checked.append({'label': label, 'exit': row['exit'], 'cases': proof.get('cases'), 'failures': proof.get('failures')})
    details[run] = checked

mutation = load(here / 'mutation-run0002/receipt.json')
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after'] == p['source_pins']
plan = load(here / 'mutation-run0002/plan.json')
rows = mutation['proof']['rows']
assert len(rows) == 15 and len(plan['mutants']) == 14 and len(set(plan['baseline_tests'])) == 13
for index, row in enumerate(rows):
    for stream in ['stdout', 'stderr']:
        data = base64.b64decode(row[stream + '_b64'], validate=True)
        assert hashlib.sha256(data).hexdigest() == row[stream + '_sha256']
        assert data == (here / 'mutation-run0002' / (row['id'] + '.' + stream + '.txt')).read_bytes()
    assert row['errors'] == row['skips'] == 0
    assert row['cases'] == (13 if index == 0 else 1)
    assert row['failures'] == (0 if index == 0 else 1) and row['exit'] == (0 if index == 0 else 1)
    text = (here / 'source' / source).read_text(encoding='utf-8')
    if index:
        spec = plan['mutants'][index - 1]
        assert row['id'] == spec['id'] and text.count(spec['before']) == 1
        text = text.replace(spec['before'], spec['after'])
    assert hashlib.sha256(text.encode()).hexdigest() == row['source_sha256']
    raw = base64.b64decode(row['stdout_b64']).decode()
    if index:
        assert '1 failed' in raw and ('AssertionError' in raw or 'Failed: DID NOT RAISE' in raw)
    else:
        assert '13 passed' in raw

# Independent structural confirmation: the two mandatory unqualified flags live in one
# helper used by both normal and ambiguous prediction paths, never a fitted-row API.
assert '_known_cell_flags(cell)' in ast.unparse(original_final)
assert not any(isinstance(node, ast.Name) and node.id in {'CalibrationRow', 'ScoredForecast', 'fit_power', 'cell_score', 'calibrate_cell', 'walk_forward'} for node in ast.walk(original_final))
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_BOUNDED_CACHE_ORIGINAL_RECORD_CHAIN_JOIN_COVERAGE',
    'reviewer': '/root', 'packet_sha256': sha(packet), 'source29_base27_raw_exact': True,
    'evidence600_external4_raw_exact': True, 'complete_source_and_all_test_functions_read': True,
    'whole_source_correction_AST': 'Only shared known-cell helper and reviewed normal/ambiguous-path calls; replacing2 nodes and removinghelper restores59b9 entireAST.',
    'whole_test_AST': '72 complete module retained+one2case function;65 complete nonimportAST/importnames retained+7cases.',
    'raw_runtime': details, 'fresh_causal': '13 baselinePASS;14 distinct functional1FAIL/0error/skip, reconstructed finalsource hashes.',
    'review': 'Complete original GENESIS chain/head before audit; complete-body conflicts before cutoff/cell/labelkind selection; exactrepeats keepallrefs; original accepted request selects attempt. Fullpackvariants, unsupported900/target, technical/orphan/NO_TRADE distinctions and explicit denominator units retained. Returned values frozen primitive facts; fixed own errors raised only after owned inputs are cleared.',
    'limits': 'Every observation remains TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED. Recorded PARSED/probabilities/RESOLVED are assertions, not reparsed model/source truth. No historical label-known-at, UTC/exchange origin binding, exact role-visible variant or major-version provenance. No qualification, fitting, scoring, n_eff, promotion, actual adoption or economic performance evidence. Owner-trusted typed input graph, no arbitrary callback/allocation isolation.',
    'actual_edits_or_model_account_provider_router_calls': False,
    'next': 'Existing B3/B4/learning/runtime owners must establish missing original provenance under separate bounded reviewed claims; audit rows cannot be fed as qualified calibration rows.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': 'CLOSED_CACHE_ONLY'}))
