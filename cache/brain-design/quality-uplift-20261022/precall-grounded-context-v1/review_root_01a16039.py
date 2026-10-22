"""Independent complete source/test, exact AST and terminal raw evidence audit."""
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
assert sha(packet) == 'a8ce59d72f8930d28cc6eceaa682526fd43fb8357dc3e49d13203cc19f965306'
p = load(packet)
assert len(p['source_pins']) == 32 and len(p['evidence_pins']) == 409 and len(p['external_pins']) == 13
for key, base in [('evidence_pins', here), ('external_pins', root)]:
    for name, row in p[key].items():
        file = base / name
        assert sha(file) == row['sha256'] and file.stat().st_size == row['bytes'], name
source, test = p['source'], p['tests']
parent = root / '.cache/ai-tools/provider-subscription-audit-20261021/grounded-transport-v1/source'
for name, digest in p['source_pins'].items():
    assert sha(here / 'source' / name) == digest
    if name not in (source, test):
        origin = parent / name if name.endswith(('providers/dispatch.py', 'providers/grounding.py')) else root / name
        assert sha(origin) == digest
assert not any('test_grounded_transport' in name or 'test_provider_dispatch' in name or 'conftest' in name for name in p['source_pins'])
before = ast.parse((here / 'runs/run0001/source' / source).read_bytes())
after = ast.parse((here / 'source' / source).read_bytes())
oldfn = next(n for n in before.body if isinstance(n, ast.FunctionDef) and n.name == '_prepare_closed')
newfn = next(n for n in after.body if isinstance(n, ast.FunctionDef) and n.name == '_prepare_closed')
oldtry = next(n for n in oldfn.body if isinstance(n, ast.Try))
newtry = next(n for n in newfn.body if isinstance(n, ast.Try))
oldassign = next(n for n in oldtry.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'tree' for t in n.targets) and isinstance(n.value, ast.Constant) and n.value.value is None)
positions = [i for i,n in enumerate(newtry.body) if isinstance(n, ast.Delete) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'tree']
assert len(positions) == 1
newtry.body[positions[0]] = copy.deepcopy(oldassign)
assert dump(after) == dump(before)
# The B1 known-field copier is the exact accepted helper after its local name change.
actual = ast.parse((here / 'source' / source).read_bytes())
copyfn = copy.deepcopy(next(n for n in actual.body if isinstance(n, ast.FunctionDef) and n.name == '_copy_request'))
parenttree = ast.parse((parent / 'src/trader_harness/providers/grounding.py').read_bytes())
original = next(n for n in parenttree.body if isinstance(n, ast.FunctionDef) and n.name == '_request')
copyfn.name = original.name
assert dump(copyfn) == dump(original)
oldtest = ast.parse((here / 'runs/run0004/source' / test).read_bytes())
newtest = ast.parse((here / 'source' / test).read_bytes())
fn = next(n for n in newtest.body if isinstance(n, ast.FunctionDef) and n.name == 'test_invalid_context_refuses_before_any_parser_or_transport')
changed, added = 0, 0
for node in ast.walk(fn):
    if isinstance(node, ast.Constant) and node.value == 'DOGEUSDT':
        node.value = 'ETHUSDT'
        changed += 1
    if isinstance(node, ast.If):
        kept = []
        for child in node.body:
            if isinstance(child, ast.Assert) and ast.unparse(child.test) == 'symbol not in pack.symbol_names()':
                added += 1
            else:
                kept.append(child)
        node.body = kept
assert (changed, added) == (1, 1) and dump(newtest) == dump(oldtest)
details = {}
for run, machine, failures in [('run0004', 'x86_64', 1), ('run0005', 'x86_64', 0), ('run0006', 'x86_64', 0), ('run0007', 'aarch64', 0)]:
    directory = here / 'runs' / run
    receipt = load(directory / 'receipt.json')
    assert receipt['network'] == 'none' and not receipt['root_repo_mount'] and not receipt['account_mounts']
    expected = receipt['source_before']
    assert receipt['source_after'] == expected and expected[source] == p['source_pins'][source]
    if run != 'run0004':
        assert expected == p['source_pins']
    checked = []
    for row in receipt['results']:
        label = row['label']
        stdout, stderr = [(directory / (label + '.' + stream + '.txt')).read_bytes() for stream in ['stdout', 'stderr']]
        assert hashlib.sha256(stdout).hexdigest() == row['stdout_sha256']
        assert hashlib.sha256(stderr).hexdigest() == row['stderr_sha256']
        markers = [line.removeprefix('DISPATCH_RESULT ') for line in stdout.decode().splitlines() if line.startswith('DISPATCH_RESULT ')]
        assert len(markers) == 1
        proof = json.loads(markers[0])
        assert proof == row['proof'] and proof['source_pins'] == expected and proof['machine'] == machine
        assert proof['python'].startswith('3.14.8 ') and proof['uid'] == 1000 and proof['home'] == '/home/tester'
        assert not proof['external_account_network_or_model_access'] and not proof['old_suite_rerun']
        if label == 'statics':
            assert row['exit'] == 0 and len(proof['tools']) == 3 and all(tool['exit'] == 0 for tool in proof['tools'])
        else:
            assert proof['cases'] == len(proof['collected']) == len(set(proof['collected'])) == 63
            assert all(node.startswith('::test_') for node in proof['collected'])
            assert proof['failures'] == failures and proof['errors'] == proof['skips'] == 0
            assert row['exit'] == (1 if failures else 0)
            assert proof['utf8_mode'] == (0 if label == 'pytest-A' else 1)
            assert ('1 failed, 62 passed' if failures else '63 passed') in stdout.decode()
            if failures:
                assert 'DID NOT RAISE' in stdout.decode() and 'candidate_unknown' in stdout.decode()
        checked.append({'label': label, 'exit': row['exit'], 'cases': proof.get('cases'), 'failures': proof.get('failures')})
    details[run] = checked
mutation = load(here / 'mutation-run0002/receipt.json')
assert mutation['exit'] == 0 and mutation['source_before'] == mutation['source_after'] == p['source_pins']
plan = load(here / 'mutation-run0002/plan.json')
rows = mutation['proof']['rows']
assert len(rows) == 11 and len(plan['mutants']) == 10 and len(set(plan['baseline_tests'])) == 8
for index, row in enumerate(rows):
    for stream in ['stdout', 'stderr']:
        data = base64.b64decode(row[stream + '_b64'], validate=True)
        assert hashlib.sha256(data).hexdigest() == row[stream + '_sha256']
        assert data == (here / 'mutation-run0002' / (row['id'] + '.' + stream + '.txt')).read_bytes()
    assert row['errors'] == row['skips'] == 0 and row['cases'] == (8 if index == 0 else 1)
    assert row['failures'] == (0 if index == 0 else 1) and row['exit'] == (0 if index == 0 else 1)
    text = (here / 'source' / source).read_text(encoding='utf-8')
    if index:
        spec = plan['mutants'][index - 1]
        assert row['id'] == spec['id'] and text.count(spec['before']) == 1
        text = text.replace(spec['before'], spec['after'])
    assert hashlib.sha256(text.encode()).hexdigest() == row['source_sha256']
    raw = base64.b64decode(row['stdout_b64']).decode()
    assert ('1 failed' in raw and ('AssertionError' in raw or 'Failed: DID NOT RAISE' in raw)) if index else '8 passed' in raw
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_BOUNDED_CACHE_PRECALL_SUPPLIED_CONTEXT_OWNER', 'reviewer': '/root',
    'packet_sha256': sha(packet), 'source32_base30_exact': True, 'evidence409_external13_exact': True,
    'complete_source_and_all_test_functions_read': True, 'whole_AST': 'Production only treeNone->deltree/comments from initial; acceptedB1 copier exact aftername; previous63 module exact except unknownfixtureETH->DOGE andassertnotinpack.',
    'raw_runtime': details, 'fresh_causal': '8baselinePASS;10functional1FAIL/0error/skip; allfinalmutanthashes reconstructed.',
    'review': 'Strict detached original capture before checked_call, explicit nonforecast candidate, no fabricated result. Every outbound/view independent. Real B1dispatch and B2parser reused; received/account/model/provider checked against original. ALLpublicshells no privatefreevars, clearself/inputs before freshfixederror; privatecheckers returnnormally and owner remainsusable. Fullpackcanonical/market/pertextUTF8 hashes distinct.',
    'limits': 'Supplied bytes/context only; does not prove user_textcontains pack, providerdelivery or exactactualwire framing. Privateattributes are ownership conventions, not arbitraryintrospection/allocation/concurrentprivategraph isolation. Existing Parsed/Abstain internalrepair messages retained. No clock/source/nativeorigin/READY/STRONG/quorum/risk/ENTRY/economic or actualB6/B8 runtime authority. Fixederror privacy only caughtException ownedframes, not asyncBaseException/callerframes/librarycopy erasure.',
    'actual_source_docs_memory_router_provider_account_modelcalls': False,
    'next': 'Separately claimed B6/B8 promptassembly/originaldeliveredbytes/journal/adapter integration and actualgates remain; do not describe cache owner as adopted.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': 'CLOSED_CACHE_ONLY'}))
