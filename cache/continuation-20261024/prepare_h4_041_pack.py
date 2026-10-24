from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
archive = cache / 'linux-archives/P4-H4-041-BOUNDARY'
manifest_raw = (archive / 'manifest.json').read_bytes()
manifest = json.loads(manifest_raw)
assert manifest['head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
old_manifest = json.loads((cache / 'linux-archives/P4-RESIDUAL-CLOSURE/manifest.json').read_bytes())
changed = {name for name in manifest['files'] if manifest['files'][name] != old_manifest['files'].get(name)}
assert changed == {'docs/HANDOFF.md', 'tests/unit/risk/test_engine_boundaries.py'}
assert len(manifest['files']) == len(old_manifest['files']) == 1257
legacy_raw = (cache / 'h4-execution/packs/r9-reviewed/catalogue.json').read_bytes()
assert hashlib.sha256(legacy_raw).hexdigest() == '8b029280cabd86e7e53bb400f78bdf4759a9b32456e666c87e0990dc9c69abc9'
legacy = json.loads(legacy_raw)
row = copy.deepcopy(next(item for item in legacy['mutations'] if item['id'] == 'H4-R9-R9-M02-041'))
assert row['base_sha256'] == manifest['files'][row['path']]
node = 'tests/unit/risk/test_engine_boundaries.py::test_economic_depth_age_includes_equality_when_the_gate_also_allows_it'
row.update(tests=[node], primary_nodes=[node], recheck_restored=True,
           description='Economic-depth <= to < at an explicit conservative equal5s book/gate boundary; original default-policy test matrix retained.',
           disposition='Old041 survived15cases on0431127 (0credit). Only new3case witness is selected; native green baseline/actual equality assertion/byte restore/restored3 required.',
           expected_assertion={'any_message_contains': ['LIQUIDITY_UNKNOWN']})
pack = {'schema': 'h4-pack-v1', 'pack_id': 'R9-041-BOUNDARY',
        'source_head': manifest['head'], 'source_manifest_sha256': hashlib.sha256(manifest_raw).hexdigest(),
        'source_archive_sha256': manifest['archive_sha256'], 'mutations': [row],
        'unchanged_other_source_pins': 1255, 'original_tests_AST_and_bytes_retained': True,
        'expected': {'baseline': {'passed': 3}, 'mutant': {'passed': 2, 'failed': 1},
                     'failing_primary': node + '[0]', 'restored_recheck': {'passed': 3}},
        'distinct_new_cases': 3, 'native_total_case_executions_expected': 9,
        'old_survivor_evidence': str(cache / 'h4-execution/runs/R9-0431127/results.json')}
out = cache / 'h4-execution/packs/r9-041-boundary'
out.mkdir()
catalogue = out / 'catalogue.json'
catalogue.write_text(json.dumps(pack, indent=2) + '\n', encoding='utf-8')
bundle = cache / 'h4-execution/bundles/R9-041-BOUNDARY'
command = [sys.executable, '-I', str(cache / 'h4-execution/harness-v2/host.py'), 'prepare',
           '--source', str(archive / 'source'), '--manifest', str(archive / 'manifest.json'),
           '--archive', str(archive / 'source.zip'), '--catalogue', str(catalogue), '--bundle-dir', str(bundle),
           '--image-id', 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba', '--purpose', 'h4']
subprocess.run(command, cwd=root, check=True)
print(json.dumps({'catalogue_sha256': hashlib.sha256(catalogue.read_bytes()).hexdigest(),
                  'bundle_sha256': hashlib.sha256((bundle / 'bundle.json').read_bytes()).hexdigest(),
                  'status': 'PREPARED_NATIVE_NOT_RUN', 'source_head': manifest['head'], 'source_changes': sorted(changed)}), flush=True)
