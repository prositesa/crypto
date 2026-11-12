"""One actual x86 Linux dry-run resolution; no dependency install or adoption."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, re, subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/anyio416-x86-4e84'
H = Path('\\\\?\\' + str(R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/snapshot-integration-v1'))
HEAD = '4e84e1947d9e6424f7ff23cc60557fcaa73c85c5'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
NAME = 'codex-anyio416-x86-4e84-20261112'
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
save('RELEASE.json', {'time': datetime.now(timezone.utc).isoformat(), 'operation': 'First actual original lock.py native-x86 dry-run resolution, measured qualification only', 'argv': argv, 'test_receipt': digest(actual_raw), 'scope': 'No install, no target adoption, no router/ARM, all other versions and wheel hashes held by original resolver', 'bound_seconds': 600, 'cleanup': 'Only created exact Docker ID after terminal state; all local inputs/evidence retained'})
p = R / 'docs/HANDOFF.md'
assert not git('status', '--porcelain', '--', 'docs/HANDOFF.md').strip()
old = p.read_text(encoding='utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = f'\nANSWER {stamp} TO CLAUDE/ROOT: AnyIO4e firstnew48local diagnostic terminal48PASS/0other/CLEAN/sourceheld/bce39ad7, no old64 replay or whole208 promotion. Root now performs FIRST actual original scripts/lock.py resolve on native Linux x86 Docker image b04f0459 (measuredlinux/amd64), ten public4e Gitblob inputs only, readonly input + owned output, no install/adoption/ARM. Exact approved singlepin4.16/c66 and Nov9cutoff; every otherpin/hash held by originaltool. Finite600s bound, exactcreatedCID retirement only, evidence .cache/anyio416-x86-4e84. Native counterpart stillHOLD behindRouteB/helperrepair; no locks edited. Claude11:24 ACK read fully; protection author owns actual newhelpers risk/paper_protection.py and store/repos/paper_protection.py plus prior3files/venue, exact sharedhooks only as patches forClaude. Current normal sync unconfirmed/LOCK_HELD; nooverride.\n\n'
i = old.index('\n', old.index('## Now')) + 1
assert p.read_text(encoding='utf-8') == old
p.write_text(old[:i] + note + old[i:], encoding='utf-8')
git('add', 'docs/HANDOFF.md'); git('commit', '-m', 'docs: record 48 maintenance controls and first actual x86 resolution'); git('push', 'origin', 'main')
create = ['docker', 'create', '--pull=never', '--name', NAME, '--label', 'crypto.owner=codex-01a187fc-anyio416', '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=1g', '--cpus=1', '--tmpfs', '/tmp:rw,nosuid,nodev,size=512m,mode=1777', '--mount', f'type=bind,source={inputs},target=/input,readonly', '--mount', f'type=bind,source={output},target=/output', '--entrypoint', argv[0], IMAGE, *argv[1:]]
created = run(*create)
cid = created.stdout.strip().decode('ascii')
assert re.fullmatch('[0-9a-f]{64}', cid)
save('CREATED.json', {'id': cid, 'name': NAME, 'image': IMAGE})
def inspect():
    data = json.loads(run('docker', 'inspect', cid).stdout)[0]
    assert data['Id'] == cid and data['Image'] == IMAGE and data['Name'] == '/' + NAME
    assert data['Config']['Labels']['crypto.owner'] == 'codex-01a187fc-anyio416'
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
