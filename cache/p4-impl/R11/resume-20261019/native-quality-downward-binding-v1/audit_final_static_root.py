"""Close final source6/static preparation; no donated runtime or old type epoch."""
import ast
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
packet_path = here / 'candidate6-static-preparation-packet-01a16039.json'
assert sha(packet_path) == '36d9f35c194112bb7d8ecf3ebe11551bd6deefb62092252d1a9685579147ce7a'
p = load(packet_path)
e = p['evidence_manifest']
assert sha(here / e['path']) == e['sha256']
evidence = load(here / e['path'])
assert len(evidence) == e['entries'] == 218
for row in evidence:
    f = here / row['path']
    assert f.stat().st_size == row['bytes'] and sha(f) == row['sha256'], row['path']
pins = p['paths6_pins']
assert len(pins) == 6
for folder in ['candidate6', p['frozen_source6_snapshot']]:
    assert all(sha(here / folder / n) == d for n, d in pins.items())
assert all(sha(root / n) == d for n, d in p['preimage5_pins'].items())
statics = load(here / p['statics']['receipt'])
assert sha(here / p['statics']['receipt']) == p['statics']['sha256']
assert statics['exit'] == 0 and statics['source6_pins'] == pins and statics['assembly_after_exact']
assert not statics['actual_edits'] and not statics['root_project_or_account_mount']
assert statics['functional_tests_executed'] == 0
assembly = here / 'statics/run0003/assembly'
assert all(sha(assembly / n) == d for n, d in statics['assembly_pins'].items())
assert all(sha(root / n) == d for n, d in statics['base_readonly_static_assembly_pins'].items())
proof = statics['proof']
assert len(proof['tools']) == 3 and all(row['exit'] == 0 for row in proof['tools'])
assert proof['original_HYG_scope_findings'] == proof['scanner_exemptions_or_grants'] == []
assert not proof['product_runtime_imports'] and proof['functional_tests_executed'] == 0
assert proof['uid'] == 1000 and proof['HOME'] == '/home/tester'
assert proof['python'].startswith('3.14.8 ') and proof['machine'] == 'x86_64'
for key in ['root_source5_original_epoch', 'final_inverse_AST', 'publisher_typing_only_epoch']:
    row = p['source_proofs'][key]
    assert sha(here / row['path']) == row['sha256']
old = ast.parse((here / 'typing-epoch0002-before/src/trader/marketdata/publisher.py').read_bytes())
new = ast.parse((here / 'candidate6/src/trader/marketdata/publisher.py').read_bytes())
get = lambda tree: next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_produce_native_quality')
before, after = get(old), get(new)
assert isinstance(after.body[1], ast.AnnAssign) and after.body[1].target.id == 'run_native'
after.body.pop(1)
assert isinstance(after.body[-1], ast.Return) and after.body[-1].value.func.id == 'run_native'
after.body[-1].value.func.id = 'run'
assert ast.dump(before, include_attributes=False) == ast.dump(after, include_attributes=False)
out = here / 'final-source6-static-root-review.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLEAR_FINAL_SOURCE6_STATIC_ONLY', 'packet_sha256': sha(packet_path),
    'raw_evidence218_exact': True, 'paths6_pins': pins,
    'full_prod4_diff_old_cleanup_and_full_NEWtest_read': True,
    'old224_functions_whole_Ops_CAS_root_predicates_and_assertions_retained': True,
    'publisher_final_typing_only_identity_preserved': True,
    'Linux_statics3_and_original_scanners_zero': True,
    'actual_functional_collection_or_whole_acceptance': False,
    'NEW16_is_forecast_only': True, 'RED_static_epochs1_2_retained': True,
    'next': 'After peer closes publish exact actual6 claim, adopt only6 and run actual native+architecture focused checks then combined whole.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out)}))
