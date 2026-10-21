"""Invoke only the authorized normal synchronizer deploy and retain its exact result."""
import json
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent
repo = root.parents[2]
argv = ['C:/Python314/python.exe', '-I', 'scripts/sync_state.py', 'deploy', '--yes',
        '--only', 'dsh_runtime_verified_rc2']
assert sys.argv[1:] in ([], ['attempt2'], ['attempt3']), 'Only explicit reviewed attempt labels are supported'
stem = 'selected-deploy' + ('-' + sys.argv[1] if sys.argv[1:] else '')
assert not (root / (stem + '-receipt.json')).exists(), 'Preserve prior result; read back before retry'
started = time.monotonic()
try:
    result = subprocess.run(argv, cwd=repo, capture_output=True, text=True, timeout=420)
    receipt = {'argv': argv, 'exit': result.returncode, 'seconds': round(time.monotonic()-started, 3),
               'status': 'COMMAND_COMPLETED_NOT_ACCOUNT_ACCEPTANCE', 'router_after_requires_readback': True}
    stdout, stderr = result.stdout, result.stderr
except subprocess.TimeoutExpired as error:
    receipt = {'argv': argv, 'exit': None, 'seconds': round(time.monotonic()-started, 3),
               'status': 'UNKNOWN_ROUTER_STATUS_REQUIRES_READBACK', 'router_after_requires_readback': True}
    stdout = (error.stdout or b'').decode(errors='replace') if isinstance(error.stdout, bytes) else error.stdout or ''
    stderr = (error.stderr or b'').decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
(root / (stem + '.stdout.txt')).write_text(stdout)
(root / (stem + '.stderr.txt')).write_text(stderr)
(root / (stem + '-receipt.json')).write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
print(stdout[-14000:])
print(stderr[-3000:])
raise SystemExit(receipt['exit'] if receipt['exit'] is not None else 2)
