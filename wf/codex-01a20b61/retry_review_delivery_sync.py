"""Automatic official sync continuation, retaining each child handle until terminal."""
import json
import os
from pathlib import Path
import subprocess
import time

C = Path('C:/Users/NSDAA/CRYPTO')
O = C / '.cache/integration/p6-sync-retry-01a20b61/20261125-review-delivery-auto'
COMMAND = ['C:/Python314/python.exe', '-I', str(C / 'scripts/sync_state.py'), 'sync']


def record(status, attempts):
    value = {'status': status, 'worker_pid': os.getpid(), 'command': COMMAND,
             'attempts': attempts, 'deployment_executed': False,
             'lock_never_broken': True, 'deletion_override': False}
    temporary = O / 'CURRENT.new.json'
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(O / 'CURRENT.json')
    print(json.dumps({'status': status, 'attempts': len(attempts)}), flush=True)


def main():
    O.mkdir(parents=True, exist_ok=False)
    attempts = []
    record('STARTED', attempts)
    for number in range(1, 13):
        folder = O / ('attempt-%02d' % number)
        folder.mkdir()
        with (folder / 'stdout.txt').open('xb') as stdout, (folder / 'stderr.txt').open('xb') as stderr:
            child = subprocess.Popen(COMMAND, cwd=C, stdout=stdout, stderr=stderr,
                                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
            item = {'attempt': number, 'pid': child.pid, 'terminal': False}
            attempts.append(item)
            record('OFFICIAL_SYNC_RUNNING', attempts)
            while True:
                try:
                    code = child.wait(timeout=30)
                    break
                except subprocess.TimeoutExpired:
                    record('OFFICIAL_SYNC_RUNNING', attempts)
        out = (folder / 'stdout.txt').read_text(encoding='utf-8', errors='replace').strip()
        err = (folder / 'stderr.txt').read_text(encoding='utf-8', errors='replace').strip()
        locked = code == 1 and not err and '\n' not in out and out.startswith('sync: the sync lock is held (')
        item.update(terminal=True, exit=code, lock_held=locked)
        (folder / 'RESULT.json').write_text(json.dumps(item, indent=2) + '\n')
        if not locked:
            record('OFFICIAL_SYNC_TERMINAL', attempts)
            return
        record('LIVE_LOCK_RETRY_PENDING', attempts)
        if number < 12:
            time.sleep(45)
    record('LIVE_LOCK_PERSISTS_AFTER_BOUNDED_RETRIES', attempts)


if __name__ == '__main__':
    main()
