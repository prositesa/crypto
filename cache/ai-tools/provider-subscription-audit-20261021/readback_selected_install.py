"""Bounded readback of exactly the deployed installer and its owned public runtime."""
import datetime
import json
import pathlib
import shlex
import subprocess
import sys
import time

root = pathlib.Path(__file__).resolve().parent
assert sys.argv[1:] in ([], ['attempt2'], ['attempt3']), 'Only explicit next bounded readback is supported'
target = root / ('router-install-readback' + ('-' + sys.argv[1] if sys.argv[1:] else '') + '.json')
assert not target.exists(), 'Preserve prior readback; choose explicit next attempt'
remote = r'''
import hashlib,json,os,pathlib
script=pathlib.Path('/home/trader/ai-setup/install_verified_dsh_v3.py')
sha=hashlib.sha256(script.read_bytes()).hexdigest()
print(json.dumps({'phase':'deployed-installer-hash','sha256':sha}),flush=True)
if sha!='b3e9398aa56b954a2d7563c6061f1c576f4f10618c75e385342dd5166b9079fa':
    raise SystemExit('deployed public installer differs; preserve and stop')
os.execv('/usr/local/bin/python3',['/usr/local/bin/python3','-I','-S',str(script),'--check-installed'])
'''
argv = ['ssh', '-i', str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=15', '--', 'trader@172.31.0.2',
        '/usr/local/bin/python3 -I -S -c ' + shlex.quote(remote)]
started = time.monotonic()
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
           'scope': 'exact installer hash + --check-installed, public payload only',
           'model_calls': 0, 'login_attempts': 0}
try:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=115)
    receipt.update(exit=result.returncode, seconds=round(time.monotonic()-started,3),
                   stderr=result.stderr[:1500],
                   observations=[json.loads(line) for line in result.stdout.splitlines() if line.strip()])
except subprocess.TimeoutExpired as error:
    output = error.stdout or b''
    if isinstance(output, bytes): output = output.decode(errors='replace')
    receipt.update(exit=None, seconds=round(time.monotonic()-started,3),
                   status='UNKNOWN_REMOTE_STATUS', partial_stdout=output[:15000])
target.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
raise SystemExit(0 if receipt.get('exit') == 0 else 1)
