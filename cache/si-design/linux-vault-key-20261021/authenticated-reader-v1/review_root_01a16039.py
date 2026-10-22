"""Read-only independent source, test, AST, raw runtime and causal audit."""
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
dump = lambda n: ast.dump(n, include_attributes=False)
packet = here / 'packet.json'
assert sha(packet) == '4b72cd96d1bea464fc2f4c0d94cb49f55fa04f0f0eb5f34a7135fb70e5c3a17e'
p = load(packet)
assert (len(p['source_pins']), len(p['evidence_pins']), len(p['external_pins'])) == (20, 299, 8)
for field, base in [('evidence_pins', here), ('external_pins', root)]:
    for name, row in p[field].items():
        f = base / name
        assert sha(f) == row['sha256'] and f.stat().st_size == row['bytes'], name
source, test, errors = p['source'], p['tests'], p['errors']
parent = here.parent / 'composition-v1/source'
base = load(here / 'base-pins.json')
assert len(base) == 18 and set(p['source_pins']) == set(base) | {source, test}
for name, digest in p['source_pins'].items():
    f = here / 'source' / name
    assert sha(f) == digest
    if name in base:
        assert sha(parent / name) == base[name]
        if name != errors:
            assert digest == base[name]
old_errors = (parent / errors).read_bytes()
new_errors = (here / 'source' / errors).read_bytes()
assert new_errors.startswith(old_errors)
old = ast.parse(old_errors)
new = ast.parse(new_errors)
assert len(new.body) == len(old.body) + 3
assert all(dump(a) == dump(b) for a, b in zip(old.body, new.body))
assert [n.name for n in new.body[len(old.body):]] == ['VaultFileAbsentError', 'VaultPermissionError', 'VaultStorageError']
# All changes after the first static RED are the seven explicitly reviewed nodes.
old = ast.parse((here / 'runs/run0001/source' / source).read_bytes())
new = ast.parse((here / 'source' / source).read_bytes())
names = {'_components', '_fs_reason', '_directory_ok', '_file_ok', '_perform', '_close_once', '_io_closed'}
new.body = [copy.deepcopy(next(o for o in old.body if isinstance(o, ast.FunctionDef) and o.name == n.name)) if isinstance(n, ast.FunctionDef) and n.name in names else n for n in new.body if not (isinstance(n, ast.Assign) and any(isinstance(t, ast.Tuple) and [getattr(x, 'id', '') for x in t.elts] == ['_DIRECTORY_MODE', '_FILE_MODE'] for t in n.targets))]
assert dump(old) == dump(new)
# Exactly one incorrect eq=False record-identity oracle was corrected.
old = ast.parse((here / 'runs/run0005/source' / test).read_bytes())
new = ast.parse((here / 'source' / test).read_bytes())
oldfn = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == 'test_nonempty_native_authenticated_index_does_not_decrypt_entry')
newfn = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == oldfn.name)
pos = next(i for i, n in enumerate(newfn.body) if isinstance(n, ast.Assert) and ast.unparse(n.test) == 'len(result[1].entries) == len(index.entries) == 1')
oldassert = next(n for n in oldfn.body if isinstance(n, ast.Assert) and ast.unparse(n.test) == 'result[1].entries == index.entries')
assert all(isinstance(n, ast.Assert) for n in newfn.body[pos:pos + 3])
newfn.body[pos:pos + 3] = [copy.deepcopy(oldassert)]
assert dump(new) == dump(old)
details = {}
ids = None
for run, machine, failures in [('run0005', 'x86_64', 1), ('run0006', 'x86_64', 0), ('run0007', 'x86_64', 0), ('run0008', 'aarch64', 0)]:
    d = here / 'runs' / run
    receipt = load(d / 'receipt.json')
    expected = receipt['source_before']
    assert receipt['source_after'] == expected
    assert receipt['network'] == 'none' and not receipt['root_repo_mount'] and not receipt['account_mounts']
    assert expected[source] == p['source_pins'][source]
    if run != 'run0005':
        assert expected == p['source_pins']
    checked = []
    for row in receipt['results']:
        label = row['label']
        for stream in ['stdout', 'stderr']:
            assert sha(d / (label + '.' + stream + '.txt')) == row[stream + '_sha256']
        raw = (d / (label + '.stdout.txt')).read_text(encoding='utf-8')
        markers = [json.loads(line.split(' ', 1)[1]) for line in raw.splitlines() if line.startswith('SECRET_MASKER_RESULT ')]
        assert len(markers) == 1 and markers[0] == row['proof']
        proof = markers[0]
        assert proof['source_pins'] == expected and proof['machine'] == machine
        assert proof['python'].startswith('3.14.8 ') and proof['uid'] == 1000 and proof['home'] == '/home/tester'
        command = row['command']
        assert '--network' in command and command[command.index('--network') + 1] == 'none'
        assert '--read-only' in command and '--user' in command and command[command.index('--user') + 1] == '1000:1000'
        if label == 'statics':
            assert row['exit'] == 0 and len(proof['tools']) == 3 and all(t['exit'] == 0 for t in proof['tools'])
        else:
            assert proof['cases'] == len(proof['collected']) == len(set(proof['collected'])) == 70
            assert proof['failures'] == failures and proof['errors'] == proof['skips'] == 0
            assert row['exit'] == proof['exit'] == int(bool(failures))
            assert proof['utf8_mode'] == (0 if label == 'pytest-A' else 1)
            assert ('1 failed, 69 passed' if failures else '70 passed') in raw
            if ids is None:
                ids = set(proof['collected'])
            assert set(proof['collected']) == ids
            if failures:
                assert 'test_nonempty_native_authenticated_index_does_not_decrypt_entry' in raw and 'AssertionError' in raw
        checked.append({'label': label, 'exit': row['exit'], 'cases': proof.get('cases'), 'failures': proof.get('failures')})
    details[run] = checked
d = here / 'mutation-run0001'
receipt = load(d / 'receipt.json')
assert receipt['exit'] == 0 and receipt['source_before'] == receipt['source_after'] == p['source_pins']
for stream in ['stdout', 'stderr']:
    assert sha(d / (stream + '.txt')) == receipt[stream + '_sha256']
rows = receipt['proof']['rows']
plan = load(d / 'plan.json')
assert len(rows) == 13 and len(plan['mutants']) == 12 and len(set(plan['baseline_tests'])) == 11
for i, row in enumerate(rows):
    for stream in ['stdout', 'stderr']:
        data = base64.b64decode(row[stream + '_b64'], validate=True)
        assert hashlib.sha256(data).hexdigest() == row[stream + '_sha256']
        assert data == (d / (row['id'] + '.' + stream + '.txt')).read_bytes()
    assert row['errors'] == row['skips'] == 0 and row['cases'] == (11 if i == 0 else 1)
    assert row['failures'] == (0 if i == 0 else 1) and row['exit'] == (0 if i == 0 else 1)
    text = (here / 'source' / source).read_text(encoding='utf-8')
    if i:
        spec = plan['mutants'][i - 1]
        assert row['id'] == spec['id'] and text.count(spec['before']) == 1
        text = text.replace(spec['before'], spec['after'])
    assert hashlib.sha256(text.encode()).hexdigest() == row['source_sha256']
    raw = base64.b64decode(row['stdout_b64']).decode()
    assert ('1 failed' in raw and 'FAILED ' in raw and '::test_' in raw and 'ERROR collecting' not in raw) if i else '11 passed' in raw
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_BOUNDED_CACHE_AUTHENTICATED_READER', 'reviewer': '/root',
    'packet_sha256': sha(packet), 'source20_base17_exact_errors_append3': True, 'evidence299_external8_exact': True,
    'complete_final_source_and_all_tests_read': True,
    'ast': 'Entire old70 restored by replacing exactly3 new field/identity assertions with old eqFalse tuple assertion; entire first-static source restored via exactly7 reviewed functions and removal of documented mode constants. Parent18 pinned;17 exact and olderrors complete byteprefix/AST retained.',
    'raw_runtime': details, 'fresh_causal': '11 baseline PASS;12 fresh functional1FAIL/0error/skip; finalsource mutant hashes independently reconstructed.',
    'review': 'Detached whole typed key collection and namespace before first IO; invalid sentinel retains parser-first precedence. Component dirfd NOFOLLOW/CLOEXEC, fixedprimary, exact permissions/uid/regular checks before bytes. Bounded reads and physical snapshot before exactlyonce original authentication/index decode; no entry plaintext. Registered FD ownership, closeonce reverse cleanup, primary control exception precedence; closed fixed own errors after owned references dropped. No confirmed blocker in granted reader scope.',
    'limits': 'Cache read foundation only; not actual SI3/FileVault/writer/keyintake/importgrant/OPEN/READY/signing/deployment. Stable historical generation allowed; no latest/antirollback/durability claim. Controlled owner/device faults are not privileged native tests. Ordinary close ambiguity is not unconditional noleak. Caller/library immutable copies, asynchronous exceptions, arbitrary introspection/private graph mutation remain outside stated isolation. No old suite rerun or Hypothesis fuzz claim.',
    'actual_source_docs_memory_router_accounts_models_mutated': False,
    'next': 'Separate reviewed writer/lifecycle/actual importgrant and deployment scope required; this closure creates none.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': 'CLOSED_CACHE_ONLY'}))
