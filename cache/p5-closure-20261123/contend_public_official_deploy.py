"""Retry only a no-effect lock refusal through the unchanged official CLI."""
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/public-market-20261124'
LOCK = CANON / '.git/sync-state/lock'
PREFIX = 'official-deploy-654a-r4'
previous = json.loads((AREA / 'official-deploy-654a-r3-queue.json').read_bytes())
assert previous['state'] == 'WAIT_WINDOW_ENDED_NO_DEPLOY'
argv = json.loads((AREA / 'official-deploy-654a-before.json').read_bytes())['argv']
receipt = AREA / (PREFIX + '-queue.json')
assert not receipt.exists()
state = {'state': 'OFFICIAL_RETRY_QUEUE', 'pid': os.getpid(), 'executable': sys.executable,
         'started_utc': datetime.now(UTC).isoformat(), 'argv': argv, 'attempts': [],
         'lock_modified': False, 'owner_stopped': False}


def save():
    receipt.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8', newline='')


save()
waiter = threading.Event()
for number in range(1, 31):
    label = f'{PREFIX}-{number:02d}'
    before = {'utc': datetime.now(UTC).isoformat(), 'argv': argv,
              'reason': 'Prior official invocation refused the live sync lock before effects'}
    (AREA / (label + '-before.json')).write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8', newline='')
    print('Official deploy attempt', number, flush=True)
    with (AREA / (label + '.stdout.txt')).open('xb') as out, (AREA / (label + '.stderr.txt')).open('xb') as err:
        result = subprocess.run(argv, cwd=CANON, stdout=out, stderr=err)
    stdout = (AREA / (label + '.stdout.txt')).read_text(encoding='utf-8', errors='strict')
    stderr = (AREA / (label + '.stderr.txt')).read_text(encoding='utf-8', errors='strict')
    no_effect_lock_refusal = (
        result.returncode == 1
        and stdout.strip() == f'sync: the sync lock is held ({LOCK})'
        and not stderr.strip()
    )
    state['attempts'].append({'label': label, 'exit': result.returncode,
                              'ended_utc': datetime.now(UTC).isoformat(),
                              'no_effect_lock_refusal': no_effect_lock_refusal})
    save()
    if not no_effect_lock_refusal:
        state.update(state='OFFICIAL_CLI_TERMINAL', exit=result.returncode,
                     ended_utc=datetime.now(UTC).isoformat())
        save()
        print(json.dumps(state), flush=True)
        print(stdout[-10000:], flush=True)
        print(stderr[-2500:], flush=True)
        raise SystemExit(result.returncode)
    waiter.wait(0.25)
state.update(state='LOCK_RETRY_WINDOW_ENDED_NO_DEPLOY', ended_utc=datetime.now(UTC).isoformat())
save()
print(json.dumps(state), flush=True)
raise SystemExit(2)
