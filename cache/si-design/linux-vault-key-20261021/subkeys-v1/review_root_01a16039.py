"""Independent derive-only source/raw audit; no tests or candidate imports repeated."""
import base64
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
packet_path = here / 'packet.json'
assert sha(packet_path) == '887b03a1ad0ab6ffe429760e0577fa9f87209d69a4d9693b73cea9e9013d9785'
packet = json.loads(packet_path.read_text())
pins = packet['source_pins']
assert len(pins) == 28
assert {p.relative_to(here / 'source').as_posix() for p in (here / 'source').rglob('*') if p.is_file()} == set(pins)
for name, digest in pins.items():
    assert sha(here / 'source' / name) == digest
base = json.loads((here.parent / 'file-header-v1/packet.json').read_text())['candidate_pins']
assert len(base) == 26 and {p: pins[p] for p in base} == base
for name, digest in base.items():
    assert sha(here.parent / 'file-header-v1/source' / name) == digest
for name, record in packet['evidence_pins'].items():
    path = here / name
    assert path.stat().st_size == record['bytes'] and sha(path) == record['sha256'], name
assert sha((here / packet['design']['path']).resolve()) == packet['design']['sha256']
runtime = []
for run, machine in (('run0003', 'x86_64'), ('run0004', 'aarch64')):
    receipt = json.loads((here / 'runs' / run / 'receipt.json').read_text())
    assert receipt['source_before'] == receipt['source_after'] == pins
    for leg in ('A', 'B'):
        raw = (here / 'runs' / run / ('pytest-' + leg + '.stdout.txt')).read_text()
        row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert row['cases'] == 39 and row['cases_by_file'] == {'test_subkeys.py': 39}
        assert row['exit'] == row['failures'] == row['errors'] == row['skips'] == 0
        assert row['source_pins'] == pins and len(set(row['collected'])) == 39
        assert row['uid'] == 1000 and row['home'] == '/home/tester' and row['machine'] == machine
        assert row['python'].startswith('3.14.8 ') and row['utf8_mode'] == (leg == 'B')
        runtime.append({'machine': machine, 'leg': leg, 'new_module_cases': 39})
raw = (here / 'runs/run0002/statics.stdout.txt').read_text()
row, = [json.loads(line.removeprefix('SECRET_MASKER_RESULT ')) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
assert row['source_pins'] == pins and len(row['tools']) == 3 and all(t['exit'] == 0 for t in row['tools'])
mutation = json.loads((here / 'mutation-run0001/receipt.json').read_text())
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after']
proof = mutation['proof']
assert proof['original_source_exact'] and len(proof['rows']) == 8
baseline, *mutants = proof['rows']
assert baseline['id'] == 'BASELINE' and baseline['cases'] == 4
assert baseline['exit'] == baseline['failures'] == baseline['errors'] == baseline['skips'] == 0
assert len({r['source_sha256'] for r in proof['rows']}) == 8
for index, item in enumerate(proof['rows']):
    if index:
        assert item['cases'] == item['exit'] == item['failures'] == 1
        assert item['errors'] == item['skips'] == 0
    for stream in ('stdout', 'stderr'):
        data = base64.b64decode(item[stream + '_b64'], validate=True)
        assert hashlib.sha256(data).hexdigest() == item[stream + '_sha256']
        if stream == 'stdout':
            assert (b'1 failed' if index else b'4 passed') in data
            source, = [json.loads(line.removeprefix('SOURCE_PROOF ')) for line in data.decode().splitlines() if line.startswith('SOURCE_PROOF ')]
            assert source['sha256'] == item['source_sha256']
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
    'status': 'CLEAR_DERIVE_ONLY_CACHE_FOUNDATION', 'packet_sha256': sha(packet_path),
    'all28_source_pins_and_inherited26_raw_exact': True,
    'all_evidence_pins_exact': len(packet['evidence_pins']), 'runtime': runtime,
    'statics3_all0': True, 'new7_functional_mutants_raw_checked': [r['id'] for r in mutants],
    'source_review': 'Read complete new source and all new tests. Three exact HKDF-SHA256 salt=None domains, independent HMAC/RFC public oracle, native VaultKey/real borrowed nbytes, caller-owned master, finally wipes externally held mutable buffers, released views and removed foreign exception context. Distinct opaque AESGCM owners; redacted/no-copy/no-pickle Subkeys.',
    'limits': 'Cache only. Frozen parser26 and earlier module proofs reused without rerun. Opaque AEAD/library/interpreter copies have no wipe guarantee. Separate subkeys placement needs future actual safe-box grant reconciliation. No file/entry sealing, I/O, atomic writer, rotation, runtime, MANIFEST, mail or SI3 acceptance.'
}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'runtime': runtime, 'new_mutants': len(mutants)}))
