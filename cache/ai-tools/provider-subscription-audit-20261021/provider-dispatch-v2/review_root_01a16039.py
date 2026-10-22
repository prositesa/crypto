"""Independent source, complete AST and literal raw evidence audit; no runtime rerun."""
import ast
import base64
import copy
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
obj = lambda p: json.loads(p.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
packet = here / 'packet.json'
assert sha(packet) == '249089adb9f09f51d0769d37dc97f30a084f99582cca3a21f798b1cb7d2fbd11'
p = obj(packet)
assert len(p['source_pins']) == 27 and len(p['evidence_pins']) == 216
for group, base in (('evidence_pins', here), ('external_pins', root)):
    for rel, row in p[group].items():
        path = base / rel
        assert path.is_file() and sha(path) == row['sha256']
        assert path.stat().st_size == row['bytes']
source, test = p['source'], p['tests']
for rel, digest in p['source_pins'].items():
    assert sha(here / 'source' / rel) == digest
    if rel not in (source, test):
        assert sha(root / rel) == digest
old = here.parent / 'provider-dispatch-v1/source'
assert sha(old / source) == 'b39e84aad01f3c54fb277daaee1e84f7b7ea72291206b2f8e3cbd778ba613503'
original = ast.parse((old / source).read_bytes())
final = ast.parse((here / 'source' / source).read_bytes())
old_helper = next(n for n in original.body if isinstance(n, ast.FunctionDef) and n.name == '_mapping')
new_helper = next(n for n in final.body if isinstance(n, ast.FunctionDef) and n.name == '_mapping')
assert dump(new_helper.body[0].value) == dump(ast.parse('type(value) is dict or type(value) is MappingProxyType', mode='eval').body)
restored = copy.deepcopy(final)
restored.body = [old_helper if isinstance(n, ast.FunctionDef) and n.name == '_mapping' else n for n in restored.body]
assert dump(restored) == dump(original)
old_test = ast.parse((old / test).read_bytes())
new_test = ast.parse((here / 'source' / test).read_bytes())
assert len(new_test.body) == len(old_test.body) + 1
assert [dump(n) for n in new_test.body[:-1]] == [dump(n) for n in old_test.body]
assert new_test.body[-1].name == 'test_foreign_type_hash_never_runs_before_native_rejection'
assert ast.literal_eval(new_test.body[-1].decorator_list[0].args[1]) == ['states', 'chains', 'bindings', 'requests']

def audit_run(number, machine, count, code, failed):
    directory = here / 'runs' / number
    receipt = obj(directory / 'receipt.json')
    assert receipt['network'] == 'none' and not receipt['account_mounts'] and not receipt['root_repo_mount']
    pins = dict(p['source_pins'])
    if number == 'run0001':
        pins[source] = sha(old / source)
    assert receipt['source_before'] == receipt['source_after'] == pins
    for row in receipt['results']:
        label = row['label']
        stdout = (directory / (label + '.stdout.txt')).read_bytes()
        stderr = (directory / (label + '.stderr.txt')).read_bytes()
        assert hashlib.sha256(stdout).hexdigest() == row['stdout_sha256']
        assert hashlib.sha256(stderr).hexdigest() == row['stderr_sha256']
        markers = [line.removeprefix('DISPATCH_RESULT ') for line in stdout.decode().splitlines() if line.startswith('DISPATCH_RESULT ')]
        assert len(markers) == 1
        proof = json.loads(markers[0])
        assert proof == row['proof'] and proof['source_pins'] == pins
        assert proof['machine'] == machine and proof['python'].startswith('3.14.8 ')
        assert proof['home'] == '/home/tester' and proof['uid'] == 1000
        assert not proof['external_account_network_or_model_access'] and not proof['old_suite_rerun']
        assert row['exit'] == code
        command = row['command']
        assert '--read-only' in command and command[command.index('--network') + 1] == 'none'
        assert command[command.index('--user') + 1] == '1000:1000'
        if label == 'statics':
            assert len(proof['tools']) == 3 and all(r['exit'] == 0 for r in proof['tools'])
        else:
            assert proof['cases'] == count and proof['failures'] == failed
            assert proof['errors'] == proof['skips'] == 0
            assert len(proof['collected']) == count and len(set(proof['collected'])) == count
            assert proof['utf8_mode'] == (0 if label == 'pytest-A' else 1)
            assert f'{failed} failed' in stdout.decode() if failed else f'{count} passed' in stdout.decode()
            if failed:
                assert "['foreign-type-hash'] == []" in stdout.decode()
    return [r['label'] for r in receipt['results']]

assert audit_run('run0001', 'x86_64', 4, 1, 4) == ['pytest-B']
assert audit_run('run0002', 'x86_64', 0, 0, 0) == ['statics']
assert set(audit_run('run0003', 'x86_64', 87, 0, 0)) == {'pytest-A', 'pytest-B'}
assert set(audit_run('run0004', 'aarch64', 87, 0, 0)) == {'pytest-A', 'pytest-B'}
mutation = obj(here / 'mutation-run0001/receipt.json')
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after'] == p['source_pins']
rows = mutation['proof']['rows']
assert len(rows) == 5
for i, row in enumerate(rows):
    for stream in ('stdout', 'stderr'):
        raw = base64.b64decode(row[stream + '_b64'], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + '_sha256']
    out = base64.b64decode(row['stdout_b64']).decode()
    assert row['errors'] == row['skips'] == 0
    assert row['cases'] == (4 if i == 0 else 1)
    assert row['exit'] == (0 if i == 0 else 1)
    assert row['failures'] == (0 if i == 0 else 1)
    assert row['source_sha256'] == (p['source_pins'][source] if i == 0 else sha(old / source))
    assert ('4 passed' in out) if i == 0 else ("['foreign-type-hash'] == []" in out and '1 failed' in out)

target = here / 'root-review-01a16039.json'
assert not target.exists()
target.write_text(json.dumps({
    'status': 'CLOSED_BOUNDED_CACHE_FAKE_TRANSPORT_COMPONENT_REVIEW',
    'reviewer': '/root', 'packet_sha256': sha(packet),
    'source27_all_exact_base25_current': True, 'evidence216_and_external4_raw_exact': True,
    'whole_production_AST_only_mapping_delta_and_old83_test_AST_retained_plus4': True,
    'original_source_public4_functional_FAIL': True,
    'final_runtime': '87 EACH A/B x64 and ARM64; statics3 all0; no fail/error/skip',
    'fresh_causal': 'baseline4PASS;4 separate exact-original-source functional1FAIL, no error/skip; v1 prior12 mutants historical only',
    'source_review': 'Complete source and test read. Existing catalog/routing/wire reused; request detached before call; result revalidated and exact identity/deadline checked. Status never promotes readiness; no fallback or second registry. Refusals raised after owned references cleared.',
    'trust_limits': 'Supplied owner routing/readiness and mappings remain trusted integration inputs. MappingProxyType may wrap a foreign mapping; exact proxy type is not proof of callback-free backing storage. This receipt claims removal of the four concrete metaclass-hash effects, not arbitrary Python object isolation. No native time or provider readiness attestation from supplied DTOs.',
    'not_completed': 'No B2 grounding/real provider/account/model/production adapter/economic/ENTRY/LIVE/grant/MANIFEST or actual source adoption. B6/B7 future owner must establish trusted snapshots/readiness/time before use.',
    'runtime_rerun_actual_shared_edit_or_network': False
}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(target), 'sha256': sha(target), 'status': 'CLOSED_CACHE_ONLY', 'evidence_pins': 216}))
