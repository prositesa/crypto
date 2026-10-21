"""Independent entry primitive source/raw/epoch review; no repeated tests/imports."""
import ast
import base64
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
packet_path = here/'packet.json'
assert sha(packet_path) == '11a08393183a0a96c22975e2ed3bcb2edf7ec116016be613bc8551d126d847dc'
p = json.loads(packet_path.read_text())
pins = p['source_pins']
assert len(pins) == 32
assert {x.relative_to(here/'source').as_posix() for x in (here/'source').rglob('*') if x.is_file()} == set(pins)
for name,digest in pins.items():
    assert sha(here/'source'/name) == digest, name
base_dir = here.parent/'authenticated-payload-v1/nonce-callback-v2'
base = json.loads((base_dir/'packet.json').read_text())['source_pins']
assert len(base) == 30
for name,digest in base.items():
    assert pins[name] == sha(base_dir/'source'/name) == digest
    assert (here/'source'/name).read_bytes() == (base_dir/'source'/name).read_bytes()
for name,record in p['evidence_pins'].items():
    file = here/name
    assert file.resolve().is_relative_to(here)
    assert file.stat().st_size == record['bytes'] and sha(file) == record['sha256'], name
for record in p['external_pins']:
    assert sha(here.parent/record['path']) == record['sha256']
runtime = []
for run,machine in [('run0008','x86_64'),('run0009','aarch64')]:
    receipt = json.loads((here/'runs'/run/'receipt.json').read_text())
    assert receipt['source_before'] == receipt['source_after'] == pins
    assert receipt['network'] == 'none' and receipt['account_mounts'] is False and receipt['root_repo_mount'] is False
    for leg in ['A','B']:
        raw = (here/'runs'/run/('pytest-'+leg+'.stdout.txt')).read_text()
        row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert row['cases'] == 82 and row['cases_by_file'] == {'test_entry_payload.py':82}
        assert row['exit'] == row['failures'] == row['errors'] == row['skips'] == 0
        assert row['source_pins'] == pins and len(set(row['collected'])) == 82
        assert row['uid'] == 1000 and row['home'] == '/home/tester' and row['machine'] == machine
        assert row['python'].startswith('3.14.8 ') and row['utf8_mode'] == (leg == 'B')
        runtime.append({'machine':machine,'leg':leg,'cases':82})
raw = (here/'runs/run0007/statics.stdout.txt').read_text()
row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
assert row['source_pins'] == pins and len(row['tools']) == 3 and all(t['exit'] == 0 for t in row['tools'])
mutation = json.loads((here/p['mutation_controls']['path']).read_text())
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after']
old_pins = mutation['source_before']
assert set(old_pins) == set(pins)
assert old_pins[p['tests']] == '0c19665da3776cd47dad046bfaf02059d68eeae6df44154bd284d29b9020179c'
for name,digest in old_pins.items():
    assert sha(here/'mutation-run0001/source'/name) == digest
    if name != p['tests']:
        assert digest == pins[name]
old = ast.parse((here/'mutation-run0001/source'/p['tests']).read_text())
new = ast.parse((here/'source'/p['tests']).read_text())
additions = [n for n in new.body if isinstance(n,ast.FunctionDef) and n.name == 'test_refusal_traceback_own_frames_clear_sensitive_locals']
assert len(additions) == 1
new.body.remove(additions[0])
assert ast.dump(old,include_attributes=False) == ast.dump(new,include_attributes=False)
proof = mutation['proof']
assert proof['original_source_exact'] and len(proof['rows']) == 11
baseline,*mutants = proof['rows']
assert baseline['id'] == 'BASELINE' and baseline['cases'] == 6
assert baseline['exit'] == baseline['failures'] == baseline['errors'] == baseline['skips'] == 0
assert len({r['source_sha256'] for r in proof['rows']}) == 11
assert [r['id'] for r in mutants] == p['mutation_controls']['ids']
assert baseline['source_sha256'] == pins[p['source']]
for index,item in enumerate(proof['rows']):
    if index:
        assert item['cases'] == item['exit'] == item['failures'] == 1
        assert item['errors'] == item['skips'] == 0
    for stream in ['stdout','stderr']:
        data = base64.b64decode(item[stream+'_b64'],validate=True)
        assert hashlib.sha256(data).hexdigest() == item[stream+'_sha256']
        if stream == 'stdout':
            assert (b'1 failed' if index else b'6 passed') in data
            source, = [json.loads(line.removeprefix('SOURCE_PROOF ')) for line in data.decode().splitlines() if line.startswith('SOURCE_PROOF ')]
            assert source['sha256'] == item['source_sha256']
golden_receipt = json.loads((here/p['golden']['path']).read_text())
assert golden_receipt['exit'] == 0 and golden_receipt['candidate_import'] is False
assert golden_receipt['network'] == 'none' and golden_receipt['account_mounts'] is False
golden_ast = next(n.value for n in old.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id == 'GOLDEN' for t in n.targets))
assert isinstance(golden_ast,ast.Call) and isinstance(golden_ast.func,ast.Attribute) and golden_ast.func.attr == 'fromhex'
golden = bytes.fromhex(ast.literal_eval(golden_ast.args[0]))
assert len(golden) == golden_receipt['result']['sealed_bytes'] == 35
assert golden == bytes.fromhex(golden_receipt['result']['sealed_hex'])
assert hashlib.sha256(golden).hexdigest() == golden_receipt['result']['sealed_sha256']
out = here/'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
    'status':'CLEAR_ENTRY_PRIMITIVE_FOCUSED_CACHE_ONLY',
    'packet_sha256':sha(packet_path),'source_sha256':pins[p['source']],'test_sha256':pins[p['tests']],
    'source32_and_base30_all_raw_exact':True,'evidence_pins_checked':len(p['evidence_pins']),
    'external_pins_checked':len(p['external_pins']),'runtime':runtime,'statics3_all0':True,
    'fresh10_functional_mutants_on_final_source_and_test80': [r['id'] for r in mutants],
    'mutation_epoch_limit':'Source1e4 unchanged. Entire test module AST unchanged after removing exactly one new parametrized2case own-locals function. Mutations ran test80; no claim they executed new locals82 assertions. Final82 ran freshly A/B on both architectures.',
    'literal35_byte_golden_sha256':hashlib.sha256(golden).hexdigest(),
    'manual_source_test_review':'Read complete module and all tests. Exact ASCII validators and literal namespace/name/key-id AAD under native entry AEAD. Real view.nbytes before allocation/callback, private mutable snapshot and released borrow before nonce callback, held key-id/AEAD/AAD, wipe finally even foreign callback/crypto refusals. Caller Secret not consumed by primitive. Sealed size65552 cap before decrypt; malformed/authentication/empty result refuse. Fixed outside-handler error mapping, removed sensitive parameter refs and nulled held refs; new tests inspect only own seal/refuse frames. Native actual AESGCM positive/golden/tamper/limits separate from explicit fake AEAD protocol injection. No Secret.reveal or I/O. No test or product import repeated by root audit.',
    'limits':'Cache only, no actual source/grants/contracts/MANIFEST adoption or SI3 completion. Same AES backend for golden, not independent AES implementation. No isolation against arbitrary same-process frame introspection; immutable/library copies not wipe-guaranteed. No nonce reuse policy, index/EntryRecord/JSON/timestamps/file I/O/atomicwriter/rotation/runtime/signing/mail. Eight index implementation choices and old placement/grants still need explicit root reconciliation.'
},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'runtime':runtime,'functional_mutants':len(mutants)}))
