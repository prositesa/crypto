"""Bounded automatic one-shot sync retries; never break the shared live lock."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

C = Path('C:/Users/NSDAA/CRYPTO')
O = C / '.cache/integration/p6-sync-retry-01a20b61/20261125-native-failure-v2'
COMMAND = ['C:/Python314/python.exe', '-I', str(C / 'scripts/sync_state.py'), 'sync']


def record(value):
    raw = json.dumps(value, indent=2, sort_keys=True) + '\n'
    temporary = O / 'SUMMARY.new.json'
    temporary.write_text(raw, encoding='utf-8')
    temporary.replace(O / 'SUMMARY.json')


def main():
    # Exclusive task directory prevents duplicate retry workers for this request.
    O.mkdir(parents=True, exist_ok=False)
    attempts = []
    record({'status': 'STARTED', 'worker_pid': os.getpid(), 'attempts': attempts,
            'command': COMMAND, 'deployment_executed': False, 'max_attempts': 12})
    print(json.dumps({'status': 'AUTO_SYNC_RETRY_STARTED', 'pid': os.getpid(),
                      'max_attempts': 12, 'backoff_seconds': 45}), flush=True)
    for number in range(1, 13):
        folder = O / f'attempt-{number:02d}'
        folder.mkdir()
        with (folder / 'stdout.txt').open('xb') as out, (folder / 'stderr.txt').open('xb') as err:
            # The official command retains its own lock and operation timeouts.
            child = subprocess.Popen(COMMAND, cwd=C, stdout=out, stderr=err,
                                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
            item = {'attempt': number, 'pid': child.pid, 'terminal': False}
            attempts.append(item)
            record({'status': 'OFFICIAL_SYNC_RUNNING', 'worker_pid': os.getpid(),
                    'attempts': attempts, 'deployment_executed': False})
            print(json.dumps({'status': 'ATTEMPT_STARTED', **item}), flush=True)
            for step in range(20):
                code = child.poll()
                if code is not None:
                    break
                time.sleep(15)
                if step % 4 == 3:
                    print(json.dumps({'status': 'WAITING_FOR_OFFICIAL_SYNC', 'attempt': number}), flush=True)
            else:
                # Leave an already-running official sync intact, never kill a copy/commit.
                record({'status': 'OFFICIAL_SYNC_CONTINUES_SEPARATELY', 'worker_pid': os.getpid(),
                        'official_sync_pid': child.pid, 'attempts': attempts,
                        'deployment_executed': False, 'no_process_or_lock_interference': True})
                print(json.dumps({'status': 'OFFICIAL_SYNC_CONTINUES_SEPARATELY', 'pid': child.pid}), flush=True)
                return
        stdout = (folder / 'stdout.txt').read_text(encoding='utf-8', errors='replace').strip()
        stderr = (folder / 'stderr.txt').read_text(encoding='utf-8', errors='replace').strip()
        locked = (code == 1 and not stderr and '\n' not in stdout
                  and stdout.startswith('sync: the sync lock is held ('))
        item.update(terminal=True, exit=code, lock_held=locked)
        (folder / 'RESULT.json').write_text(json.dumps(item, indent=2) + '\n')
        status = 'SYNC_COMPLETED' if code == 0 else 'RETRYING_LIVE_LOCK' if locked else 'STOPPED_OTHER_RESULT'
        record({'status': status, 'worker_pid': os.getpid(), 'attempts': attempts,
                'deployment_executed': False, 'lock_never_broken': True})
        print(json.dumps({'status': status, **item}), flush=True)
        if not locked:
            return
        if number < 12:
            time.sleep(45)
    record({'status': 'LIVE_LOCK_PERSISTS_AFTER_BOUNDED_RETRIES', 'worker_pid': os.getpid(),
            'attempts': attempts, 'deployment_executed': False, 'lock_never_broken': True})
    print(json.dumps({'status': 'LIVE_LOCK_PERSISTS_AFTER_BOUNDED_RETRIES'}), flush=True)


if __name__ == '__main__':
    main()
