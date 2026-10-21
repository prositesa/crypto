"""Analyze exact completed metadata only; no router or vendor commands."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
read = lambda p: json.loads(p.read_bytes())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
status_path = here / 'router-v6-startup-status-poll3.json'
identity_path = here / 'router-v6-terminal-identity-final1.json'
status, identity = read(status_path), read(identity_path)
assert status['exit'] == identity['exit'] == 0
terminal = status['result']
native = identity['result']
assert native['status'] == 'TERMINAL_IDENTITY_OBSERVED'
assert all(native['lock_free'].values()) and native['prefix_absent'] and native['launcher_absent']
assert all(row['exact_pinned_source_and_records_unchanged'] for row in native['historical'].values())
assert terminal['status'] == 'JOB_FAILED' and terminal['error'] == 'TimeoutExpired'
assert terminal['phase'] == 'vendor-version' and terminal['diagnostic'] is terminal['verification'] is None
assert terminal['installed'] is False and terminal['install'] is None
assert terminal['source_sha256'] == native['sources']['v6']['sha256'] == '6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f'
canonical = (json.dumps(terminal, sort_keys=True, allow_nan=False) + '\n').encode()
assert len(canonical) == status['stdout_bytes_captured'] == native['records']['result.json']['size'] == 7635
assert hashlib.sha256(canonical).hexdigest() == status['stdout_sha256'] == native['records']['result.json']['sha256']
assert terminal['job_id'] == native['records']['job.json']['value']['job_id'] == native['records']['worker.json']['value']['job_id']
probe, = terminal['probe_diagnostics']
assert probe['check'] == 'version' and probe['cap_seconds'] == probe['effective_timeout_seconds'] == 15
child = probe['child']
assert child['stage'] == 'drain' and child['elapsed_seconds'] == 15.005
assert child['reaped'] and child['returncode'] == -9 and child['cleanup_error'] is None
assert child['stdout_bytes'] == child['stderr_bytes'] == 0
samples = probe['samples']
assert len(samples) == 5 and [row['slot'] for row in samples] == [0, 1, 3, 7, 12]
anchor = lambda row: (row['pid'], row['uid'], row['boot_id'], row['start_ticks'])
assert all(row['available'] and anchor(row) == anchor(samples[0]) for row in samples)
rows = []
for row in samples:
    assert row['counter_scope'] == 'observed-thread-only'
    assert len(row['threads']) <= 4 and row['directory_entries_examined'] <= 5
    leader, = [thread for thread in row['threads'] if thread['tid'] == row['pid']]
    rows.append({key: row[key] for key in ('slot', 'elapsed_seconds', 'reported_threads', 'directory_partial', 'threads_partial')}
               | {'observed_threads': len(row['threads']), 'leader': leader})
assert [row['leader']['state'] for row in rows] == ['R', 'D', 'D', 'D', 'D']
phases = {row['phase']: row['elapsed_seconds'] for row in terminal['phases']}
before, after = probe['resources_before']['counters']['children'], probe['resources_after']['counters']['children']
out = here / 'router-v6-completed-sample-analysis-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({
    'status': 'EXACT_TERMINAL_FAILURE_AND_BOUNDED_WAIT_OBSERVATIONS_CAUSE_NOT_ESTABLISHED',
    'input_pins': {status_path.name: sha(status_path), identity_path.name: sha(identity_path)},
    'job_id': terminal['job_id'], 'source_sha256': terminal['source_sha256'],
    'result_sha256': hashlib.sha256(canonical).hexdigest(), 'result_bytes': len(canonical),
    'wheel_acquisition_seconds': round(phases['wheel-extract'] - phases['wheel-acquire'], 3),
    'extraction_to_version_phase_seconds': round(phases['vendor-version'] - phases['wheel-extract'], 3),
    'version_elapsed_seconds': probe['elapsed_seconds'], 'child_cleanup': child,
    'children_rusage_delta_seconds': {'user': after['ru_utime'] - before['ru_utime'], 'system': after['ru_stime'] - before['ru_stime']},
    'samples': rows,
    'interpretation': 'The known owned leader was sampled R at slot0 and D at slots1/3/7/12 with low observed CPU ticks; other threads are a partial observed subset. Kernel proc documentation defines D as an uninterruptible wait. These snapshots establish that wait state, not which resource/device or a cause of SSH interruptions. WCHAN OTHER intentionally preserves no unknown text. Syscall numbers remain uninterpreted without an explicit target ABI source.',
    'primary_reference': 'https://www.kernel.org/doc/html/latest/filesystems/proc.html',
    'preservation': 'Source6c/job/worker/result identity, mode/uid, all3 free locks, oldv1/v5 exact and publication absence closed. No live old PID read, vendor relaunch, account/model call, limit change or root tuning.',
    'not_established': ['exact wait channel', 'storage or memory-throttle cause', 'causal relation to SSH timeouts', 'installation/readiness', 'remedy'],
    'next': 'Read bounded post-failure known cgroup/filesystem/kernel metadata if needed; label it post-failure and do not turn it into causal proof or relaunch/tuning authority.'
}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'extraction_seconds': round(phases['vendor-version'] - phases['wheel-extract'], 3), 'leader_states': [row['leader']['state'] for row in rows]}))
