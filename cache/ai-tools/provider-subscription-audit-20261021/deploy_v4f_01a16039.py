"""One authorized selected ordinary deploy; preserve transport/launch outcome."""
import datetime
import json
from pathlib import Path
import subprocess
import time

root = Path(__file__).resolve().parent
target = root / 'v4f-selected-deploy-attempt1-receipt.json'
assert not target.exists()
argv = ['C:/Python314/python.exe', '-I', 'scripts/sync_state.py', 'deploy', '--yes',
        '--only', 'dsh_runtime_verified_rc2_wheel', 'dsh_runtime_verified_rc2_installer_v4']
receipt = {'argv': argv, 'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
           'read_only_status_required': True, 'launch_is_install_success': False}
started = time.monotonic()
try:
    result = subprocess.run(argv, cwd=root.parents[2], capture_output=True, text=True, timeout=450)
    code, output, errors = result.returncode, result.stdout, result.stderr
except subprocess.TimeoutExpired as error:
    code = None
    output = (error.stdout or b'').decode(errors='replace') if isinstance(error.stdout, bytes) else error.stdout or ''
    errors = (error.stderr or b'').decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
for suffix, value in (('.stdout.txt', output), ('.stderr.txt', errors)):
    (root / ('v4f-selected-deploy-attempt1' + suffix)).write_text(value)
receipt.update(exit=code, seconds=round(time.monotonic()-started, 3),
               status='UNKNOWN_TRANSPORT' if code is None else 'COMMAND_COMPLETED')
target.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2)); print(output[-9000:]); print(errors[-1500:])
raise SystemExit(code if code is not None else 2)
