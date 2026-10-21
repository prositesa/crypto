"""Drive actual frozen installer against the retained official wheel in sterile Linux."""
import hashlib
import json
import pathlib
import subprocess
import time
import uuid

root = pathlib.Path(__file__).resolve().parent
wheel_dir = root.parent / 'dsh-account-router-20261021'
source = root / 'candidates-v2/install_verified_dsh.py'
before = hashlib.sha256(source.read_bytes()).hexdigest()
image = 'trader-linux-test-arm64:844f8d0b8a3b'
name = 'dsh-offline-install-' + uuid.uuid4().hex[:12]
argv = ['docker', 'run', '--rm', '--name', name,
        '--label', 'codex.task=dsh-verified-install-20261021',
        '--platform', 'linux/arm64', '--network', 'none', '--read-only', '--memory', '1536m',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
        '--tmpfs', '/tmp:rw,exec,size=1073741824', '--workdir', '/work',
        '--mount', 'type=bind,source=' + str(root) + ',target=/work,readonly',
        '--mount', 'type=bind,source=' + str(wheel_dir) + ',target=/wheel,readonly',
        '--entrypoint', 'python3', image, '-I', '-B', '/work/offline_v2_real_install.py']
started = time.monotonic()
try:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=200)
except subprocess.TimeoutExpired:
    subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=15)
    raise
assert hashlib.sha256(source.read_bytes()).hexdigest() == before
(root / 'installer-v2-offline-real.stdout.txt').write_text(result.stdout)
(root / 'installer-v2-offline-real.stderr.txt').write_text(result.stderr)
receipt = {'image': image, 'image_id': json.loads(subprocess.check_output(['docker', 'image', 'inspect', image], text=True))[0]['Id'],
           'source_sha256': before, 'exit': result.returncode, 'seconds': round(time.monotonic()-started, 3),
           'network': 'none', 'model_calls': 0, 'account_mounts': False,
           'stdout': 'installer-v2-offline-real.stdout.txt', 'stderr': 'installer-v2-offline-real.stderr.txt'}
(root / 'installer-v2-offline-real-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
print(result.stdout[-1600:])
print(result.stderr[-2400:])
raise SystemExit(result.returncode)
