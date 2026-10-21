"""One reviewed selected ordinary deployment; launch acknowledgement is not success."""
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import time

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(here / 'v6-startup-activation-01a16039.json') == '7dd4e7c6bdc9e29d7304bbb77ec1c74aaca322b54574d7aeb734d45b93a106fa'
assert sha(here.parents[2] / '.cache/sync-router/manifest.json') == '34a623507a1b0ce13de0604f2c80d1f40b83d6093a19b95d1b66347c95b6b4d2'
target = here / 'v6-startup-selected-deploy-attempt1.json'
assert not target.exists()
argv = ['C:/Python314/python.exe', '-I', 'scripts/sync_state.py', 'deploy', '--yes',
        '--only', 'dsh_runtime_verified_rc2_startup_diagnostic_v6']
receipt = {'argv': argv, 'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
           'launch_is_installation_success': False, 'read_only_terminal_required': True}
started = time.monotonic()
try:
    result = subprocess.run(argv, cwd=here.parents[2], capture_output=True, text=True, timeout=450)
    code, output, errors = result.returncode, result.stdout, result.stderr
except subprocess.TimeoutExpired as error:
    code = None
    output = (error.stdout or b'').decode(errors='replace') if isinstance(error.stdout, bytes) else error.stdout or ''
    errors = (error.stderr or b'').decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
pins = {}
for suffix, value in (('stdout', output), ('stderr', errors)):
    path = here / ('v6-startup-selected-deploy-attempt1.' + suffix)
    with path.open('x') as stream:
        stream.write(value)
    pins[path.name] = sha(path)
receipt.update(exit=code, seconds=round(time.monotonic()-started, 3), raw_pins=pins,
               status='UNKNOWN_TRANSPORT' if code is None else 'COMMAND_COMPLETED')
target.write_text(json.dumps(receipt, indent=2)+'\n')
print(json.dumps(receipt, indent=2))
print(output[-7000:])
print(errors[-1500:])
raise SystemExit(code if code is not None else 2)
