"""One bounded known-command SSH phase observation; save only safe phase metadata."""
import datetime
import json
from pathlib import Path
import subprocess
import time

root = Path(__file__).resolve().parent
target = root / 'router-ssh-phase-01a16039.json'
assert not target.exists()
command = ('printf \'%s\\n\' \'{"phase":"remote-shell-reached"}\'; '
           'exec /usr/local/bin/python3 -I -S -B /home/trader/ai-setup/install_verified_dsh_v4.py --staged-install-status')
argv = ['ssh', '-vv', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=20', '--', 'trader@172.31.0.2', command]
value = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
         'job_launch': False, 'provider_account_action': False, 'model_calls': 0,
         'observer_timeout_seconds': 55}
started = time.monotonic()
try:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=55)
    code, output, errors = result.returncode, result.stdout, result.stderr
except subprocess.TimeoutExpired as error:
    code = None
    output = error.stdout.decode(errors='replace') if isinstance(error.stdout, bytes) else error.stdout or ''
    errors = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
markers = ['Connection established.', 'Remote protocol version', 'SSH2_MSG_KEXINIT sent',
           'SSH2_MSG_KEXINIT received', 'SSH2_MSG_NEWKEYS sent', 'SSH2_MSG_NEWKEYS received',
           'Authenticated to ', 'Sending command:', 'Entering interactive session.',
           'Connection timed out during banner exchange', 'Connection reset', 'Connection closed']
value.update(exit=code, seconds=round(time.monotonic()-started, 3),
             phases=[line[:1200] for line in errors.splitlines() if any(marker in line for marker in markers)],
             observations=[])
for line in output.splitlines():
    try:
        value['observations'].append(json.loads(line))
    except ValueError:
        value.setdefault('unparsed_line_lengths', []).append(len(line))
target.write_text(json.dumps(value, indent=2) + '\n')
print(json.dumps(value, indent=2))
