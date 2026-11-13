"""Reuse cached native x86 image without build/network/pytest; actual pure-AST controls."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/root-architecture-client-v1/review-repair-v1'
T = R / '_wf/codex-01a187fc/portal_core_architecture_repair_ast_controls_linux_20261113.py'
IMAGE = 'sha256:d91606a560efe3c4bcbb520caf2a32bfbf815255ec4d563f9faab4e96cec201d'
assert len(sys.argv) == 2 and sys.argv[1].startswith('ast-controls-') and '/' not in sys.argv[1]
N = E / sys.argv[1]
assert not N.exists()
N.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
static = json.loads((E / 'static-001/RESULT.json').read_bytes())
assert all(row['exit'] == 0 for row in static['checks'].values())
pins = static['dependency_pins'] | static['source_pins']
assert {name: sha((W / name).read_bytes()) for name in pins} == pins
inputs = {'source_pins': pins, 'inner_script_sha256': sha(T.read_bytes())}
(N / 'INPUTS.json').write_text(json.dumps(inputs, indent=2) + '\n', encoding='utf-8')

def call(label, command):
    with (N / (label + '.stdout.log')).open('xb') as out, (N / (label + '.stderr.log')).open('xb') as err:
        child = subprocess.Popen(command, cwd=R, stdout=out, stderr=err)
        (N / (label + '.PROCESS.json')).write_text(json.dumps({'command': command, 'pid': child.pid, 'workflow_pid': os.getpid()}) + '\n', encoding='utf-8')
        code = child.wait()
    stdout = (N / (label + '.stdout.log')).read_bytes()
    stderr = (N / (label + '.stderr.log')).read_bytes()
    return code, stdout, stderr

code, stdout, stderr = call('image-identity', ['docker', 'image', 'inspect', '--format', '{{.Id}} {{.Architecture}} {{.Os}}', IMAGE])
assert code == 0 and stdout.decode('utf-8').strip() == IMAGE + ' amd64 linux'
command = ['docker', 'run', '--name', 'p6-portal-core-review-' + sys.argv[1], '--rm', '--init', '--pull=never', '--platform', 'linux/amd64',
           '--network', 'none', '--user', '1000:1000', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
           '--memory', '512m', '--cpus', '1', '--workdir', '/tmp', '--tmpfs', '/tmp:rw,nosuid,nodev,size=64m',
           '--mount', 'type=bind,source=' + str(W) + ',target=/src,readonly',
           '--mount', 'type=bind,source=' + str(N) + ',target=/input,readonly',
           '--mount', 'type=bind,source=' + str(T) + ',target=/task.py,readonly',
           IMAGE, '/opt/venv/bin/python', '-I', '-B', '-X', 'utf8', '-X', 'pycache_prefix=/tmp/controls-pycache', '/task.py']
code, stdout, stderr = call('actual-pure-AST-controls', command)
after = {name: sha((W / name).read_bytes()) for name in pins}
result = {'exit': code, 'source_pins_before': pins, 'source_pins_after': after,
          'all_source_inputs_before_after_exact': after == pins, 'image': IMAGE,
          'inner_script_before_after_exact': sha(T.read_bytes()) == inputs['inner_script_sha256'],
          'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr),
          'scope': 'PURE_AST_STATIC_CONTROLS_ONLY_NO_PYTEST_GATE_PRODUCT_RUNTIME_OR_PHASE_ACCEPTANCE'}
if stdout.strip():
    actual = json.loads(stdout)
    assert actual['source_pins_before'] == actual['source_pins_after'] == pins
    (N / 'OBSERVATIONS.json').write_bytes(stdout)
    result['actual_observation_count'] = len(actual['observations'])
    result['failure'] = actual['failure']
    result['raw_finding_count'] = actual['finding_count']
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: result.get(key) for key in ['exit', 'actual_observation_count', 'failure', 'raw_finding_count', 'all_source_inputs_before_after_exact']}))
print('RESULT_SHA256', sha((N / 'RESULT.json').read_bytes()))
if code:
    print(stderr.decode('utf-8')[-3500:])
assert after == pins and result['inner_script_before_after_exact']
raise SystemExit(code)
