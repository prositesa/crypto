"""Bounded pure known-v5 status; no start/retry/account inspection."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

here = Path(__file__).resolve().parent
label, = sys.argv[1:]
assert label.isalnum() and len(label) <= 30
target = here / ('router-v5-diagnostic-status-' + label + '.json')
assert not target.exists()
source = '/home/trader/ai-setup/install_verified_dsh_v5_diagnostic.py'
command = ('if [ -f ' + shlex.quote(source) + ' ]; then exec /usr/local/bin/python3 -I -S -B '
           + shlex.quote(source) + ' --staged-install-status'
           + '; else printf \'%s\\n\' \'{"status":"SCRIPT_ABSENT"}\'; fi')
argv = ['ssh', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=10', '--', 'trader@172.31.0.2', command]
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
           'job_launch_performed': False, 'account_files_read': False, 'model_calls': 0}
started = time.monotonic()
try:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=35)
    receipt.update(exit=result.returncode, stderr=result.stderr[:1500])
    try:
        receipt['result'] = json.loads(result.stdout)
    except ValueError:
        receipt['unparsed_stdout_length'] = len(result.stdout)
except subprocess.TimeoutExpired:
    receipt.update(exit=None, status='UNKNOWN_TRANSPORT_TIMEOUT')
receipt['seconds'] = round(time.monotonic()-started, 3)
target.write_text(json.dumps(receipt, indent=2)+'\n')
print(json.dumps(receipt, indent=2))
raise SystemExit(0 if receipt.get('exit') == 0 else 2)
