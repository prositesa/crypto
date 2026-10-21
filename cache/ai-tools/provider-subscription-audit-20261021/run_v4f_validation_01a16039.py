"""Run one frozen isolated validation without overwriting any prior outcome."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

root = Path(__file__).resolve().parent
mode, = sys.argv[1:]
assert mode in ('tests', 'missing', 'full')
pins = json.loads((root / 'frozen-v4f-pins.json').read_text())
def validate():
    assert all(hashlib.sha256((root / 'candidates-v4f' / name).read_bytes()).hexdigest() == value
               for name, value in pins.items())
validate()
image = 'sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
name = 'dsh-v4f-' + mode + '-' + uuid.uuid4().hex[:12]
stem = 'installer-v4f-' + mode
stdout_path, stderr_path = root / (stem + '.stdout.txt'), root / (stem + '.stderr.txt')
receipt_path = root / (stem + '-receipt.json')
assert not any(p.exists() for p in (stdout_path, stderr_path, receipt_path))
argv = ['docker', 'run', '--rm', '--name', name,
        '--label', 'codex.task=dsh-verified-install-20261021',
        '--platform', 'linux/arm64', '--network', 'none', '--read-only',
        '--memory', '1536m' if mode == 'full' else '512m',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
        '--tmpfs', '/tmp:rw,exec,size=268435456',
        '--tmpfs', '/home/tester:rw,exec,mode=0700,uid=1000,gid=1000,size=805306368',
        '--workdir', '/work', '--mount', 'type=bind,source='+str(root)+',target=/work,readonly']
if mode == 'full':
    argv += ['--mount', 'type=bind,source='+str(root.parent / 'dsh-account-router-20261021')+',target=/wheel,readonly']
argv += ['--entrypoint', 'python3', image, '-I', '-S', '-B']
if mode == 'tests':
    argv += ['/work/candidates-v4f/test_install_verified_dsh.py']
else:
    argv += ['/work/offline_v4f_real_job_cli.py'] + (['missing'] if mode == 'missing' else [])
started = time.monotonic()
with stdout_path.open('x') as output, stderr_path.open('x') as errors:
    try:
        result = subprocess.run(argv, stdout=output, stderr=errors, timeout=235 if mode == 'full' else 90)
        code = result.returncode
    except subprocess.TimeoutExpired:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=15)
        code = None
validate()
receipt = {'image_id_invoked': image, 'mode': mode, 'exit': code,
           'seconds': round(time.monotonic()-started, 3), 'source_test_pins': pins,
           'network': 'none', 'account_mounts': False, 'HOME_override': False,
           'source_or_downloader_or_identity_injection': False,
           'stdout': stdout_path.name, 'stderr': stderr_path.name,
           'raw_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (stdout_path, stderr_path)}}
receipt_path.write_text(json.dumps(receipt, indent=2)+'\n')
print(json.dumps(receipt, indent=2))
print(stderr_path.read_text()[-1500:])
print(stdout_path.read_text()[-2000:])
raise SystemExit(code if code is not None else 2)
