"""Wait for the real sync owner to release, then call only the unchanged official deploy CLI."""
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import threading
import time

CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/public-market-20261124'
PREFIX = 'official-deploy-654a-r3'
lock = CANON / '.git/sync-state/lock'
receipt = AREA / (PREFIX + '-queue.json')
assert not receipt.exists()
prior = json.loads((AREA / 'official-deploy-654a-r2-process.json').read_bytes())
assert prior['exit'] == 1
assert 'the sync lock is held' in (AREA / 'official-deploy-654a-r2.stdout.txt').read_text(encoding='utf-8')
argv = json.loads((AREA / 'official-deploy-654a-before.json').read_bytes())['argv']
state = {'state': 'WAITING_FOR_REAL_OWNER_RELEASE', 'utc': datetime.now(UTC).isoformat(),
         'argv': argv, 'lock_modified': False, 'owner_stopped': False}
receipt.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8', newline='')
print('Waiting for actual sync lock release; no owner or lock changes.', flush=True)
until = time.monotonic() + 1800
waiter = threading.Event()
while True:
    try:
        lock.stat()
    except FileNotFoundError:
        break
    # Permission or any other read failure propagates; refusal is never absence.
    if time.monotonic() >= until:
        state.update(state='WAIT_WINDOW_ENDED_NO_DEPLOY', ended_utc=datetime.now(UTC).isoformat())
        receipt.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8', newline='')
        raise SystemExit(2)
    waiter.wait(10)
state.update(state='OFFICIAL_CLI_RUNNING', observed_release_utc=datetime.now(UTC).isoformat())
receipt.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8', newline='')
print('Observed release; invoking unchanged official CLI with its own real lock.', flush=True)
with (AREA / (PREFIX + '.stdout.txt')).open('xb') as out, (AREA / (PREFIX + '.stderr.txt')).open('xb') as err:
    result = subprocess.run(argv, cwd=CANON, stdout=out, stderr=err)
state.update(state='OFFICIAL_CLI_TERMINAL', exit=result.returncode, ended_utc=datetime.now(UTC).isoformat())
receipt.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8', newline='')
print(json.dumps(state), flush=True)
print((AREA / (PREFIX + '.stdout.txt')).read_text(encoding='utf-8', errors='replace')[-8000:], flush=True)
print((AREA / (PREFIX + '.stderr.txt')).read_text(encoding='utf-8', errors='replace')[-2000:], flush=True)
raise SystemExit(result.returncode)
