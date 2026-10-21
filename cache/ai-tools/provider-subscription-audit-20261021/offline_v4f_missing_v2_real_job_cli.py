"""Real exact-source default-home CLI lifecycle, with optional missing-wheel refusal."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

root = Path('/work')
missing = sys.argv[1:] == ['missing']
assert sys.argv[1:] in ([], ['missing'])
pins = json.loads((root / 'frozen-v4f-pins.json').read_text())
source = root / 'candidates-v4f/install_verified_dsh.py'
assert hashlib.sha256(source.read_bytes()).hexdigest() == pins[source.name]
home = Path.home()
assert home == Path('/home/tester')
original_home = os.environ.get('HOME')
assert not (home / '.dsh').exists()
setup = home / 'ai-setup'
setup.mkdir()
deployed = setup / 'install_verified_dsh_v4.py'
shutil.copyfile(source, deployed)
if not missing:
    wheel = next(Path('/wheel').glob('*.whl'))
    assert wheel.stat().st_size == 96833408
    shutil.copyfile(wheel, setup / wheel.name)
else:
    assert not list(setup.glob('*.whl'))

def call(mode, expected_exit=0):
    result = subprocess.run([sys.executable, '-I', '-S', '-B', str(deployed), mode],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == expected_exit, (mode, result.returncode, result.stdout, result.stderr)
    assert not result.stderr, (mode, result.stderr)
    return json.loads(result.stdout)

def emit(value):
    print(json.dumps(value, sort_keys=True), flush=True)

started = time.monotonic()
launch = call('--start-staged-install')
emit({'event': 'launch', 'result': launch})
assert launch['status'] == 'JOB_STARTED' and launch['installed'] is False
observations = []
while time.monotonic() - started < (50 if missing else 200):
    result = call('--staged-install-status')
    observations.append({'status': result['status'], 'seconds': round(time.monotonic()-started, 3)})
    emit({'event': 'status', **observations[-1], 'result': result})
    if result['status'] in ('JOB_SUCCEEDED', 'JOB_FAILED', 'JOB_START_FAILED'):
        break
    assert result['status'] in ('JOB_RUNNING', 'JOB_UNKNOWN')
    time.sleep(2)
else:
    job = setup / 'dsh-install-job-v1'
    emit({'event': 'no-terminal', 'fixed_files': {
        name: json.loads((job / name).read_text()) for name in ('job.json', 'worker.json', 'result.json')
        if (job / name).is_file() and not (job / name).is_symlink() and (job / name).stat().st_size < 32768}})
    raise AssertionError('No terminal receipt in bounded sterile fixture')
assert result['source_sha256'] == pins[source.name]
assert result['job_id'] == launch['job_id']
assert result['wheel_sha256'] == '71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78'
if missing:
    assert result['status'] == 'JOB_FAILED', result
    assert result['operation'] == 'install' and result['phase'] == 'wheel-acquire'
    assert result['error'] == 'FileNotFoundError'
    assert result['install'] is None and result['verification'] is None
    worker = setup / 'dsh-install-job-v1/worker.json'
    worker_before = worker.read_bytes()
    assert call('--start-staged-install', 1) == result
    assert worker.read_bytes() == worker_before
    assert not (home / '.local/opt/dsh-0.2.1-rc.2').exists()
    assert not (home / '.local/bin/dsh').exists()
else:
    assert result['status'] == 'JOB_SUCCEEDED', result
    assert result['install']['status'] == 'installed'
    assert result['verification']['status'] == 'verified'
assert os.environ.get('HOME') == original_home
assert not (home / '.dsh').exists()
assert hashlib.sha256(deployed.read_bytes()).hexdigest() == pins[source.name]
emit({'status': 'passed', 'kind': 'real-missing-wheel-refusal' if missing else 'real-official-wheel-install',
      'real_CLI': True, 'no_source_or_downloader_or_identity_injection': True,
      'HOME_unchanged': True, 'network': 'none', 'account_mounts': False,
      'model_calls': 0, 'observations': observations, 'terminal': result})
