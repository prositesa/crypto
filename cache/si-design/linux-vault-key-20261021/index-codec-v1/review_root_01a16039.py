"""Independent final codec source, raw runtime and mutation audit; no imports/tests."""
import ast
import base64
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
packet = here / 'packet.json'
assert sha(packet) == '041aac7a17aaa51a4510a79aa05324c431aefef27fd996c942d23a5fa614fbe8'
p = json.loads(packet.read_text())
pins = p['source_pins']
assert len(pins) == 34
assert {f.relative_to(here/'source').as_posix() for f in (here/'source').rglob('*') if f.is_file()} == set(pins)
for name, digest in pins.items():
    assert sha(here/'source'/name) == digest, name
base_dir = here.parent/'entry-payload-v1'
base = json.loads((base_dir/'packet.json').read_text())['source_pins']
assert len(base) == 32
for name, digest in base.items():
    assert pins[name] == sha(base_dir/'source'/name) == digest
    assert (here/'source'/name).read_bytes() == (base_dir/'source'/name).read_bytes()
for rel, record in p['evidence_pins'].items():
    f = here/rel
    assert f.resolve().is_relative_to(here)
    assert f.stat().st_size == record['bytes'] and sha(f) == record['sha256'], rel
assert len(p['evidence_pins']) == 317
for rel, record in p['external_pins'].items():
    f = root/rel
    assert f.stat().st_size == record['bytes'] and sha(f) == record['sha256'], rel
runtime = []
collected = None
for run, machine in [('run0004','x86_64'),('run0005','aarch64')]:
    receipt = json.loads((here/'runs'/run/'receipt.json').read_text())
    assert receipt['source_before'] == receipt['source_after'] == pins
    assert receipt['network'] == 'none' and receipt['account_mounts'] is False and receipt['root_repo_mount'] is False
    for leg in ['A','B']:
        raw = (here/'runs'/run/('pytest-'+leg+'.stdout.txt')).read_text()
        row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert row['cases'] == 171 and row['cases_by_file'] == {'test_index_codec.py':171}
        assert row['exit'] == row['failures'] == row['errors'] == row['skips'] == 0
        assert row['source_pins'] == pins and len(set(row['collected'])) == 171
        if collected is None:
            collected = set(row['collected'])
        assert set(row['collected']) == collected
        assert row['uid'] == 1000 and row['home'] == '/home/tester' and row['machine'] == machine
        assert row['python'].startswith('3.14.8 ') and row['utf8_mode'] == (leg == 'B')
        runtime.append({'machine':machine,'leg':leg,'cases':171})
row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in (here/'runs/run0003/statics.stdout.txt').read_text().splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
assert row['source_pins'] == pins and len(row['tools']) == 3 and all(t['exit'] == 0 for t in row['tools'])
mutation = json.loads((here/p['mutations']['path']).read_text())
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after'] == pins
assert mutation['network'] == 'none' and mutation['account_mounts'] is False and mutation['root_repo_mount'] is False
for name, digest in pins.items():
    assert sha(here/'mutation-run0001/source'/name) == digest
proof = mutation['proof']
assert proof['original_source_exact'] and len(proof['rows']) == 14
baseline, *mutants = proof['rows']
assert baseline['id'] == 'BASELINE' and baseline['cases'] == 13
assert baseline['exit'] == baseline['failures'] == baseline['errors'] == baseline['skips'] == 0
assert len({r['source_sha256'] for r in proof['rows']}) == 14
assert baseline['source_sha256'] == pins[p['source']]
assert [r['id'] for r in mutants] == p['mutations']['ids']
for index, item in enumerate(proof['rows']):
    if index:
        assert item['cases'] == item['exit'] == item['failures'] == 1
        assert item['errors'] == item['skips'] == 0
    for stream in ['stdout','stderr']:
        data = base64.b64decode(item[stream+'_b64'],validate=True)
        assert hashlib.sha256(data).hexdigest() == item[stream+'_sha256']
        if stream == 'stdout':
            assert (b'1 failed' if index else b'13 passed') in data
            source, = [json.loads(line.removeprefix('SOURCE_PROOF ')) for line in data.decode().splitlines() if line.startswith('SOURCE_PROOF ')]
            assert source['sha256'] == item['source_sha256']
test_ast = ast.parse((here/'source'/p['tests']).read_text())
goldens = {}
for name, item in p['independent_goldens'].items():
    node, = [n.value for n in test_ast.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id == name for t in n.targets)]
    raw = ast.literal_eval(node)
    assert type(raw) is bytes and raw == item['ascii'].encode('ascii')
    assert len(raw) == item['bytes'] and hashlib.sha256(raw).hexdigest() == item['sha256']
    goldens[name] = item['sha256']
out = here/'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
    'status':'CLEAR_INDEX_CODEC_FOCUSED_CACHE_ONLY',
    'packet_sha256':sha(packet),'source_sha256':pins[p['source']],'test_sha256':pins[p['tests']],
    'source34_base32_raw_exact':True,'evidence_pins_checked':317,'external_pins_checked':len(p['external_pins']),
    'runtime':runtime,'statics3_all0':True,'functional_mutants':p['mutations']['ids'],
    'literal_goldens':goldens,
    'manual_review':'Read complete final module and tests, including exact 1MiB derived budget and one-byte-over independent stdlib oracle, 512 max-record preallocation spies, depth-before-parser, bounded u64 token/native guards, exact canonical/base64 roundtrip, context namespace and own-frame/hook privacy. No Secret/crypto/I/O/clock/wire imports. Exact final source/test epoch for all runtime and 13 new causal mutations. Old RED static snapshots retained; no tests/imports repeated by root audit.',
    'limits':'Cache only. Structural validation is not authentication; must follow unchanged envelope authentication with configured namespace. No actual SI3/grants/imports/MANIFEST/runtime/mail completion. Root-selected implementation defaults are not user answers. No nonce uniqueness, file persistence, clock, rotation or same-process/immutable-copy erasure guarantee.'
},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'runtime':runtime,'mutants':len(mutants)}))
