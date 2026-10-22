"""Root artifact reviews: completed duration RED and held-reader source only."""
import ast
import base64
import collections
import copy
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)

def pins(base, values):
    for name, digest in values.items():
        path = base / name
        assert path.resolve().is_relative_to(base.resolve())
        assert sha(path) == digest, name

def emit(path, result):
    assert not path.exists()
    path.write_bytes((json.dumps(result, indent=2) + '\n').encode())
    print(json.dumps({'receipt': str(path), 'sha256': sha(path), 'status': result['status']}))

D = BASE / 'native-duration-prerequisite-v1'
packet_path = D / 'runtime-red-completed-packet-linux-01a16039.json'
assert sha(packet_path) == '604aec56895638d2f4e6e2e45bca3bdb34d43676f8185a27e1f67a700630846d'
packet = read(packet_path)
epath = D / packet['evidence']['path']
assert sha(epath) == packet['evidence']['sha256'] and len(read(epath)) == 1023
pins(D, read(epath))
pins(D, packet['external_pins'])
epoch = D / packet['runtime_epoch']
assert sha(epoch / 'terminal.json') == packet['terminal_sha256'] == 'ab13beeaa0219d3bbffa748ee8bd80532b2ea776dbd698fa69618bcdce0d19a2'
terminal = read(epoch / 'terminal.json')
assert terminal['status'] == 'RED_STOPPED'
assert [v['directory'] for v in terminal['legs']] == ['amd64-A', 'amd64-B', 'arm64-A']
sourcepins = read(D / 'runtime-source981-pins.json')
assert len(sourcepins) == 981
pins(D / 'runtime-source', sourcepins)
assert len(read(D / 'runtime-original975-pins.json')) == 975
pins(D / 'runtime-source', read(D / 'runtime-original975-pins.json'))
assert len(read(D / 'runtime-base979-pins.json')) == 979
pins(ROOT, read(D / 'runtime-base979-pins.json'))
ids = None
observations = []
for label in ['amd64-A', 'amd64-B', 'arm64-A']:
    leg = epoch / label
    receipt = read(leg / 'receipt.json')
    raw = (leg / 'stdout.txt').read_bytes()
    assert receipt['stdout_sha256'] == sha(leg / 'stdout.txt')
    assert receipt['stderr_sha256'] == sha(leg / 'stderr.txt')
    vv = [v.decode() for v in re.findall(rb'^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$', raw, re.M)]
    assert len(vv) == len(set(vv))
    if label == 'arm64-A':
        assert receipt['exit'] == 124 and receipt['seconds'] >= 300
        assert vv == ids[:45] and len(vv) == 45
        assert receipt['proof'] is None and not (leg / 'proof.json').exists() and not (leg / 'report.xml').exists()
        assert b'DURATION_RUNTIME_RESULT ' not in raw
        assert raw.rstrip().endswith(b'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src')
        assert not re.search(rb'\b(?:FAILED|ERROR)\b', raw)
        observations.append({'leg': label, 'exit': 124, 'vv_only': 45, 'phase_XML_completion_credit': 0})
        continue
    assert receipt['exit'] == 0
    proof = read(leg / 'proof.json')
    assert receipt['proof'] == proof
    blocks = [json.loads(v.split(b' ', 1)[1]) for v in raw.splitlines() if v.startswith(b'DURATION_RUNTIME_RESULT ')]
    assert len(blocks) == 1
    assert base64.b64decode(blocks[0].pop('junit_raw_base64'), validate=True) == (leg / 'report.xml').read_bytes()
    assert blocks[0] == proof and proof['junit_raw_sha256'] == sha(leg / 'report.xml')
    assert vv == proof['collected_unique_nodeids'] == receipt['successful_unique_vv_nodeids']
    assert len(vv) == 47 and proof['pytest_exit'] == 0 and proof['all_selected_passed_no_skips_errors'] is True
    assert proof['collection_errors'] == proof['deselected'] == []
    expected = collections.Counter({(node, phase): 1 for node in vv for phase in ['setup', 'call', 'teardown']})
    assert collections.Counter((v['nodeid'], v['when']) for v in proof['reports']) == expected
    assert all(v['outcome'] == 'passed' and v['longrepr'] is None for v in proof['reports'])
    cases = ET.fromstring((leg / 'report.xml').read_bytes()).findall('.//testcase')
    xmlids = [v.attrib['classname'].replace('.', '/') + '.py::' + v.attrib['name'] for v in cases]
    assert collections.Counter(xmlids) == collections.Counter(vv) and all(not list(v) for v in cases)
    assert proof['source981_before_after_exact'] and proof['original_conftest_loaded_without_stub']
    assert proof['original_conftest_sha256'] == sourcepins['tests/conftest.py']
    if ids is None: ids = vv
    else: assert ids == vv
    observations.append({'leg': label, 'exit': 0, 'unique_cases': 47, 'all_three_phases_once': True})
assert not (epoch / 'arm64-B').exists()
peerpath = D / 'runtime-stopped-RED-independent-peer-r11-v2.json'
assert sha(peerpath) == 'af5b5b5843057881b3d3aab924ef5590aecc11d0d75dc51dd4f67e8c400f7fb4'
peer = read(peerpath)
assert peer['findings'] == [] and peer['all_four_runtime_pass'] is False
pins(epoch, peer['evidence_pins'])
emit(D / 'runtime-stopped-RED-completed-root-v1.json', {
    'status': 'ROOT_COMPLETED_DURATION_RED_ARTIFACT_REVIEW_CLOSED',
    'author_packet_sha256': sha(packet_path), 'independent_review_sha256': sha(peerpath),
    'evidence1023_raw_exact': True, 'source_private981_original975_filtered979_raw_exact': True,
    'observations': observations, 'ARM_B_not_run': True, 'all_four_pass': False,
    'timeout_cause': 'UNPROVEN; scope-law was visibly started, no functional FAIL observed',
    'partial_ARM_is_completed_leg_or_XML_three_phase_proof': False,
    'runtime_source_config_or_five_second_product_limit_changes': False,
    'actual_CLK_policy_or_full_owner_admission': False,
    'next': 'Preserve RED; separate root-reviewed harness continuation only, without AMD baseline repetition.'})

H = BASE / 'held-auth-reader-v1'
pp = H / 'source-static-preparation-packet-r11-v1.json'
assert sha(pp) == '5539fd98c128b44a2d3383296d61272e629b55959f2b13c1e2ea9f20712de8aa'
p = read(pp)
ep = H / p['evidence_pins']['path']
assert sha(ep) == p['evidence_pins']['sha256'] and len(read(ep)) == 296
pins(H, read(ep))
sp = read(H / p['source22_pins']['path'])
bp = read(H / p['baseline21_pins']['path'])
assert len(sp) == 22 and len(bp) == 21
pins(H / 'source', sp); pins(H / 'frozen-source22', sp); pins(H / 'baseline-source21', bp)
rel = 'src/trader_safebox/vault/filevault.py'
test = 'tests/safebox/vault/test_held_index_auth.py'
assert set(sp) - set(bp) == {test}
assert {n for n in bp if bp[n] != sp[n]} == {rel}
old = ast.parse((H / 'baseline-source21' / rel).read_bytes())
new = ast.parse((H / 'source' / rel).read_bytes())
func = lambda tree: {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
of, nf = func(old), func(new)
assert set(nf) - set(of) == {'_read_authenticated_fd', '_open_authenticated_at'}
unchanged = [n for n in of if n != '_perform']
assert len(unchanged) == 27 and all(dump(of[n]) == dump(nf[n]) for n in unchanged)
ot, nt = of['_perform'].body[1], nf['_perform'].body[1]
rh, oh = nf['_read_authenticated_fd'], nf['_open_authenticated_at']
assert [dump(n) for n in rh.body[1:]] == [dump(n) for n in ot.body[6:]]
assert [dump(n) for n in nt.body] == [dump(n) for n in ot.body[:3]]
assert [dump(n) for n in nt.handlers] == [dump(n) for n in ot.handlers]
assert len(nf['_perform'].body) == 4  # Delegate outside path handler, avoiding double error reclassification.
assert len(oh.body) == 4 and isinstance(oh.body[-1], ast.Try)
ht = oh.body[-1]
assert len(ht.body) == 3 and len(ht.orelse) == 1 and not ht.finalbody
assert [dump(n) for n in oh.body[2:3]] == [dump(n) for n in ot.body[3:4]]
assert dump(ht.body[1]) == dump(ot.body[5])
acquire = copy.deepcopy(ht.body[0])
for n in ast.walk(acquire):
    if isinstance(n, ast.Name) and n.id == 'parent_fd': n.id = 'parent'
assert dump(acquire) == dump(ot.body[4])
inverse = copy.deepcopy(new)
inverse.body = [n for n in inverse.body if not isinstance(n, ast.FunctionDef) or n.name not in {'_read_authenticated_fd', '_open_authenticated_at'}]
reconstructed = func(inverse)['_perform']
reconstructed.body = reconstructed.body[:2]
reconstructed.body[1].body += [copy.deepcopy(oh.body[2]), acquire, copy.deepcopy(ht.body[1]), *copy.deepcopy(rh.body[1:])]
assert dump(inverse) == dump(old)
tree = ast.parse((H / 'source' / test).read_bytes())
tf = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
forecast = 0
for function in tf:
    count = 1
    for dec in function.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize': count *= len(dec.args[1].elts)
    forecast += count
assert len(tf) == 13 and forecast == 28 and sum(isinstance(n, ast.Assert) for n in ast.walk(tree)) == 94
sr = H / p['statics']['path']
assert sha(sr) == p['statics']['sha256']
static = read(sr)
assert static['exit'] == 0 and static['product_imports_collection_or_functional_runs'] == 0
# Recompute stdout/stderr hashes from their captured values wherever present.
def walkcheck(obj):
    if isinstance(obj, dict):
        for field in ['stdout', 'stderr']:
            if field in obj and field + '_sha256' in obj:
                assert hashlib.sha256(obj[field].encode()).hexdigest() == obj[field + '_sha256']
        for val in obj.values(): walkcheck(val)
    elif isinstance(obj, list):
        for val in obj: walkcheck(val)
walkcheck(static)
emit(H / 'source-static-completed-root-review-v1.json', {
    'status': 'ROOT_HELD_AUTH_READER_SOURCE_STATIC_REVIEW_CLOSED_RUNTIME_PENDING',
    'packet_sha256': sha(pp), 'evidence296_raw_exact': True, 'source22_frozen22_original21_exact': True,
    'whole_module_inverse_AST_exact': True, 'other_original_functions_unchanged': 27,
    'public_reader_kernel_and_old_tests_unchanged': True,
    'new_test_families_static': 13, 'case_forecast_not_runtime': 28, 'new_assertion_nodes': 94,
    'semantics_reviewed': [
        'Borrowed same-FD read tail has no close/register/seek/reopen/retry and retains original bounds/auth precedence',
        'Open registers before read; caller owns every returned FD even on refusal; registration failure original cleanup retained',
        'Primary ENOENT alone ABSENT; later ENOENT STORAGE; handler exceptions reach original public closure once',
        'Same descriptor after ancestor or primary rename can return historical facts, never newest/antirollback proof',
        'Control exception identity preserved and distinct cleanup failure does not replace it',
        'Tests use real AEAD/files and independent inode, bytes, offsets, errno, FD-liveness and cleanup oracles'],
    'runtime_import_collection_by_root': 0, 'runtime_approval': False,
    'future_focused_scope': 'NEW28 + affected original reader70; unchanged kernel53 not repeated',
    'authorization_flock_5s_owner_generation_nonce_powerloss_or_actual_SI3_acceptance': False})
