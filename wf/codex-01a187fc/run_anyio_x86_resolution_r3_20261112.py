"""One actual x86 Linux dry-run resolution; no dependency install or adoption."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, re, subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/anyio416-x86-4e84-r3'
H = Path('\\\\?\\' + str(R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/snapshot-integration-v1'))
HEAD = '4e84e1947d9e6424f7ff23cc60557fcaa73c85c5'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
NAME = 'codex-anyio416-x86-4e84-r3-20261112'
PIN = 'c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def run(*args, timeout=30):
    return subprocess.run(list(args), cwd=R, env=env, check=True, capture_output=True, timeout=timeout)
def git(*args):
    return run('git', '-c', 'core.fsmonitor=false', *args).stdout
def digest(data): return hashlib.sha256(data).hexdigest()
def save(name, data):
    target = N / name
    assert not target.exists()
    target.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
actual_raw = (H / 'DIAG-ANYIO-NEW48-4E-X86-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert digest(actual_raw) == 'bce39ad7a498627047afe686d08e0e6e6d7f8ed5948661f045bc21f3b517540a'
actual = json.loads(actual_raw)
assert actual['exit'] == 0 and actual['outcomes'] == {'passed': 48} and actual['included_RAW_and_all_metadata_before_after_exact']
assert git('rev-parse', HEAD + '^{tree}').strip().decode() == '15aa43d8f78a4cc90d5fbf61d944ce93dea42a7e'
prior = R / '.cache/anyio416-x86-4e84'
network_raw = (prior / 'hostmap-diagnostic-v2/DIAGNOSIS.json').read_bytes()
assert digest(network_raw) == 'd5816fdeb51c476b34966d47f8ee7c39c9cdf2a8b767e489fe27ddf54c792148'
network = json.loads(network_raw)
assert network['result']['client_exit'] == 0 and network['result']['container_exit'] == 0
assert network['result']['timed_out'] is False and network['containers_retired_after_terminal'] == 1
assert network['measured_options'] == ['--dns=8.8.8.8', '--add-host', 'pypi.org:151.101.0.223']
expiry = datetime.fromisoformat(network['conservative_expiry_utc'])
def network_still_qualified():
    assert (expiry - datetime.now(timezone.utc)).total_seconds() > 650
network_still_qualified()
prior_result = json.loads((prior / 'RESULT.json').read_bytes())
assert prior_result['exit'] != 0 and prior_result['resolution_present'] is False and prior_result['source_before_after_exact']
assert json.loads((prior / 'RETIREMENT.json').read_bytes())['removed_after_verified_terminal'] is True
failed_r2=R/'.cache/anyio416-x86-4e84-r2'
r2_result=json.loads((failed_r2/'RESULT.json').read_bytes());assert r2_result['exit']==1 and not r2_result['resolution_present'] and r2_result['source_before_after_exact']
assert json.loads((failed_r2/'RETIREMENT.json').read_bytes())['removed_after_verified_terminal']
dev_raw=(failed_r2/'dev-diagnostic-v2/ROOT_DEV_DIAGNOSTIC_JOIN.json').read_bytes();assert digest(dev_raw)=='974dcba9419c903efe3a54940f39be3f5fdcad1491033359f016f026bf03acb6'
dev=json.loads(dev_raw);assert dev['package_count']==57 and dev['approved_anyio_only'] and dev['all_56_unchanged_versions_wheel_names_hashes_exact']
assert not N.exists()
N.mkdir()
inputs, output = N / 'input', N / 'output'
inputs.mkdir(); output.mkdir()
names = ['scripts/lock.py', 'pyproject.toml', 'requirements.lock', 'requirements-dev.lock'] + [f'deps/locks/{name}.lock' for name in ('core', 'dash', 'shim', 'harness', 'ctl', 'lab')]
hashes = {}
for name in names:
    raw = git('show', HEAD + ':' + name)
    path = inputs / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    hashes[name] = {'bytes': len(raw), 'sha256': digest(raw), 'git_blob': git('rev-parse', HEAD + ':' + name).strip().decode()}
image = json.loads(run('docker', 'image', 'inspect', IMAGE).stdout)[0]
assert image['Id'] == IMAGE and image['Os'] == 'linux' and image['Architecture'] == 'amd64'
save('INPUTS.json', {'head': HEAD, 'image': IMAGE, 'image_os': 'linux', 'image_arch': 'amd64', 'assets': hashes, 'protected': 'Not copied or read; ten literal public inputs only'})
argv = ['/opt/venv/bin/python', '-I', '-B', '/input/scripts/lock.py', '--root', '/input', 'resolve', '--arch', 'x86_64', '--python', '/opt/venv/bin/python', '--hold-from', '/input/requirements-dev.lock', '--change-pin', 'anyio==4.16.0', '--change-pin-sha256', PIN, '--uploaded-prior-to', '2026-11-09T00:00:00Z', '--image', IMAGE, '--out', '/output/resolution.json']
save('RELEASE.json', {'time': datetime.now(timezone.utc).isoformat(), 'operation': 'R3 original complete lock.py resolution after actual failed DEV scope now resolves all57 held pins; R1/R2 and unknown original refusal cause preserved', 'argv': argv, 'test_receipt': digest(actual_raw), 'scope': 'No install, no target adoption, no router/ARM, all other versions and wheel hashes held by original resolver', 'bound_seconds': 600, 'previous_failed_resolution': digest((failed_r2/'RESULT.json').read_bytes()), 'failed_dev_diagnostic_join': digest(dev_raw), 'network_proof_sha256': digest(network_raw), 'network_options': network['measured_options'], 'network_expiry': expiry.isoformat(), 'cleanup': 'Only created exact Docker ID after terminal state; all local inputs/evidence retained'})
network_still_qualified()
create = ['docker', 'create', '--pull=never', *network['measured_options'], '--name', NAME, '--label', 'crypto.owner=codex-01a187fc-anyio416', '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=1g', '--cpus=1', '--tmpfs', '/tmp:rw,nosuid,nodev,size=512m,mode=1777', '--mount', f'type=bind,source={inputs},target=/input,readonly', '--mount', f'type=bind,source={output},target=/output', '--entrypoint', argv[0], IMAGE, *argv[1:]]
created = run(*create)
cid = created.stdout.strip().decode('ascii')
assert re.fullmatch('[0-9a-f]{64}', cid)
save('CREATED.json', {'id': cid, 'name': NAME, 'image': IMAGE})
def inspect():
    data = json.loads(run('docker', 'inspect', cid).stdout)[0]
    assert data['Id'] == cid and data['Image'] == IMAGE and data['Name'] == '/' + NAME
    assert data['Config']['Labels']['crypto.owner'] == 'codex-01a187fc-anyio416'
    assert data['HostConfig']['Dns'] == ['8.8.8.8'] and data['HostConfig']['ExtraHosts'] == ['pypi.org:151.101.0.223']
    return {'id': cid, 'name': data['Name'], 'image': data['Image'], 'state': data['State'], 'mounts': data['Mounts']}
save('CONTAINER_BEFORE.json', inspect())
timed_out = False
with (N / 'stdout.log').open('xb') as stdout, (N / 'stderr.log').open('xb') as stderr:
    child = subprocess.Popen(['docker', 'start', '-a', cid], cwd=R, env=env, stdout=stdout, stderr=stderr)
    save('PROCESS.json', {'workflow_pid': os.getpid(), 'docker_client_pid': child.pid, 'container_id': cid})
    print('ACTUAL_X86_RESOLUTION_RUNNING', cid, flush=True)
    try:
        client_code = child.wait(timeout=600)
    except subprocess.TimeoutExpired:
        timed_out = True
        run('docker', 'stop', '-t', '10', cid, timeout=30)
        client_code = child.wait(timeout=15)
after = inspect()
save('CONTAINER_AFTER.json', after)
assert after['state']['Running'] is False
source_held = all(digest((inputs / name).read_bytes()) == value['sha256'] for name, value in hashes.items())
assert source_held
resolution_path = output / 'resolution.json'
resolution = None
if resolution_path.exists():
    assert not resolution_path.is_symlink() and resolution_path.stat().st_size <= 1048576
    raw = resolution_path.read_bytes(); resolution = json.loads(raw)
    save('RESOLUTION_IDENTITY.json', {'bytes': len(raw), 'sha256': digest(raw)})
    assert resolution['arch'] == 'x86_64' and resolution['python'] == '3.14.8' and resolution['glibc'] == '2.41'
    assert resolution['image'] == IMAGE
    assert resolution['pin_change'] == {'name': 'anyio', 'from': '4.15.1', 'to': '4.16.0', 'sha256': PIN}
code = after['state']['ExitCode']
save('RESULT.json', {'head': HEAD, 'exit': code, 'docker_client_exit': client_code, 'timed_out': timed_out, 'source_before_after_exact': source_held, 'resolution_present': resolution is not None, 'scope': 'ACTUAL_X86_RESOLUTION_ONLY_NOT_ADOPTION', 'container_id': cid, 'container_terminal': True, 'remaining': 'Actual aarch64 resolution, merge/verify allheldpins, current gates and actual HTTP/PAPER qualification'})
run('docker', 'rm', cid)
save('RETIREMENT.json', {'id': cid, 'removed_after_verified_terminal': True, 'inputs_and_outputs_retained': True})
print('ACTUAL_X86_RESOLUTION_TERMINAL', json.dumps({'exit': code, 'source_held': source_held, 'resolution': resolution is not None, 'container_removed': True}), flush=True)
assert not timed_out and code == 0 and client_code == 0 and resolution is not None
