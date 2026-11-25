"""Final corrective release evidence rollup; no source, test or production action."""
import datetime as dt
import hashlib
import json
from pathlib import Path

REPO = Path('C:/Users/NSDAA/CRYPTO')
AREA = REPO / '.cache/integration/okx-margin-reload-20261125'

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def bind(path):
    return {'path': path.relative_to(REPO).as_posix(), 'sha256': digest(path)}

release_path = AREA / 'qualified-release.json'
activation_path = AREA / 'metadata-activation.json'
machine_path = AREA / 'deployment-result.json'
source_review_path = AREA / 'review-fcac753.json'
workflow_review_path = AREA / 'metadata-activation-review.json'
postproof_path = AREA / 'production-postdeploy-proof.json'
release, activation, machine = map(read, (release_path, activation_path, machine_path))
source_review, workflow_review, proof = map(read, (source_review_path, workflow_review_path, postproof_path))
assert digest(postproof_path) == '2ce76edf98ff2aa47732c177249ecbe706adb4eb825fdc86237aa76504330301'
assert digest(source_review_path) == '7047209eef5550f23519badaaf2188cc5de6781e52f77c4145d928b4cc65f7ac'
assert workflow_review['status'] == 'CLOSED0_WORKFLOW_REVIEW_ONLY' and not workflow_review['findings']
assert source_review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY' and not source_review['findings']
assert source_review['head'] == release['qualified_head'] == activation['qualified_head'] == machine['qualified_head'] == proof['qualified_head']
assert release['merged_commit'] == activation['merged_commit'] == machine['merged_commit'] == proof['merged_commit']
assert machine['code'] == 0 and machine['official_call_returned'] is True
assert machine['liquidations_worker_pid'] == activation['liquidations_worker_pid'] == 10755
assert machine['selected_deploy_order'] == activation['selected_deploy_order'] == ['start_public_market', 'public_liquidation_recorder']
assert activation['release_sha256'] == digest(release_path)
assert activation['review_sha256'] == digest(source_review_path) == release['review']['sha256']
assert all(any(name + ': deployed to ' in line for line in machine['lines']) for name in machine['selected_deploy_order'])
assert any('state: up 8423, down 0, conflicts 0' in line for line in machine['lines'])
assert any('refused 151002 local deletions' in line for line in machine['lines'])
assert any('drift 5 files' in line for line in machine['lines'])

summary_path = AREA / 'qualifications-final.json'
summary = read(summary_path)
legs = []
for name in release['qualifications']:
    path = REPO / name
    result = read(path)
    row = summary['legs'][result['label']]
    receipt_path = Path(result['receipt'])
    receipt = read(receipt_path)
    assert result['head'] == release['qualified_head'] and result['status'] == 'GREEN'
    assert result['exit'] == result['pregate_exit'] == result['gate_exit'] == receipt['exit'] == 0
    assert result['identity'] == receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert receipt['state'] == 'TERMINAL' and result['worktree_removed'] is True
    assert result['before']['tracked_index_sha256'] == result['after']['tracked_index_sha256']
    assert result['before']['head'] == result['after']['head'] == release['qualified_head']
    assert not result['before']['status_porcelain'] and not result['after']['status_porcelain']
    assert result['archive_sha256'] == row['archive_sha256']
    assert result['target'] == ('test3' if 'NATIVE' in result['label'] else 'x86')
    legs.append({'label': result['label'], 'target': result['target'], 'result': bind(path), 'receipt': bind(receipt_path), 'GREEN_exit': 0, 'passed': row['outcomes']['passed'], 'seconds': row['seconds'], 'clean_unchanged': True, 'owned_frozen_removed': True, 'archive': {'path': Path(result['archive']).relative_to(REPO).as_posix(), 'sha256': result['archive_sha256'], 'SHA_CRC_terminal_summary_verification': 'Reused actual GREEN release guard execution, which checked archive SHA/testzip CRC and exact-head official terminal summary; no archive rerun/reread for this rollup.'}})
assert len(legs) == 4
guard_path = AREA / 'public_release_receipts.candidate.py'
assert digest(guard_path) == activation['guard_sha256']
log_path = AREA / 'activation-attempt-7.log'
assert 'GREEN: exact merged public release reuses all four clean shared qualifications and closed review' in log_path.read_text(encoding='utf-8')

initial_path = REPO / '.cache/integration/public-data-final-20261125/release-218-delivery.json'
assert digest(initial_path) == '147c9c550890b54af0ffe9a49b2d762cf5ffb566fec1db649b77522c9e126a33'
history_path = AREA / 'production-download-after-cutoff.json'
history = read(history_path)
assert history['present_size_matched_files'] == 1406
assert history['present_size_matched_bytes'] == 68307795113
assert history['pending_bytes_by_size'] == 237741182715

live_path = AREA / 'production-postdeploy-live.json'
live = read(live_path)
assert digest(live_path) == proof['postdeploy_runtime']['sha256']
assert proof['all9match'] and proof['ssh_exit_code'] == 0 and not proof['runtime_errors']
assert live['payload_sha256'] == proof['nine_payload_sha256']
assert proof['collector_transition']['old_proc_absent'] and proof['collector_transition']['new_pid'] == 11505
assert proof['collector_transition']['same_original_supervisor'] == 10697
assert len(proof['seven_actual_owned_pairs']) == 7
assert all(row['same_as_predeploy'] for mode, row in proof['seven_actual_owned_pairs'].items() if mode != 'liquidations')
pairs = {mode: {'launcher': row['launcher_pid'], 'worker': row['worker_pid'], 'real_FLOCK': True, 'preserved': row['same_as_predeploy']} for mode, row in proof['seven_actual_owned_pairs'].items()}
areas = live['liquidation_areas']
okx = areas['okx/all']
assert set(okx['post_new_worker_ack_products']) == {'SWAP', 'FUTURES', 'MARGIN', 'OPTION'}
bylinear = areas['bybit/linear']['latest']
byinverse = areas['bybit/inverse']['latest']

record = {
    'format': 1,
    'recorded_utc': dt.datetime.now(dt.UTC).isoformat(),
    'status': 'PR219_QUALIFIED_MERGED_OFFICIAL_DISPATCHER_RETURNED0_CORRECTED9PAYLOADS_AND7OWNED_PAIRS_VERIFIED',
    'pull_request': 'https://github.com/prositesa/crypto/pull/219',
    'qualified_head': release['qualified_head'], 'merged_commit': release['merged_commit'],
    'release_config_9payloads': bind(release_path),
    'source_review': bind(source_review_path), 'workflow_review': bind(workflow_review_path),
    'source_review_status': source_review['status'], 'workflow_review_status': workflow_review['status'],
    'qualifications_summary': bind(summary_path), 'four_required_qualifications': legs,
    'initial_PR218_delivery': bind(initial_path),
    'metadata_activation': bind(activation_path),
    'actual_activation_guard': {'artifact': bind(guard_path), 'execution_GREEN_log': bind(log_path), 'archive_SHA_CRC_reuse': True},
    'official_deployment': {'machine_result': bind(machine_path), 'activation_and_full_dispatcher_log': bind(log_path), 'official_call_returned': True, 'official_code': 0, 'selected_order': machine['selected_deploy_order'], 'both_deployed_lines_present': True, 'machine_receipt_custody': 'Published after original official dispatcher actually returned, inside original normal shared held_lock before release; not inferred from START or local activation.', 'Root_helper_terminal_observation': {'tool': 'tools.write_stdin', 'session_id': 24392, 'chunk_id': 'a96ed9', 'exit_code': 0, 'kind': 'Root supplied observed tool-terminal identifiers; machine deployment-result above is persisted independent binding. No precise terminal end clock inferred.'}},
    'runtime_verification': {'proof': bind(postproof_path), 'live': bind(live_path), 'ssh_terminal': bind(AREA / 'production-postdeploy-ssh-status.json'), 'observed_utc': live['observed_utc'], 'all9payload_SHA_match': True, 'nine_expected_SHA': proof['nine_payload_sha256'], 'collector': {'old10755_absent': True, 'new11505': True, 'same_original_supervisor10697': True, 'real_FLOCK': True}, 'all7_pairs': pairs, 'other6_pairs_and_actual_held_locks_preserved': True, 'read_errors': [], 'readonly_attempt_failures': 'First banner255 and then bounded remote124 preserved by postdeploy proof; final actual SSH0 parsed valid source/ownership runtime.'},
    'durable_public_observations_after_new_connection': {
        'bybit_linear': {'ACK_receive_ms': bylinear['subscribed']['receive_ms'], 'heartbeat_receive_ms': bylinear['heartbeat']['receive_ms'], 'liquidation': bylinear['liquidations']},
        'bybit_inverse': {'ACK_receive_ms': byinverse['subscribed']['receive_ms'], 'heartbeat_receive_ms': byinverse['heartbeat']['receive_ms'], 'liquidation_in_bounded_postread': 'UNOBSERVED; ACK/heartbeat only, not fabricated liquidation activity.'},
        'OKX_4_ACK': okx['post_new_worker_ack_products'], 'OKX_ACK_receive_ms': {kind: row['receive_ms'] for kind, row in okx['latest'].items() if kind.startswith('subscribed:')},
        'OKX_actual_SWAP': okx['latest']['liquidations:SWAP'],
        'Binance_Kraken': live['binance_kraken_tape'],
        'actual_blank_ccy_MARGIN': {'status': 'UNOBSERVED_IN_BOUNDED_POSTREAD', 'production_injection_or_replay': False, 'qualification_evidence': 'Actual earlier observed blank-String frame retained and replayed through Linux causal controls, then exact-source all4A50/B1492 GREEN; no invented naturally occurring provider event.'},
        'time_scope': 'Source timestamps and receive timestamps remain separate; provider source time may be unordered/historical. No global freshness or complete public-market coverage inferred. COIN-M event silence is not classified as a stall.'
    },
    'historical_fix_causality': {'old_observed_packet': bind(REPO / '.cache/integration/public-data-final-20261125/okx-margin-observed.json'), 'old_contract_triage': bind(REPO / '.cache/integration/public-data-final-20261125/okx-margin-contract-triage.json'), 'diagnostic_archive_index': bind(AREA / 'diagnostic-archive-index.json'), 'scope': 'Original RED preserved; source-identical repaired collector/startup84PASS diagnostic plus final4 qualifying legs above. Diagnostic alone is not qualification.'},
    'archive_after_old03UTC_cutoff': {'evidence': bind(history_path), 'observed_utc': history['observed_utc'], 'read_started_epoch': history['read_started_epoch'], 'plan_files': history['plan_files'], 'size_matched_files': 1406, 'size_matched_bytes': 68307795113, 'pending_bytes_by_size': 237741182715, 'archive_worker': 10789, 'at_read_stage': history['history_status'], 'interpretation': 'Snapshot taken03:24 after old03UTC cutoff, with durable DVOL status updated03:20 and archive worker preserved across corrective reload.1406 size-matched files is observed stored state, not an isolated count of ZIP transfers after03UTC. No complete history/checksum, isolated bandwidth or transfer-at-every-instant claim.'},
    'preserved_open_obligations': {'Binance_OI_taker': {'evidence': bind(REPO / '.cache/integration/public-data-final-20261125/oi-readonly-diagnosis.json'), 'status': 'OPEN stale rejected Oct23 cursor; no OI repair/current sampler credit.'}, 'MONITOR_ALERT_EARLY': 'OPEN', 'Deribit_recurrence_continuous_coverage': 'OPEN', 'full_history_complete_checksum_coverage': 'OPEN', 'public_feed_limits': 'Not total market coverage; Bybit subscribed contracts, OKX sampled feed and Binance/Kraken published-event limits remain.', 'phase5_whole_acceptance': 'OPEN'},
    'returned_dispatcher_sync': {'up': 8423, 'down': 0, 'conflicts': 0, 'refused_local_deletions': 151002, 'router_drift_files': 5, 'disposition': 'Refusals/drift preserved; no deletion propagation, lock bypass or drift clearance claimed. Root final sync is separate.'},
    'helper_scope': 'Evidence-only final binding of existing artifacts. No SSH/provider reads, tests, product checks, source changes, restarts, deployment, HANDOFF or memory edits in this rollup task.'
}
path = AREA / 'release-219-delivery.json'
path.write_text(json.dumps(record, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
assert read(path) == record
print(json.dumps({'path': str(path), 'sha256': digest(path), 'bytes': path.stat().st_size, 'official_call_returned': True, 'official_code': 0, 'four_GREEN': len(legs), 'runtime_9payload_7pairs': True, 'blank_MARGIN': 'UNOBSERVED'}))
