"""Independent closed source/raw audit, without imports or repeated tests."""
import ast
import base64
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
tree = lambda p: ast.parse(p.read_text(encoding='utf-8'))
dump = lambda n: ast.dump(n, include_attributes=False)
packet_path = here / 'packet.json'
assert sha(packet_path) == '5b73876c11fe741d08f00bc34e72f83fbb96f3a6ece65356255c0c43838ac765'
p = json.loads(packet_path.read_text())
pins = p['source_pins']
assert len(pins) == 30
assert {x.relative_to(here/'source').as_posix() for x in (here/'source').rglob('*') if x.is_file()} == set(pins)
for name, digest in pins.items():
    assert sha(here/'source'/name) == digest, name
base_dir = root/'subkeys-v1/source'
base = json.loads((root/'subkeys-v1/packet.json').read_text())['source_pins']
errors = 'src/trader_safebox/vault/errors.py'
assert len(base) == 28
for name, digest in base.items():
    assert sha(base_dir/name) == digest
    if name != errors:
        assert pins[name] == digest and (base_dir/name).read_bytes() == (here/'source'/name).read_bytes()
old, new = tree(base_dir/errors), tree(here/'source'/errors)
assert [dump(n) for n in old.body] == [dump(n) for n in new.body[:-2]]
assert [n.name for n in new.body[-2:]] == ['VaultKeyMissingError', 'VaultKeyWrongError']
for name, record in p['evidence_pins'].items():
    file = here/name
    assert file.stat().st_size == record['bytes'] and sha(file) == record['sha256'], name
for record in p['history_pins']:
    file = root/record['path']
    assert sha(file) == record['sha256'], str(file)
    if 'bytes' in record:
        assert file.stat().st_size == record['bytes']
old_source = here.parent/'source'/p['source']
assert sha(old_source) == p['nonce_callback_fix']['old_source']
old, new = tree(old_source), tree(here/'source'/p['source'])
old_seal = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == 'seal_payload')
new_seal = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == 'seal_payload')
new_seal.body = old_seal.body
assert dump(old) == dump(new), 'Changes exceed reviewed seal body'
old_tests = tree(here.parent/'source'/p['tests'])
new_tests = tree(here/'source'/p['tests'])
old_functions = {n.name:dump(n) for n in old_tests.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}
new_functions = {n.name:dump(n) for n in new_tests.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}
assert len(old_functions) == 19 and len(new_functions) == 20
assert all(new_functions[name] == value for name,value in old_functions.items())
golden_call = next(n.value for n in new_tests.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PUBLIC_GOLDEN' for t in n.targets))
assert isinstance(golden_call, ast.Call) and isinstance(golden_call.func, ast.Attribute) and golden_call.func.attr == 'fromhex'
golden = bytes.fromhex(ast.literal_eval(golden_call.args[0]))
assert len(golden) == p['golden']['bytes'] == 110
assert hashlib.sha256(golden).hexdigest() == p['golden']['sha256']
runtime = []
for run, machine in [('run0002','x86_64'),('run0003','aarch64')]:
    receipt = json.loads((here/'runs'/run/'receipt.json').read_text())
    assert receipt['source_before'] == receipt['source_after'] == pins
    assert receipt['network'] == 'none' and receipt['account_mounts'] is False and receipt['root_repo_mount'] is False
    for leg in ['A','B']:
        raw = (here/'runs'/run/('pytest-'+leg+'.stdout.txt')).read_text()
        row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert row['cases'] == 73 and row['cases_by_file'] == {'test_authenticated_payload.py':73}
        assert row['exit'] == row['failures'] == row['errors'] == row['skips'] == 0
        assert row['source_pins'] == pins and len(set(row['collected'])) == 73
        assert row['uid'] == 1000 and row['home'] == '/home/tester' and row['machine'] == machine
        assert row['python'].startswith('3.14.8 ') and row['utf8_mode'] == (leg == 'B')
        runtime.append({'machine':machine,'leg':leg,'cases':73})
raw = (here/'runs/run0001/statics.stdout.txt').read_text()
row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
assert row['source_pins'] == pins and len(row['tools']) == 3 and all(t['exit'] == 0 for t in row['tools'])
mutation = json.loads((here/p['mutations']['path']).read_text())
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after'] == pins
proof = mutation['proof']
assert proof['original_source_exact'] and len(proof['rows']) == 10
baseline,*mutants = proof['rows']
assert baseline['id'] == 'BASELINE' and baseline['cases'] == 6
assert baseline['exit'] == baseline['failures'] == baseline['errors'] == baseline['skips'] == 0
assert len({r['source_sha256'] for r in proof['rows']}) == 10
assert [r['id'] for r in mutants] == p['mutations']['ids']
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
assert mutants[-1]['source_sha256'] == p['nonce_callback_fix']['old_source']
out = here/'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
    'status':'CLEAR_OPAQUE_AUTHENTICATED_PRIMITIVE_CACHE_ONLY',
    'packet_sha256':sha(packet_path),'source_sha256':pins[p['source']],
    'source30_exact_base27_raw_exact_old_errors_ast_plus2':True,
    'old19_test_functions_covering72_cases_and_old_module_except_seal_body_ast_exact':True,
    'evidence_pins_checked':len(p['evidence_pins']),'history_pins_checked':len(p['history_pins']),
    'runtime':runtime,'statics3_all0':True,'fresh_functional_mutants':[r['id'] for r in mutants],
    'literal110_byte_golden_sha256':hashlib.sha256(golden).hexdigest(),
    'source_review':'Read complete module and all tests. Seal retains validated immutable key id and native AEAD owner before external nonce callback, uses held references and clears them in finally. Physical cap includes header and tag before callback. Original parser precedence preserved; native candidate tuple and native Subkeys validated before authentication, full original header as AAD, body including tag authenticated, fixed safe refusals outside foreign handlers. Exact old source causally fails new donor-called regression; no production imports or tests repeated in this audit.',
    'limits':'Opaque bytes only, cache only. Golden uses independently derived HMAC/header but same AESGCM backend. No nonce uniqueness, secure wiping of immutable/library copies, JSON/index/entry schema, signing authority, file I/O, atomic writer, rotation, runtime, mail, actual grants/MANIFEST adoption or full SI3 acceptance. Pydantic/TW2 and old fileformat-only placement/grants remain unresolved.'
},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'runtime':runtime,'functional_mutants':len(mutants)}))
