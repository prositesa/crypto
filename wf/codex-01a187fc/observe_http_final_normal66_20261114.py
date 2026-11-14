"""Read-only exact owned-label observation; never an inferred terminal verdict."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/normal66-final-doccarrier-v1'
assert len(sys.argv) in (3, 4) and sys.argv[1] in ('A', 'B') and re.fullmatch(r'live-[0-9]{3}', sys.argv[2])
assert len(sys.argv) == 3 or sys.argv[3] == '--resource-sample'
O = E / ('leg-' + sys.argv[1].lower() + '-v1')
pf = json.loads((O / 'PREFLIGHT.json').read_bytes())
label, head = pf['label'], pf['head']
N = O / sys.argv[2]
assert not N.exists()
N.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def call(name, args):
    proc = subprocess.Popen(args, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    (N / (name + '.PROCESS.json')).write_bytes((json.dumps({'command': args, 'pid': proc.pid, 'workflow_pid': __import__('os').getpid()}) + '\n').encode())
    out, err = proc.communicate()
    (N / (name + '.stdout.log')).write_bytes(out)
    (N / (name + '.stderr.log')).write_bytes(err)
    (N / (name + '.RESULT.json')).write_bytes((json.dumps({'exit': proc.returncode, 'stdout_sha256': sha(out), 'stderr_sha256': sha(err)}) + '\n').encode())
    return proc.returncode, out, err


code, out, err = call('owned-container', ['docker', 'ps', '--filter', 'label=trader.linux-gate.label=' + label, '--format', '{{.ID}} {{.Names}}'])
assert code == 0
rows = out.decode().splitlines()
result = {'utc': datetime.now(timezone.utc).isoformat(), 'head': head, 'label': label, 'status': 'READ_ONLY_NONTERMINAL_NO_COUNTS_OR_CAUSE_INFERRED',
          'operations': 'Exact-label ps, bounded metadata-only inspect, logs; optional resource sample. No exec/signal/stop/source/Git/HF/test/timeout action.'}
if rows:
    assert len(rows) == 1
    short, name = rows[0].split()
    assert re.fullmatch('[0-9a-f]{12}', short) and re.fullmatch(r'trader-linux-slot-[0-9]+', name)
    code, out, err = call('identity', ['docker', 'inspect', '--format', '{{.Id}} {{index .Config.Labels "trader.linux-gate.label"}} {{.State.Status}}', short])
    result['identity_exit'] = code
    if code == 0:
        full, actual_label, state = out.decode().strip().split()
        assert full.startswith(short) and re.fullmatch('[0-9a-f]{64}', full) and actual_label == label
        result.update(container=full, name=name, state=state)
        if len(sys.argv) == 4:
            code, out, err = call('resources', ['docker', 'stats', '--no-stream', '--format', '{{.CPUPerc}} {{.MemUsage}} {{.PIDs}}', full])
            result['resource_sample'] = {'exit': code, 'line': out.decode().strip()}
        code, out, err = call('logs', ['docker', 'logs', '--tail', '60', full])
        combined = (out + err).decode('utf-8', errors='replace')
        progress = [line for line in combined.splitlines() if re.fullmatch(r'[.FEsxX]+\s+\[\s*[0-9]+%\]', line)]
        result.update(log_exit=code, observed_progress_lines=progress, observed_F_or_E_lines=sum('F' in line or 'E' in line for line in progress))
else:
    result['container_observation'] = 'No running exact-label container; original host output determines terminal state.'
(N / 'OBSERVATION.json').write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'observation_sha256': sha((N / 'OBSERVATION.json').read_bytes()), 'container': result.get('container'), 'state': result.get('state'),
                  'last_progress': (result.get('observed_progress_lines') or [None])[-1], 'F_or_E_lines_NONTERMINAL': result.get('observed_F_or_E_lines'), 'resource_sample': result.get('resource_sample')}))
