"""Original raw scanner in the already-qualified cached native x86 image only."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-http-runtime-next-v1/disable-original-scope-scan-v1/actual-v1'
T = R / '_wf/codex-01a187fc/scan_http_scope_original_linux_20261114.py'
IMAGE = 'sha256:d91606a560efe3c4bcbb520caf2a32bfbf815255ec4d563f9faab4e96cec201d'
NAME = 'p6-disable-scope-static-20261114-c906'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
cp_path = B / 'portal-http-runtime-next-v1/disable-author-v1/checkpoint-001-source3/CHECKPOINT.json'
assert sha(cp_path.read_bytes()) == 'fd28269682bcc38a61d9d4990db043ebb89ec1610ea19ab46f887072a36d6837'
cp = json.loads(cp_path.read_bytes())
targets = cp['sources']
assert set(targets) == {'src/trader_dash/app.py', 'src/trader_dash/core.py', 'src/trader_dash/security.py'}
prior_inputs = json.loads((B / 'portal-http-runtime-next-v1/original-http-scope-scan-v1/actual-v1/INPUTS.json').read_bytes())
assert sha(T.read_bytes()) == prior_inputs['inner_script_sha256']
names = {'tests/__init__.py', 'tests/conftest.py', 'tests/architecture/__init__.py', *targets}
names.update(p.relative_to(W).as_posix() for p in (W / 'tests/architecture/rules').glob('*.py'))
assert 'deploy/router/bootstrap.toml' not in names
pins = {n: sha((W / n).read_bytes()) for n in sorted(names)}
assert all(pins[n] == pin for n, pin in targets.items())
assert pins['tests/architecture/rules/scope.py'] == '23119c6a25726528ecd37e6d07f1d96af8ad9008930910e5fbb1acd8392b8527'
assert not E.exists()
E.mkdir(parents=True)
inputs = {'source_pins': pins, 'target_sha256': targets, 'checkpoint_sha256': sha(cp_path.read_bytes()), 'inner_script_sha256': sha(T.read_bytes())}
(E / 'INPUTS.json').write_text(json.dumps(inputs, indent=2) + '\n', encoding='utf-8', newline='\n')

def call(label, command):
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        child = subprocess.Popen(command, cwd=R, stdout=out, stderr=err)
        (E / (label + '.PROCESS.json')).write_text(json.dumps({'pid': child.pid, 'workflow_pid': os.getpid(), 'command': command}, indent=2) + '\n', encoding='utf-8', newline='\n')
        code = child.wait(timeout=120)
    return subprocess.CompletedProcess(command, code, (E / (label + '.stdout.log')).read_bytes(), (E / (label + '.stderr.log')).read_bytes())

image = call('image-identity', ['docker', 'image', 'inspect', '--format', '{{.Id}} {{.Architecture}} {{.Os}}', IMAGE])
assert image.returncode == 0 and image.stdout.decode('utf-8').strip() == IMAGE + ' amd64 linux'
command = ['docker', 'run', '--name', NAME, '--rm', '--init', '--pull=never', '--platform', 'linux/amd64',
           '--network', 'none', '--user', '1000:1000', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
           '--memory', '512m', '--cpus', '1', '--workdir', '/tmp', '--tmpfs', '/tmp:rw,nosuid,nodev,size=64m',
           '--mount', 'type=bind,source=' + str(W) + ',target=/src,readonly',
           '--mount', 'type=bind,source=' + str(E) + ',target=/input,readonly',
           '--mount', 'type=bind,source=' + str(T) + ',target=/task.py,readonly',
           IMAGE, '/opt/venv/bin/python', '-I', '-B', '-X', 'utf8', '-X', 'pycache_prefix=/tmp/scan-pycache', '/task.py']
run = call('actual-original-scope-scan', command)
after = {n: sha((W / n).read_bytes()) for n in pins}
result = {'utc': datetime.now(UTC).isoformat(), 'exit': run.returncode, 'source_inputs_before': pins,
          'source_inputs_after': after, 'source_before_after_exact': pins == after,
          'inner_script_before_after_exact': sha(T.read_bytes()) == inputs['inner_script_sha256'],
          'image': IMAGE, 'stdout_sha256': sha(run.stdout), 'stderr_sha256': sha(run.stderr),
          'scope': 'ACTUAL_ORIGINAL_RAW_SCANNER_ONLY_NO_TEST_OR_GRANT_OR_PRODUCT_IMPORT'}
if run.returncode == 0:
    actual = json.loads(run.stdout)
    assert actual['source_pins_before'] == actual['source_pins_after'] == pins
    assert actual['targets'] == targets and actual['uid'] == 1000
    assert actual['python'] == '3.14.8' and actual['machine'] == 'x86_64'
    result['actual_findings'] = actual['findings']
    result['actual_finding_count'] = actual['finding_count']
    (E / 'FINDINGS.json').write_bytes(run.stdout)
else:
    result['failure'] = 'Original import/scan failed; no findings inferred; stderr preserved'
(E / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({k: result.get(k) for k in ('exit', 'actual_finding_count', 'actual_findings', 'source_before_after_exact')}))
print('RESULT_SHA256', sha((E / 'RESULT.json').read_bytes()))
assert pins == after and result['inner_script_before_after_exact']
raise SystemExit(run.returncode)
