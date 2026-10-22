"""Root raw-byte and inverse-AST review of the bounded NEW5 preparation."""
import ast
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()
load = lambda p: json.loads(p.read_bytes())
packet = load(here / 'packet.json')
assert sha((here / 'packet.json').read_bytes()) == 'ceb56b9db2a48224cd46bbb17f88032ffda5c9f9586ea143c4cd2749ab7a0ffe'
for group, base, count in [('evidence_pins', here, 151), ('external_pins', root, 37)]:
    assert len(packet[group]) == count
    for name, digest in packet[group].items():
        assert sha((base / name).read_bytes()) == digest, name
source = here / 'source'
parent = here.parent / 'source'
pins = packet['source31_pins']
new = {r['path']: r['sha256'] for r in packet['candidate5_for_future_root_claim']}
assert len(pins) == 31 and len(new) == 5
assert all(sha((source / name).read_bytes()) == digest for name, digest in pins.items())
assert all(sha((root / name).read_bytes()) == digest for name, digest in pins.items() if name not in new)
assert all(not (root / name).exists() for name in new)

def normalized(tree, *, undo=False):
    if undo:
        doc = tree.body[0]
        if isinstance(doc, ast.Expr) and isinstance(doc.value, ast.Constant) and isinstance(doc.value.value, str):
            doc.value.value = 'Cache-only ' + doc.value.value
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == 'tests.unit.brain.provider_dispatch_fixture':
                node.module = 'trader_harness.providers.dispatch'
    imports = []
    body = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            # Ruff may merge/split imports and sort; preserve every binding separately.
            for alias in node.names:
                imports.append((type(node).__name__, getattr(node, 'module', ''), getattr(node, 'level', 0), alias.name, alias.asname))
        else:
            body.append(node)
    return sorted(imports, key=repr), ast.dump(ast.Module(body=body, type_ignores=tree.type_ignores), include_attributes=False)

counts = [0, 0]
for name in new:
    current = (source / name).read_bytes()
    if 'provider_dispatch_fixture' in name:
        original = (parent / 'src/trader_harness/providers/dispatch.py').read_bytes()
        assert current == original
        assert not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in ast.walk(ast.parse(current)))
        continue
    original = (parent / name).read_bytes()
    before, after = ast.parse(original), ast.parse(current)
    if name.startswith('src/'):
        assert current == original.replace(b'Cache-only ', b'', 1)
        assert normalized(before) == normalized(after, undo=True)
    else:
        # Only the dispatch import changes in tests; module documentation stays exact.
        for node in ast.walk(after):
            if isinstance(node, ast.ImportFrom) and node.module == 'tests.unit.brain.provider_dispatch_fixture':
                node.module = 'trader_harness.providers.dispatch'
        assert normalized(before) == normalized(after)
        counts[0] += sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in ast.walk(before))
        counts[1] += sum(isinstance(n, ast.Assert) for n in ast.walk(before))
assert counts == [46, 146]
for run, label in [('run0001', 'statics'), ('run0002', 'production-import-B')]:
    folder = here / 'runs' / run
    receipt = load(folder / 'receipt.json')
    assert receipt['label'] == label and receipt['exit'] == 0
    assert receipt['source_before'] == receipt['source_after'] == pins
    assert all(sha((folder / 'source' / name).read_bytes()) == digest for name, digest in pins.items())
    assert receipt['network'] == 'none' and receipt['platform'] == 'linux/amd64'
    assert not receipt['root_project_mount'] and not receipt['account_mounts']
    assert receipt['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    for stream in ['stdout', 'stderr']:
        assert sha((folder / (label + '.' + stream + '.txt')).read_bytes()) == receipt[stream + '_sha256']
    proof = receipt['proof']
    if label == 'statics':
        assert len(proof['tools']) == 3 and all(r['exit'] == 0 for r in proof['tools'])
        assert proof['architecture_findings'] == proof['scanner_exemptions_or_grants'] == []
    else:
        assert proof['tests_executed'] == proof['cases'] == 0
        assert not proof['test_modules_or_fixture_loaded']
        assert proof['no_harness_or_core_or_tests_loaded']
        assert proof['single_error_class_and_function_binding'] and proof['canonical_class_module_names']
peer = here / 'completed-preparation-independent-peer-r11-v1.json'
assert sha(peer.read_bytes()) == '085872a9399a88dadf2e5722db747865e709d5be4832d37ac1cefddf3583406b'
out = here / 'completed-preparation-root-review.json'
assert not out.exists()
out.write_text(json.dumps({'verdict': 'CLEAR_CACHE_PREPARATION_ONLY', 'packet_sha256': sha((here / 'packet.json').read_bytes()),
    'peer_sha256': sha(peer.read_bytes()), 'raw_evidence151_external37_source31_base26': True,
    'inverse_AST_functions46_assertions146': True, 'candidate5': new,
    'statics3_and_original_scanners': True, 'fresh_production_import_zero_tests': True,
    'actual_adoption_or_138_execution': False,
    'next': 'Publish exact5 claim, adopt exactbytes and run actual full modules; preserve nativequality wholeRED.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes())}))
