"""Bind new published claim epoch; no gate/check repeats or product import."""
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BINDING = HERE.parent / 'native-configured-binding-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
previous_path = BINDING / 'whole-before-01a16039.json'
audit_path = BINDING / 'whole-independent-completed-audit-01a16039-v1.json'
assert sha(previous_path) == 'b240fa1107de7394322b0c99ba37510782e28d0d0eb0fcceec42e57082002336'
assert sha(audit_path) == '373b157bb2908c6f5e2f54e48ac6b090208ddf377e4f958e9f6f6def7196718e'
previous, audit = json.loads(previous_path.read_text()), json.loads(audit_path.read_text())
assert audit['acceptance_eligible'] and audit['gate_verdict'] == 'GREEN' and not audit['audit_findings']
head = 'd992815e0e42584877b8340641d2de131c0c9d38'
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == head and not git('status', '--porcelain')
names = set(filter(None, git('ls-files', '-z').split('\0')))
assert names == set(previous['pins']) and len(names) == 968
pins = {p: sha(ROOT / p) for p in sorted(names)}
changed = [p for p in names if pins[p] != previous['pins'][p]]
assert changed == ['docs/HANDOFF.md']
assert git('diff', '--name-only', previous['head'], head).splitlines() == ['docs/HANDOFF.md']
assert git('rev-parse', head + ':docs/HANDOFF.md') == git('hash-object', 'docs/HANDOFF.md')
meta = runpy.run_path(str(BINDING / 'observe_whole_freeze_v1.py'), run_name='source_metadata_only')
extras = previous['ignored_extra_file_pins_hash_only_no_config_content']
assert meta['inventory']() == names | set(extras)
assert all(sha(ROOT / p) == value for p, value in extras.items())
memories = {p: sha(Path(p)) for p in previous['shared_memory_pins']}
assert len(memories) == 2
out = HERE / 'prototype-before-d992815e-v1.json'
assert not out.exists()
result = {'schema': 'native-guard-cache-published-claim-epoch-freeze-v1', 'head': head, 'pins': pins, 'shared_memory_pins': memories, 'ignored_extra_file_pins_hash_only_no_config_content': extras, 'expected_source_count': 968, 'expected_snapshot_inventory_count': 969, 'published_delta_only': changed, 'all_other_967_original_paths_exact': True, 'previous_whole_source_freeze_sha256': sha(previous_path), 'previous_whole_audit_sha256': sha(audit_path), 'prior_positive2_bundle_sha256': '081991e7b2d9a12cc838ceea49d5ed8a6bbfecf22540f842b3eb0ceebf42db9b', 'old_positive2_not_transferred_to_new_candidate': True, 'product_import_tests_runtime_or_actual_edits': False, 'helper_sha256': sha(Path(__file__))}
out.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'published_delta': changed, 'same2_current': True, 'source968_inventory969_exact': True}))

