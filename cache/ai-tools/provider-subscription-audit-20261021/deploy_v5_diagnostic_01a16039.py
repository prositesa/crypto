"""One reviewed selected ordinary deployment; launch acknowledgement is not success."""
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import time

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(here / 'v5-diagnostic-activation-01a16039.json') == '7dfb8a4087a23e111f6f271a50bd8a0e7985c847d5d03c434d76fc8e5e61ae7e'
assert sha(here.parents[2] / '.cache/sync-router/manifest.json') == '4aecec18300089d89596e4a5dd37c8a2de621fb187d3d46471dadd87fd24a6a3'
target = here / 'v5-diagnostic-selected-deploy-attempt1.json'
assert not target.exists()
argv = ['C:/Python314/python.exe', '-I', 'scripts/sync_state.py', 'deploy', '--yes',
        '--only', 'dsh_runtime_verified_rc2_installer_v5_diagnostic']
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
    path = here / ('v5-diagnostic-selected-deploy-attempt1.' + suffix)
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
