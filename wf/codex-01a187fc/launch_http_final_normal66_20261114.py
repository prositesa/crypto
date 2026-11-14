"""Launch only the bound original normal66 leg, preserving host process output and exit."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = Q / 'normal66-final-doccarrier-v1'
assert sys.argv[1:] in (['A'], ['B'])
leg = sys.argv[1]
O = E / ('leg-' + leg.lower() + '-v1')
pf = json.loads((O / 'PREFLIGHT.json').read_bytes())
sha = lambda raw: hashlib.sha256(raw).hexdigest()
tool = R / '_wf/codex-01a187fc/run_portal_http_full_actual66_20261114.py'
assert sha(tool.read_bytes()) == '2c570697c8d0811ce0988aff22ccc95b76acc062a5236522c6378e48e13aa6c9'
record_leaf = 'leg-a-dispatch-commit-v2' if leg == 'A' else 'leg-b-dispatch-commit-v1'
record = json.loads((E / record_leaf / 'RESULT.json').read_bytes())
assert record['remote_verified'] and record['source_pins_after_exact']
assert record['source_pins'] == pf['source50']
W = R / '.claude/worktrees/p6-portal-http-runtime'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
assert head == record['head']
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain=v1', '-z', '--', '.', ':(exclude)deploy/router/bootstrap.toml'], cwd=W, env=env)
assert not (O / pf['label']).exists()
command = ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(tool),
           (Q / 'final-doccarrier-pregate-v1').relative_to(R).as_posix(), pf['work_name'], pf['label'], 'pytest', leg,
           (O / 'SELECTORS.json').relative_to(R).as_posix()]
with (O / 'LAUNCH.stdout.log').open('xb') as out, (O / 'LAUNCH.stderr.log').open('xb') as err:
    proc = subprocess.Popen(command, cwd=R, env=env, stdout=out, stderr=err)
    path = O / 'LAUNCH.PROCESS.json'
    assert not path.exists()
    path.write_bytes((json.dumps({'command': command, 'pid': proc.pid, 'workflow_pid': os.getpid(), 'head': pf['head'], 'label': pf['label']}, indent=2) + '\n').encode())
    print('HTTP_ORIGINAL_NORMAL66_RUNNING', leg, pf['label'], proc.pid, flush=True)
    code = proc.wait()
result = {'exit': code, 'head': pf['head'], 'label': pf['label'], 'stdout_sha256': sha((O / 'LAUNCH.stdout.log').read_bytes()),
          'stderr_sha256': sha((O / 'LAUNCH.stderr.log').read_bytes()), 'next': 'Archive actual original receipt/summary strictly, preserve any refusal/failure, no automatic dependent launch.'}
(O / 'LAUNCH.RESULT.json').write_bytes((json.dumps(result, indent=2) + '\n').encode())
print('HTTP_ORIGINAL_NORMAL66_TERMINAL', json.dumps(result), flush=True)
raise SystemExit(code)
