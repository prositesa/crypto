"""Read-only observation of this exact owned throwaway test label; no process actions."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/portal-normal64-v1/leg-b-v1'
LABEL = 'PRE-P6-PORTAL-CORE64-B'
H = '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120'
assert len(sys.argv) in {2, 3} and re.fullmatch(r'live-[0-9]{3}', sys.argv[1])
assert len(sys.argv) == 2 or sys.argv[2] == '--resource-sample'
assert json.loads((E / 'PREFLIGHT.json').read_bytes())['head'] == H
N = E / sys.argv[1]
assert not N.exists()
N.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def run(name, command):
    child = subprocess.Popen(command, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    (N / (name + '.PROCESS.json')).write_text(json.dumps({'command': command, 'pid': child.pid, 'workflow_pid': os.getpid()}) + '\n', encoding='utf-8')
    out, err = child.communicate()
    (N / (name + '.stdout.log')).write_bytes(out)
    (N / (name + '.stderr.log')).write_bytes(err)
    (N / (name + '.RESULT.json')).write_text(json.dumps({'exit': child.returncode, 'stdout_sha256': sha(out), 'stderr_sha256': sha(err)}) + '\n', encoding='utf-8')
    return child.returncode, out, err


code, out, err = run('container', ['docker', 'ps', '--filter', 'label=trader.linux-gate.label=' + LABEL, '--format', '{{.ID}} {{.Names}}'])
assert code == 0
rows = out.decode('utf-8').splitlines()
result = {'utc': datetime.now(timezone.utc).isoformat(), 'source_head': H, 'label': LABEL,
          'status': 'READ_ONLY_LIVE_NOT_TERMINAL_NO_OUTCOME_OR_CAUSE_INFERRED',
          'effect': 'docker ps/metadata-format inspect/logs only; no exec/signal/stop/deletion/test/timeout/source/Git/HF action'}
if rows:
    assert len(rows) == 1
    short, name = rows[0].split()
    assert re.fullmatch(r'[0-9a-f]{12}', short) and re.fullmatch(r'trader-linux-slot-[0-9]+', name)
    code, out, err = run('identity', ['docker', 'inspect', '--format', '{{.Id}} {{index .Config.Labels "trader.linux-gate.label"}} {{.State.Status}}', short])
    result['identity_exit'] = code
    if code == 0:
        full, observed_label, state = out.decode('utf-8').strip().split()
        assert re.fullmatch(r'[0-9a-f]{64}', full) and full.startswith(short) and observed_label == LABEL
        identity = {'head': H, 'label': LABEL, 'container': full, 'container_name': name}
        identitypath = E / 'OWNED_CONTAINER_IDENTITY.json'
        if identitypath.exists():
            assert json.loads(identitypath.read_bytes()) == identity
        else:
            identitypath.write_text(json.dumps(identity, indent=2) + '\n', encoding='utf-8')
        result.update(identity, state=state)
        if len(sys.argv) == 3:
            code, out, err = run('resource-sample', ['docker', 'stats', '--no-stream', '--format', '{{.CPUPerc}} {{.MemUsage}} {{.PIDs}}', full])
            result['resource_sample'] = {'exit': code, 'line': out.decode('utf-8').strip()}
        code, out, err = run('docker-log-tail', ['docker', 'logs', '--tail', '60', full])
        result.update(log_exit=code, stdout_sha256=sha(out), stderr_sha256=sha(err))
        combined = (out + err).decode('utf-8', errors='replace')
        progress = [line for line in combined.splitlines() if re.fullmatch(r'[.FEsxX]+\s+\[\s*[0-9]+%\]', line)]
        result['observed_progress_lines'] = progress
else:
    result['container_observation'] = 'No running exact-label container; consult original host, no terminal result inferred.'
(N / 'OBSERVATION.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
progress = result.get('observed_progress_lines', [])
print(json.dumps({'observation_sha256': sha((N / 'OBSERVATION.json').read_bytes()),
                  'container': result.get('container'), 'state': result.get('state'),
                  'last_progress': progress[-1] if progress else None, 'resource_sample': result.get('resource_sample'),
                  'F_or_E_marker_lines_in_tail_NONTERMINAL_ONLY': sum('F' in line or 'E' in line for line in progress)}))
