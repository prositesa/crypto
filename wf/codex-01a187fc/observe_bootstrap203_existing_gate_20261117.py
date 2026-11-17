from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
G = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safe-public-bootstrap-template-v1/authoritative-fullgate-v1'
handoff = G / 'LIVE_MONITORING_HANDOFF_TO_ROOT.json'
raw = handoff.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '3941ee1a07e54092a0e917458a75b782dcc4f2f21d73df6ced1bf8192e873db3'
h = json.loads(raw)
assert h['head'] == '0a063a6629feb3bd5148e29b2c4b449602d4a766'
stamp = datetime.datetime.now(datetime.UTC)
key = stamp.strftime('%Y%m%dT%H%M%S%fZ')
E = G / 'root-live-observations' / key
E.mkdir(parents=True, exist_ok=False)
result = {'at': stamp.isoformat(), 'status': 'READONLY_EXISTING_JOB_OBSERVATION_NO_TEST_DISPATCH',
          'head': h['head'], 'label': h['label'], 'jobs': {},
          'terminal_present': (G / 'ROOT_ACTUAL_RESULT.json').exists(),
          'orchestration_failure_present': (G / 'ORCHESTRATION_FAILURE.json').exists(),
          'monitor_session_note': '98188 is workflow OS PID, not a Root write_stdin session; no process was interrupted.'}
for leg in ('A', 'B'):
    cid = h['containers_at_start']['pytest-' + leg]
    observed = subprocess.run(['docker', 'inspect', cid], capture_output=True)
    item = {'container': cid, 'inspect_exit': observed.returncode}
    if observed.returncode == 0:
        data = json.loads(observed.stdout)
        assert len(data) == 1
        labels = data[0]['Config']['Labels']
        assert labels['trader.linux-gate.label'] == h['label']
        assert labels['trader.linux-gate.step'] == 'pytest-' + leg
        state = data[0]['State']
        item['state'] = {k: state[k] for k in ('Status', 'Running', 'Paused', 'Restarting', 'OOMKilled', 'Dead', 'ExitCode', 'Error')}
        logs = subprocess.run(['docker', 'logs', cid], capture_output=True)
        (E / (leg + '.stdout.log')).write_bytes(logs.stdout)
        (E / (leg + '.stderr.log')).write_bytes(logs.stderr)
        item['logs_command_exit'] = logs.returncode
        text = logs.stdout.decode('utf-8', errors='replace') + logs.stderr.decode('utf-8', errors='replace')
        rows = re.findall(r'(?m)^([.FsExXrR]+)\s+\[\s*(\d+)%\]', text)
        item['last_progress_percent'] = int(rows[-1][1]) if rows else None
        item['failure_error_marks_in_progress_rows'] = sum(chars.count('F') + chars.count('E') for chars, _ in rows)
        item['stdout_sha256'] = hashlib.sha256(logs.stdout).hexdigest()
        item['stderr_sha256'] = hashlib.sha256(logs.stderr).hexdigest()
    else:
        (E / (leg + '.inspect-refusal.txt')).write_bytes(observed.stderr)
        item['state'] = 'UNAVAILABLE_RECHECK_ORIGINAL_TERMINAL_ARTIFACTS_NOT_A_TEST_FAILURE_INFERENCE'
    result['jobs'][leg] = item
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
with (G / 'ROOT_MONITOR.ndjson').open('a', encoding='utf-8') as file:
    file.write(json.dumps(result) + '\n')
print(json.dumps(result, indent=2))
print('OBSERVATION_SHA256', hashlib.sha256(raw).hexdigest())
