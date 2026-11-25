"""Bind readonly runtime facts only; deployment CLI terminal receipt is separate."""
import datetime as dt
import hashlib
import json
from pathlib import Path

REPO = Path('C:/Users/NSDAA/CRYPTO')
AREA = REPO / '.cache/integration/okx-margin-reload-20261125'

def load(name):
    return json.loads((AREA / name).read_bytes())

def bind(name):
    path = AREA / name
    return {'path': path.relative_to(REPO).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

live = load('production-postdeploy-live.json')
ssh = load('production-postdeploy-ssh-status.json')
release = load('qualified-release.json')
activation = load('metadata-activation.json')
prior = load('production-predeploy-runtime-r8.json')
assert ssh['ssh_exit_code'] == 0 and not live['read_errors']
expected = {}
for item in release['files']:
    name = Path(item['path']).name
    name = {'pinned-market-symbols.json': 'market-symbols.json', 'aggTrades-plan.json': 'aggTrades-seed-plan.json'}.get(name, name)
    expected[name] = item['sha256']
assert len(expected) == 9 and expected == live['payload_sha256']
assert activation['qualified_head'] == release['qualified_head'] and activation['merged_commit'] == release['merged_commit']
assert hashlib.sha256((AREA / 'qualified-release.json').read_bytes()).hexdigest() == activation['release_sha256']
assert hashlib.sha256((AREA / 'production-predeploy-runtime-r8.json').read_bytes()).hexdigest() == activation['runtime_sha256']
old = activation['liquidations_worker_pid']
assert old == 10755 and not live['old_collector10755_proc_exists']
before = {row['pid']: row for row in prior['workers']}
pairs = {}
for mode, entry in live['modes'].items():
    launcher = entry['launcher']
    assert launcher and len(entry['workers']) == 1
    worker = entry['workers'][0]
    assert worker['ppid'] == launcher['pid'] == worker['pgrp'] == worker['sid']
    assert launcher['pid'] == launcher['pgrp'] == launcher['sid']
    assert any(row['flock_write'] and row['path'].endswith('/' + mode + '.launcher.lock') for row in launcher['locks'])
    assert worker['locks'] and all(row['flock_write'] for row in worker['locks'])
    assert launcher['pid'] in before
    if mode == 'liquidations':
        assert launcher['pid'] == before[old]['ppid'] == 10697
        assert worker['pid'] != old
    else:
        assert worker['pid'] in before and worker['ppid'] == before[worker['pid']]['ppid']
        prior_lock_paths = {row['path'] for row in before[worker['pid']]['locks']}
        assert prior_lock_paths <= {row['path'] for row in worker['locks']}
    pairs[mode] = {'launcher_pid': launcher['pid'], 'worker_pid': worker['pid'], 'session': worker['sid'], 'launcher_flock': launcher['locks'], 'worker_flocks': worker['locks'], 'same_as_predeploy': mode != 'liquidations'}
assert len(pairs) == 7
okx = live['liquidation_areas']['okx/all']
assert set(okx['post_new_worker_ack_products']) == {'SWAP', 'FUTURES', 'MARGIN', 'OPTION'}
areas = {}
for area, facts in live['liquidation_areas'].items():
    areas[area] = {'post_new_worker_kinds_in_sample': facts['post_new_worker_kinds'], 'latest_durable_rows': facts['latest'], 'post_new_worker_ack_products': facts['post_new_worker_ack_products'], 'sample_chunks': facts['inspected_last_files'], 'blank_MARGIN_liquidations': facts['post_new_worker_empty_ccy_MARGIN_liquidations']}
margin = okx['post_new_worker_empty_ccy_MARGIN_liquidations']
result = {
    'format': 1,
    'recorded_utc': dt.datetime.now(dt.UTC).isoformat(),
    'status': 'CORRECTIVE9PAYLOADS_MATCH_7OWNED_PAIRS_OLD_COLLECTOR_ABSENT_NEW11505_UNDER_SAME10697',
    'runtime_observed_utc': live['observed_utc'],
    'qualified_head': release['qualified_head'], 'merged_commit': release['merged_commit'],
    'release': bind('qualified-release.json'), 'metadata_activation': bind('metadata-activation.json'),
    'predeploy_runtime': bind('production-predeploy-runtime-r8.json'), 'postdeploy_runtime': bind('production-postdeploy-live.json'),
    'ssh_terminal_observation': bind('production-postdeploy-ssh-status.json'),
    'ssh_exit_code': ssh['ssh_exit_code'], 'runtime_errors': live['read_errors'],
    'failed_readonly_attempts_preserved': [bind('production-postdeploy-ssh-attempt-1.json'), bind('production-postdeploy-ssh-attempt-1.stderr.txt'), bind('production-postdeploy-ssh-attempt-2.json'), bind('production-postdeploy-ssh-attempt-2.stderr.txt')],
    'nine_payload_sha256': expected, 'all9match': True, 'seven_actual_owned_pairs': pairs,
    'collector_transition': {'old_pid': old, 'old_proc_absent': True, 'new_pid': pairs['liquidations']['worker_pid'], 'same_original_supervisor': 10697, 'new_worker_derived_start_epoch_ms': live['new_collector_start_epoch_ms_from_proc']},
    'public_liquidations': areas, 'binance_kraken_tape': live['binance_kraken_tape'],
    'blank_ccy_MARGIN_actual_positive': {'status': 'OBSERVED' if margin else 'UNOBSERVED_IN_BOUNDED_SAMPLE', 'samples': margin, 'limitation': 'No production injection or replay; empty result does not prove no qualifying event across all stored chunks.'},
    'timestamp_limits': 'Receive times and source times are retained separately. Source times can be unordered or historical; no global market freshness inferred. Bybit inverse currently has durable ACK/heartbeat but no liquidation in the bounded post-reload sample. COIN-M has no newly received event in this sample; event silence alone is not a stall.',
    'deployment_CLI_terminal_status': 'NOT_ATTESTED_BY_THIS_RUNTIME_HELPER; Root binds original dispatcher terminal receipt separately.',
    'preserved_open': ['Legacy Binance OI/taker stale rejected cursor', 'MONITOR-ALERT-EARLY', 'Full archive coverage/checksum completion', 'Deribit recurrence/continuous coverage', 'Sampled public-feed coverage limits'],
    'helper_scope': 'Readonly verification only; no product source/test/restart/deploy/provider call or HANDOFF/memory edit.'
}
path = AREA / 'production-postdeploy-proof.json'
path.write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size, 'all9': True, 'pairs': len(pairs), 'collector': pairs['liquidations']['worker_pid'], 'blank_MARGIN_status': result['blank_ccy_MARGIN_actual_positive']['status']}))
