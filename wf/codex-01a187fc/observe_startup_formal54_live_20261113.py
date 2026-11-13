"""Read-only exact-label live observation; never exec/signal/stop a container."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-startup-formal54-v1'
LABEL = 'PRE-P6-STARTUP-CURRENT54-A'
assert len(sys.argv) == 2 and re.fullmatch(r'live-[0-9]{3}', sys.argv[1])
N = E / sys.argv[1]
assert not N.exists()
N.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def run(name, args):
    result = subprocess.run(args, cwd=R, capture_output=True)
    (N / (name + '.stdout.log')).write_bytes(result.stdout)
    (N / (name + '.stderr.log')).write_bytes(result.stderr)
    return result
ps = run('container', ['docker', 'ps', '--filter', 'label=trader.linux-gate.label=' + LABEL, '--format', '{{.ID}} {{.Names}}'])
assert ps.returncode == 0
rows = ps.stdout.decode('utf-8').splitlines()
result = {'utc': datetime.now(timezone.utc).isoformat(), 'source_head': '8fb909673c07d0307fdc737ac0e1b7f829c3f4c5',
          'label': LABEL, 'status': 'LIVE_READ_ONLY_NOT_TERMINAL_NO_CAUSE_OR_PASS_INFERENCE',
          'effect': 'Only docker ps/metadata-format inspect/logs; no exec/test/replay/source/Git/HF/signal/stop/deletion/timeout effect'}
if rows:
    assert len(rows) == 1
    short, name = rows[0].split()
    assert re.fullmatch(r'[0-9a-f]{12}', short) and re.fullmatch(r'trader-linux-slot-[0-9]+', name)
    inspect = run('identity', ['docker', 'inspect', '--format', '{{.Id}} {{index .Config.Labels "trader.linux-gate.label"}} {{.State.Status}}', short])
    result['identity_exit'] = inspect.returncode
    if inspect.returncode == 0:
        full, observed_label, state = inspect.stdout.decode('utf-8').strip().split()
        assert len(full) == 64 and full.startswith(short) and observed_label == LABEL
        result.update({'container': full, 'container_name': name, 'state': state})
        logs = run('docker-log-tail', ['docker', 'logs', '--tail', '60', full])
        result['log_exit'] = logs.returncode
        result['stdout_sha256'] = sha(logs.stdout)
        result['stderr_sha256'] = sha(logs.stderr)
        combined = (logs.stdout + logs.stderr).decode('utf-8', errors='replace')
        progress = [line for line in combined.splitlines() if re.fullmatch(r'[.FEsxX]+\s+\[\s*[0-9]+%\]', line)]
        result['observed_progress_lines'] = progress
        print(combined[-2300:])
else:
    result['container_observation'] = 'No running exact-label container; consult original host process, no terminal result inferred.'
(N / 'OBSERVATION.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'observation_sha256': sha((N / 'OBSERVATION.json').read_bytes()), 'container': result.get('container'), 'state': result.get('state'), 'log_exit': result.get('log_exit'), 'progress': result.get('observed_progress_lines')}))
