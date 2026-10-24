"""Record the static preparation terminal result; no native execution is started."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
H4 = HERE.parents[1]
BUNDLE = H4 / 'bundles/INDEP02-NATIVE-59AC'
DRIVER = H4 / 'harness-composite-proposal'


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def read(path):
    return json.loads(path.read_bytes())


bundle = read(BUNDLE / 'bundle.json')
manifest = read(BUNDLE / 'source-manifest.json')
catalogue = read(HERE / 'catalogue.json')
assert pin(BUNDLE / 'bundle.json')['sha256'] == 'af1f735437f22c5d05dcb45f6f268e537c187e40b8b5a72f0b16dd6e11be1145'
assert bundle['source_head'] == '59ac6ae2515365fbd17cb19191cd3c356742e8d4'
assert bundle['source_files'] == manifest['files'] and len(bundle['source_files']) == 1275
assert bundle['native_runs'] == 0 and bundle['mutation_acceptance_complete'] is False
assert pin(BUNDLE / 'catalogue.json')['sha256'] == pin(HERE / 'catalogue.json')['sha256'] == bundle['catalogue_sha256']
row = catalogue['mutations'][0]
assert len(catalogue['mutations']) == len(bundle['prepared_ready_rows']) == 1
assert bundle['prepared_ready_rows'][row['id']]['complete_payload_sha256'] == row['complete_payload_sha256']
assert len(row['targets']) == len(bundle['prepared_ready_rows'][row['id']]['targets']) == 2
for name in ('common.py', 'host.py', 'inner.py', 'fresh_pytest.py'):
    assert (BUNDLE / name).read_bytes() == (DRIVER / name).read_bytes()
    assert pin(BUNDLE / name)['sha256'] == bundle['harness_sha256'][name]
receipt = {
    'status': 'INDEP02_59AC_EXACT_TWO_TARGET_SINGLE_PRIMARY_FROZEN_PREPARED_NOT_EXECUTED',
    'bundle': pin(BUNDLE / 'bundle.json'), 'catalogue': pin(HERE / 'catalogue.json'),
    'source_review': pin(HERE / 'source-review.json'),
    'two_target_patch': pin(HERE / 'two-target.patch'),
    'required_runtime_proofs': pin(HERE / 'runtime-review-requirements.json'),
    'head': bundle['source_head'], 'source_manifest_sha256': bundle['source_manifest_sha256'],
    'source_archive_sha256': bundle['source_archive_sha256'], 'full_inventory_files': 1275,
    'native_selection': row['tests'], 'complete_payload_sha256': row['complete_payload_sha256'],
    'both_actual_targets': bundle['prepared_ready_rows'][row['id']]['targets'],
    'observed_host_prepare_exit': 0, 'observed_host_prepare_status': 'PREPARED_NOT_EXECUTED',
    'unchanged_validated_composite_driver_pins': {name: pin(BUNDLE / name)['sha256'] for name in ('common.py', 'host.py', 'inner.py', 'fresh_pytest.py')},
    'original_INDEP02_obligation_only': True, 'new_own20_credit': 0, 'fresh_kill_credit': 0,
    'planned_minimum_native_work': {'fresh_metadata_baseline': 1, 'complete_conceptual_entry_core_fault': 1, 'fresh_restored_green': 1},
    'prior_functional10GREEN_replay': False, 'native_or_Docker_or_test_execution_by_preparer': 0,
    'tracked_source_test_or_manifest_changes': 0,
    'runtime_acceptance_not_inferred': 'Root must review/release; subsequent raw audit must demonstrate actual native emitted approval quantity and categorical G6 call AssertionError from unchanged SI1/FakeGuard, both actual target module proofs and complete backups/private/source/restoredGREEN. No half-target credit or generic rejection.',
    'generator': pin(Path(__file__)),
}
target = HERE / 'finalization.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
print(json.dumps({'status': receipt['status'], 'finalization': pin(target), 'bundle': receipt['bundle']}))
