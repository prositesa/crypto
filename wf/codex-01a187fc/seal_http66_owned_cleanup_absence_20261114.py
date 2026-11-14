"""One post-terminal owned-label absence verification; no worktree or process mutation."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/normal66-final-doccarrier-v1/leg-a-v1/PRE-P6-PORTAL-HTTP66-A'
label = 'PRE-P6-PORTAL-HTTP66-A'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
assert sha(actualpath.read_bytes()) == 'f8c61256a8fe2e4430b5cb86ed970f24b54ec51957b2b2ce95183fe9b08692c4'
command = ['docker', 'ps', '-a', '--filter', 'label=trader.linux-gate.label=' + label, '--format', '{{.ID}} {{.Names}}']
with (N / 'OWNED_LABEL_ABSENCE.stdout.log').open('xb') as out, (N / 'OWNED_LABEL_ABSENCE.stderr.log').open('xb') as err:
    proc = subprocess.Popen(command, cwd=R, stdout=out, stderr=err)
    (N / 'OWNED_LABEL_ABSENCE.PROCESS.json').write_bytes((json.dumps({'command': command, 'pid': proc.pid, 'workflow_pid': os.getpid()}) + '\n').encode())
    code = proc.wait()
raw = (N / 'OWNED_LABEL_ABSENCE.stdout.log').read_bytes()
record = {'exit': code, 'label': label, 'actual_owned_label_absent': code == 0 and not raw.strip(),
          'stdout_sha256': sha(raw), 'stderr_sha256': sha((N / 'OWNED_LABEL_ABSENCE.stderr.log').read_bytes()),
          'source_ROOT_sha256': sha(actualpath.read_bytes()), 'operation': 'Exact owned-label Docker ps -a only; no exec/signal/stop/delete/source/Git/HF/test action.'}
target = N / 'OWNED_LABEL_ABSENCE.json'
assert not target.exists()
target.write_bytes((json.dumps(record, indent=2) + '\n').encode())
assert code == 0 and not raw.strip()
print(json.dumps({'label': label, 'absent': True, 'record_sha256': sha(target.read_bytes())}))
