"""Record an already completed static bundle prepare; never launches a process."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
H4 = HERE.parents[1]
BUNDLE = H4 / 'bundles/KR0-18-CEF'
DRIVER = H4 / 'harness-v2-scratch-only'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path)}


def read(path):
    return json.loads(path.read_bytes())


bundle = read(BUNDLE / 'bundle.json')
manifest = read(BUNDLE / 'source-manifest.json')
catalogue = read(HERE / 'catalogue.json')
summary = read(HERE / '18-body-node-summary.json')
assert sha(BUNDLE / 'bundle.json') == 'c7c8bc1ab9e448b1c363c268bed7683c5f73086ec658bdc16ee21153abcc583f'
assert bundle['native_runs'] == 0 and bundle['mutation_acceptance_complete'] is False
assert len(bundle['prepared_ready_rows']) == len(catalogue['mutations']) == 18
assert bundle['source_files'] == manifest['files'] and len(bundle['source_files']) == 1257
assert bundle['catalogue_sha256'] == sha(HERE / 'catalogue.json') == sha(BUNDLE / 'catalogue.json')
assert bundle['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
for row in catalogue['mutations']:
    assert bundle['prepared_ready_rows'][row['id']] == {'original_sha256': row['base_sha256'], 'mutant_sha256': row['candidate_mutant_sha256']}
for name in ('common.py', 'host.py', 'inner.py', 'fresh_pytest.py'):
    assert (BUNDLE / name).read_bytes() == (DRIVER / name).read_bytes()
    assert sha(BUNDLE / name) == bundle['harness_sha256'][name]
receipt = {
    'status': 'KR0_18_CEF_FROZEN_PREPARED_NOT_EXECUTED_ROOT_NATIVE_RELEASE_PENDING',
    'bundle': pin(BUNDLE / 'bundle.json'),
    'catalogue': pin(HERE / 'catalogue.json'),
    'preparation_review': pin(HERE / 'preparation-review.json'),
    'dedup_first956': pin(HERE / 'dedup-first956.json'),
    'complete_bodies_diffs': pin(HERE / '18-bodies.patch'),
    'body_node_summary': pin(HERE / '18-body-node-summary.json'),
    'two_supersession_proposals': pin(HERE / 'two-supersessions-proposed.json'),
    'observed_prepare_tool_outcome': {'exit_code': 0, 'status': 'PREPARED_NOT_EXECUTED', 'ready_rows': 18, 'purpose': 'h4',
        'note': 'Observed host.py prepare terminal tool output, not a native runner result. Prepare verified archive, full1257 source inventory, all18 exact applications/compilations and unchanged source; no tests or Docker launched.'},
    'source_head': bundle['source_head'], 'source_manifest_sha256': bundle['source_manifest_sha256'],
    'source_archive_sha256': bundle['source_archive_sha256'],
    'validated_scratch_driver_byte_exact': {name: sha(BUNDLE / name) for name in ('common.py', 'host.py', 'inner.py', 'fresh_pytest.py')},
    'driver_release_review': pin(DRIVER / 'root-scratch-review.json'),
    'image_from_previously_frozen_bundle_not_reinspected_or_pulled': bundle['image_id'],
    'counts': {'original_retained_rows': 20, 'prepared_unique_payloads': 18, 'prior956_complete_duplicates': 0, 'within18_duplicates': 0,
               'source_paths': len(summary['target_paths']), 'unique_original_test_selectors': len(summary['unique_test_selectors']),
               'held_proposed_supersessions_zero_credit_pending_root': 2, 'native_tests_or_mutants_or_Docker_runs': 0, 'H4_credit': 0},
    'original20_catalogue_and_two_supersession_overlay_unchanged': True,
    'no_old_UNKNOWN_placeholder_or_later_required_kernel_transplant': True,
    'no_producer_tests_driver_or_tracked_file_changes': True,
    'next': 'Root reviews frozen18 bundle/dedup, explicitly decides two proposed SUPERSEDED dispositions, then independently releases native18 execution. Current preparation is not runtime acceptance.',
    'generator': pin(Path(__file__)),
}
target = HERE / 'finalization.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
print(json.dumps({'status': receipt['status'], 'finalization_sha256': sha(target), 'bundle_sha256': sha(BUNDLE / 'bundle.json'), 'catalogue_sha256': sha(HERE / 'catalogue.json'), 'counts': receipt['counts']}))
