"""Bind existing exact-source release evidence; metadata only, no product execution."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess

REPO = Path('C:/Users/NSDAA/CRYPTO')
AREA = REPO / '.cache/integration/public-data-final-20261125'

def load(path):
    return json.loads(path.read_bytes())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def bind(path):
    return {'path': path.relative_to(REPO).as_posix(), 'sha256': sha(path)}

release_path = AREA / 'qualified-release.json'
release = load(release_path)
activation_path = AREA / 'metadata-activation.json'
activation = load(activation_path)
review_path = AREA / 'review-8928e6f.json'
review = load(review_path)
assert activation['release_sha256'] == sha(release_path)
assert activation['review_sha256'] == sha(review_path) == release['review']['sha256']
assert review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY' and not review['findings']
assert release['qualified_head'] == review['head'] == activation['qualified_head']
assert release['merged_commit'] == activation['merged_commit']

summary = load(AREA / 'qualifications-final.json')
legs = []
for rel in release['qualifications']:
    path = REPO / rel
    result = load(path)
    reported = summary['legs'][result['label']]
    assert result['head'] == release['qualified_head'] and result['status'] == 'GREEN'
    assert result['exit'] == result['pregate_exit'] == result['gate_exit'] == 0
    assert result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and result['worktree_removed']
    assert result['before']['tracked_index_sha256'] == result['after']['tracked_index_sha256']
    assert result['archive_sha256'] == reported['archive_sha256']
    archive = Path(result['archive'])
    assert archive.exists()
    receipt = Path(result['receipt'])
    assert receipt.exists()
    legs.append({'label': result['label'], 'target': result['target'], 'leg': result['leg'], 'result': bind(path), 'receipt': bind(receipt), 'status': result['status'], 'outcomes': reported['outcomes'], 'seconds': reported['seconds'], 'identity': result['identity'], 'archive': {'path': archive.relative_to(REPO).as_posix(), 'sha256': result['archive_sha256'], 'bytes': archive.stat().st_size, 'verification': 'Reused original qualifying receipt/archive proof; archive not rehashed or rerun for this rollup.'}, 'owned_frozen_worktree_removed': result['worktree_removed']})

live_path = AREA / 'release-218-live-9payloads.json'
live = load(live_path)
obs2_path = AREA / 'production-deploy-observation-2.json'
obs2 = load(obs2_path)
expected = {}
for item in release['files']:
    rel = item['path']
    if rel.startswith(('scripts/', 'deploy/')):
        name = Path(rel).name
        raw = subprocess.run(['git', 'show', release['merged_commit'] + ':' + rel], cwd=REPO, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
        assert hashlib.sha256(raw).hexdigest() == item['sha256']
    elif rel.endswith('pinned-market-symbols.json'):
        name = 'market-symbols.json'
    else:
        assert rel.endswith('aggTrades-plan.json')
        name = 'aggTrades-seed-plan.json'
    expected[name] = item['sha256']
assert len(expected) == 9 and expected == live['payload_sha256']
assert all(expected[name] == value for name, value in obs2['source'].items())
assert not live['read_errors']

pair_summary = {}
for mode, pair in live['modes'].items():
    launcher = pair['launcher']
    assert launcher and len(pair['workers']) == 1
    worker = pair['workers'][0]
    assert worker['ppid'] == launcher['pid'] and worker['pgrp'] == worker['sid'] == launcher['pid']
    assert launcher['pgrp'] == launcher['sid'] == launcher['pid']
    assert any(lock['flock_write'] and lock['path'].endswith('/' + mode + '.launcher.lock') for lock in launcher['locks'])
    assert worker['locks'] and all(lock['flock_write'] for lock in worker['locks'])
    pair_summary[mode] = {'launcher_pid': launcher['pid'], 'worker_pid': worker['pid'], 'session': launcher['sid'], 'real_flocks_proved': True, 'launcher_flock_paths': [lock['path'] for lock in launcher['locks']], 'worker_flock_paths': [lock['path'] for lock in worker['locks']]}
assert len(pair_summary) == 7

size1_path, size2_path = AREA / 'production-after-sizes-1.json', AREA / 'production-after-sizes-2.json'
size1, size2 = load(size1_path), load(size2_path)
seconds = size2['read_started_epoch'] - size1['read_started_epoch']
added_bytes = size2['present_size_matched_bytes'] - size1['present_size_matched_bytes']
assert added_bytes == 139827736 and size1['present_size_matched_files'] == 1002 and size2['present_size_matched_files'] == 1055

old_diag = REPO / '.cache/integration/diagnostics/DIAG-OKX-MARGIN-OLD-B/diagnostic.json'
fixed_diag = REPO / '.cache/integration/diagnostics/DIAG-OKX-RELOAD-REPAIRED-B/diagnostic.json'
fixed_stdout = fixed_diag.with_name('diagnostic.stdout.txt')
fixreview = REPO / '.cache/integration/okx-margin-reload-20261125/review-fcac753.json'
assert load(old_diag)['exit'] == 1 and load(fixed_diag)['exit'] == 0
assert '84 passed in 19.00s' in fixed_stdout.read_text(encoding='utf-8')
assert sha(fixreview) == '7047209eef5550f23519badaaf2188cc5de6781e52f77c4145d928b4cc65f7ac'

events = {area: {kind: facts for kind, facts in rows['latest'].items() if kind.startswith('liquidations')} for area, rows in live['liquidation_areas'].items()}
result = {
    'format': 1,
    'recorded_utc': dt.datetime.now(dt.UTC).isoformat(),
    'status': 'PR218_MERGED_OFFICIALLY_DEPLOYED_9PAYLOADS_MATCH_7OWNED_WORKERS_DURABLE_PROGRESS',
    'pull_request': 'https://github.com/prositesa/crypto/pull/218',
    'qualified_head': release['qualified_head'],
    'merged_commit': release['merged_commit'],
    'release': bind(release_path), 'source_review': bind(review_path),
    'qualifications_summary': bind(AREA / 'qualifications-final.json'), 'four_qualifying_legs': legs,
    'metadata_activation': bind(activation_path),
    'metadata_activation_review': bind(AREA / 'metadata-activation-review.json'),
    'deployment': {'tool': 'official scripts/sync_state.py deploy', 'attempt': 5, 'log': bind(AREA / 'deploy-attempt-5.log'), 'exit_code': 0, 'exit_evidence': 'Root observed official execution completion EXIT0; the attached deployment log records three successful copies plus trailing sync, without its own numeric exit marker.', 'selected_entries_in_order': activation['selected_deploy_order'], 'refused_prior_attempts_preserved': [bind(AREA / ('deploy-attempt-' + str(index) + '.log')) for index in range(1, 5)], 'production_payloads': expected},
    'runtime': {'initial_seven_source_and_ownership_observation': bind(obs2_path), 'post_command_complete_9payload_and_ownership_observation': bind(live_path), 'post_command_observed_utc': live['observed_utc'], 'nine_payload_hashes_match': True, 'seven_known_scripts_match_at_obs2': True, 'read_errors': live['read_errors'], 'all7_single_owned_pairs': pair_summary, 'archive_worker_transition': {'fresh_activation_bound_old_pid': activation['archive_worker_pid'], 'actual_replacement_pid': pair_summary['archive']['worker_pid'], 'liquidation_collector_pid': pair_summary['liquidations']['worker_pid']}, 'durable_liquidation_events': events, 'market_timestamp_limit': 'Fresh receive timestamps do not guarantee fresh source timestamps. Latest received SWAP at02:27UTC carries older source14:18UTC Nov24; raw source timestamps retained. OKX public feed is sampled and can publish unordered source times. Bybit linear/inverse and OKX FUTURES/MARGIN samples have current-night source times.'},
    'stored_archive_progress': {'observation1': bind(size1_path), 'observation2': bind(size2_path), 'read_started_epoch': [size1['read_started_epoch'], size2['read_started_epoch']], 'elapsed_seconds': seconds, 'size_matched_files': [size1['present_size_matched_files'], size2['present_size_matched_files']], 'size_matched_bytes': [size1['present_size_matched_bytes'], size2['present_size_matched_bytes']], 'added_size_matched_files': 53, 'added_size_matched_bytes': added_bytes, 'plan_files': size2['plan_files'], 'pending_bytes_by_size_at_second': size2['pending_bytes_by_size'], 'history_status_at_second': size2['history_status'], 'interpretation': 'Stored metadata-size progress observed under contemporaneous router load; not isolated network bandwidth, a complete-checksum proof, full-history acceptance or a native performance benchmark.'},
    'known_production_false_invalid_frame': {'deployed_source_sha256': expected['public_liquidation_recorder.py'], 'observed': bind(AREA / 'okx-margin-observed.json'), 'triage': bind(AREA / 'okx-margin-contract-triage.json'), 'fixture_custody': bind(AREA / 'okx-margin-fixture-proof.json'), 'behavior': 'One actual MARGIN frame with empty String ccy was falsely rejected; its raw text and source timestamp were retained as invalid_frame. Successful other liquidation records do not repair this source contract defect.', 'correction': {'qualified_cut': 'fcac7539efa78daa45496acdb9ef33e2c3c95783', 'review': bind(fixreview), 'source_review_status': 'CLOSED0_SOURCE_REVIEW_ONLY', 'causal_old_red': bind(old_diag), 'source_identical_repaired_diagnostic': bind(fixed_diag), 'repaired_diagnostic_stdout': bind(fixed_stdout), 'repaired_scope': 'whole collector plus startup84PASS/19s; diagnostic, not qualification', 'final4': 'Separate QUAL-MARGIN-FCAC753-{X86,NATIVE}-{A,B} qualification in progress; PR218 old8928 evidence remains immutable.', 'production': 'NOT_MERGED_NOT_DEPLOYED_AS_OF_THIS_ROLLUP; current5be9 production hash remains old source.'}},
    'preserved_open_obligations': {'legacy_Binance_OI_and_taker': {'diagnosis': bind(AREA / 'oi-readonly-diagnosis.json'), 'state': 'Stale BTC/ETH Oct23 cursor repeatedly HTTP400; no repair or current-OI sampler credit.'}, 'full_history': 'OPEN; metadata-size progress does not prove complete coverage or checksum audit.', 'MONITOR_ALERT_EARLY': 'OPEN; no operational automatic alert completion claimed.', 'Deribit_recurrence': 'OPEN; retained recurrence/gap and full coverage obligations; all7 processes alive does not establish continuous Deribit coverage.', 'public_liquidation_coverage': 'Not total market coverage. Bybit subscribed public feed and OKX sampled public feed only; Binance throttling and Kraken reported-event limits remain.', 'phase5': 'OPEN; this public-data delivery is not whole-phase acceptance.'},
    'sync_result': {'scope': 'Trailing sync in deploy-attempt-5.log; Root final synchronization remains separate.', 'up': 167, 'down': 0, 'conflicts': 0, 'refused_local_deletions': 143190, 'router_drift_files': 5, 'disposition': 'Refusals/drift retained; no allow-deletions or lock bypass.'},
    'rollup_scope': 'Evidence and health rollup only. No product edits, gates/tests, restarts, deployment, provider requests, HANDOFF or memory edits by this helper. One bounded same-UID readonly SSH observation used.'
}
output = AREA / 'release-218-delivery.json'
output.write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(output), 'sha256': sha(output), 'bytes': output.stat().st_size, 'payloads': len(expected), 'pairs': len(pair_summary), 'elapsed_seconds': seconds, 'added_size_matched_bytes': added_bytes}))
