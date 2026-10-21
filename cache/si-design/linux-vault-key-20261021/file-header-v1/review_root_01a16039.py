"""Independent structural-header review; no candidate execution or tests repeated."""
import ast
import base64
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
sha = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
packet_path = here/'packet.json'
assert sha(packet_path) == 'ba21da593e1a88ae3523c7fc60e4a5c377180832e844f0a3d585a4e9058546e0'
packet = json.loads(packet_path.read_text())
assert len(packet['candidate_pins']) == 26 and len(packet['base23_paths_raw_exact']) == 23
for name,digest in packet['candidate_pins'].items():assert sha(here/'source'/name) == digest
for name,digest in packet['base23_paths_raw_exact'].items():
    assert sha(here/'source'/name) == sha(here.parent/'vault-contract-v1/source'/name) == digest
for name,digest in packet['evidence_pins'].items():assert sha(here/name) == digest
old = ast.parse((here.parent/'vault-contract-v1/source/src/trader_safebox/vault/errors.py').read_bytes())
new = ast.parse((here/'source/src/trader_safebox/vault/errors.py').read_bytes())
assert [n.name for n in new.body[-2:]] == ['VaultFileCorruptError','VaultFormatError']
assert ast.dump(ast.Module(body=new.body[:-2],type_ignores=new.type_ignores)) == ast.dump(old)
runtime = []
for run,machine in (('run0003','x86_64'),('run0004','aarch64')):
    for leg in ('A','B'):
        text = (here/'runs'/run/('pytest-'+leg+'.stdout.txt')).read_text()
        row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in text.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert row['cases'] == 125 and row['exit'] == row['failures'] == row['errors'] == row['skips'] == 0
        assert row['source_pins'] == packet['candidate_pins']
        assert row['uid'] == 1000 and row['home'] == '/home/tester' and row['machine'] == machine
        assert row['python'].startswith('3.14.8 ') and row['utf8_mode'] == (leg=='B')
        runtime.append({'machine':machine,'leg':leg,'new_module_cases':125})
text = (here/'runs/run0002/statics.stdout.txt').read_text()
row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in text.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
assert len(row['tools']) == 3 and all(v['exit']==0 for v in row['tools'])
assert row['source_pins'] == packet['candidate_pins']
mutation = json.loads((here/'mutation-run0001/receipt.json').read_text())
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after']
proof = mutation['proof'];assert proof['original_source_exact'] and len(proof['rows']) == 7
base,*mutants = proof['rows']
assert base['id'] == 'BASELINE' and base['cases']==6 and base['exit']==base['failures']==base['errors']==base['skips']==0
assert len({r['source_sha256'] for r in proof['rows']}) == 7
for i,row in enumerate(proof['rows']):
    if i:
        assert row['cases']==row['exit']==row['failures']==1 and row['errors']==row['skips']==0
    raw = base64.b64decode(row['stdout_b64'],validate=True)
    assert hashlib.sha256(raw).hexdigest() == row['stdout_sha256']
    assert (b'1 failed' if i else b'6 passed') in raw and row['source_sha256'].encode() in raw
assert 'tests/safebox/vault/test_file_header.py' in (here/'run_inner.py').read_text()
out = here/'root-review-01a16039.json';assert not out.exists()
out.write_text(json.dumps({'status':'CLEAR_PURE_STRUCTURAL_HEADER_CACHE_FOUNDATION',
 'packet_sha256':sha(packet_path),'all26_candidate_base23_and_raw_evidence_pins_exact':True,
 'all_previous_error_AST_exact_plus2_fixed_message_classes':True,'runtime':runtime,
 'final3_statics_all0':True,'new6_behavioral_mutants_raw_checked':[r['id'] for r in mutants],
 'source_review':'Read complete parser and all125 new test cases. Exact64 big-endian independent golden/offsets, native bytes only,1MiB framing/knownIDs, deleted owned data/header before closed errors, frozen metadata. Body0/15 and u64zero/max explicitly structural; no authentication/key identity/tag minimum inferred.',
 'limits':'No crypto/HKDF/seal/open body/file IO/writer/rotation/actual safe-box/MANIFEST/root/mail/SI3 acceptance. Historical predecessor proofs not recredited or rerun.'},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'runtime':runtime,'new_mutants':len(mutants)}))
