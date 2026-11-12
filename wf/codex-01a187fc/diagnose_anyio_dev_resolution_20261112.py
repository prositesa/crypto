from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
P = R / '.cache/anyio416-x86-4e84-r2'
N = P / 'dev-diagnostic-v2'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
NAME = 'codex-anyio-dev-diagnostic-20261112'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def run(*args, timeout=30):
    return subprocess.run(args, cwd=R, env=env, check=True, capture_output=True, timeout=timeout)
def save(name, document):
    p = N / name
    assert not p.exists()
    p.write_text(json.dumps(document, indent=2) + '\n', encoding='utf-8')

prior = json.loads((P / 'RESULT.json').read_bytes())
assert prior['exit'] == 1 and prior['source_before_after_exact'] and not prior['resolution_present']
assert json.loads((P / 'RETIREMENT.json').read_bytes())['removed_after_verified_terminal']
net_raw = (R / '.cache/anyio416-x86-4e84/hostmap-diagnostic-v2/DIAGNOSIS.json').read_bytes()
assert sha(net_raw) == 'd5816fdeb51c476b34966d47f8ee7c39c9cdf2a8b767e489fe27ddf54c792148'
net = json.loads(net_raw)
assert (datetime.fromisoformat(net['conservative_expiry_utc']) - datetime.now(timezone.utc)).total_seconds() > 250
inputs = json.loads((P / 'INPUTS.json').read_bytes())['assets']
assert len(inputs) == 10
assert all(sha((P / 'input' / name).read_bytes()) == item['sha256'] for name, item in inputs.items())
assert not N.exists()
N.mkdir()
out = N / 'output'
out.mkdir()
code = '''from pathlib import Path
import json,runpy,subprocess,sys
m=runpy.run_path('/input/scripts/lock.py',run_name='_readonly_original_lock_diagnostic')
held=m['_versions_of_lock'](Path('/input/requirements-dev.lock'))
held={n:v for n,v in held.items() if n not in m['WINDOWS_ONLY_NAMES']}
held['anyio']='4.16.0'
assert held['ruff']=='0.16.10'
base,extras=m['read_groups'](Path('/input/pyproject.toml'))
process_groups={g:rs for g,rs in extras.items() if g != m['DEV_GROUP']}
requirements=sorted(set([*base,*(r for rs in process_groups.values() for r in rs),*extras[m['DEV_GROUP']]]))
assert len(requirements)==19 and 'ruff==0.16.10' in requirements
req=Path('/output/requirements.in');req.write_text(''.join(r+'\\n' for r in requirements),encoding='utf-8')
cons=Path('/output/constraints.txt');cons.write_text(''.join(f'{n}=={v}\\n' for n,v in sorted(held.items())),encoding='utf-8')
cmd=m['resolve_command'](Path(sys.executable),req,Path('/output/pip-report.json'),constraints_file=cons,uploaded_prior_to='2026-11-09T00:00:00Z')
assert cmd.count('--quiet')==1
cmd.remove('--quiet')
Path('/output/ARGV.json').write_text(json.dumps(cmd,indent=2)+'\\n',encoding='utf-8')
with Path('/output/pip.stdout.log').open('wb') as stdout,Path('/output/pip.stderr.log').open('wb') as stderr:
 done=subprocess.run(cmd,stdout=stdout,stderr=stderr,check=False,timeout=180)
print(json.dumps({'scope':'ONE_FAILED_DEV_DIAGNOSTIC_ONLY_NOT_FULL_RESOLUTION','pip_exit':done.returncode,'original_command_except_quiet':True}),flush=True)
raise SystemExit(done.returncode)
'''
(N / 'diagnostic.py').write_text(code, encoding='utf-8')
compile(code, str(N / 'diagnostic.py'), 'exec')
save('RELEASE.json', {'scope': 'One failed DEV dry-run diagnosis, no install/full resolution/lock adoption', 'prior_failed_resolution': sha((P / 'RESULT.json').read_bytes()), 'image': IMAGE, 'original_inputs': inputs, 'network_proof': sha(net_raw), 'observation_change': 'Only the actual failed DEV union; successful isolated Ruff and earlier per-group work are not independently replayed. Original resolve_command with quiet removed to retain actual pip explanation. All other version constraints and cutoff remain.', 'bound_seconds': 200})
created = run('docker', 'create', '--pull=never', '--name', NAME, '--label', 'crypto.owner=codex-01a187fc-dev-diagnostic', *net['measured_options'], '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=1g', '--cpus=1', '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m,mode=1777', '--mount', f'type=bind,source={P / "input"},target=/input,readonly', '--mount', f'type=bind,source={out},target=/output', '--entrypoint', '/opt/venv/bin/python', IMAGE, '-I', '-B', '-c', code)
cid = created.stdout.strip().decode('ascii')
assert re.fullmatch('[0-9a-f]{64}', cid)
save('CREATED.json', {'id': cid, 'name': NAME})
def inspect():
    data = json.loads(run('docker', 'inspect', cid).stdout)[0]
    assert data['Id'] == cid and data['Name'] == '/' + NAME and data['Image'] == IMAGE
    assert data['Config']['Labels']['crypto.owner'] == 'codex-01a187fc-dev-diagnostic'
    return data['State']
timed_out = False
with (N / 'stdout.log').open('xb') as stdout, (N / 'stderr.log').open('xb') as stderr:
    child = subprocess.Popen(['docker', 'start', '-a', cid], cwd=R, env=env, stdout=stdout, stderr=stderr)
    save('PROCESS.json', {'workflow_pid': os.getpid(), 'client_pid': child.pid, 'id': cid})
    try:
        client = child.wait(timeout=200)
    except subprocess.TimeoutExpired:
        timed_out = True
        run('docker', 'stop', '-t', '10', cid)
        client = child.wait(timeout=15)
state = inspect()
assert not state['Running']
held = all(sha((P / 'input' / name).read_bytes()) == item['sha256'] for name, item in inputs.items())
save('RESULT.json', {'id': cid, 'state': state, 'client_exit': client, 'timed_out': timed_out, 'original_inputs_exact': held, 'scope': 'ONE_FAILED_DEV_DIAGNOSTIC_ONLY_NOT_FULL_RESOLUTION'})
run('docker', 'rm', cid)
save('RETIREMENT.json', {'id': cid, 'terminal_before_remove': True})
for name in ('pip.stdout.log', 'pip.stderr.log'):
    p = out / name
    if p.exists():
        raw = p.read_bytes()
        print(name, len(raw), sha(raw))
        print(raw[-14000:].decode('utf-8', errors='replace'))
assert held
print('DIAGNOSIS_TERMINAL', state['ExitCode'], 'retired', cid)
