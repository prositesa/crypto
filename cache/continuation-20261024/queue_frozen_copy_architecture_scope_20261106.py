"""Wait read-only for the shared test lock, then launch the original runner once."""
from pathlib import Path
import json
import subprocess
import sys
import time

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-arch-review-60ab'
A = R / '.cache/continuation-20261024/linux-archives/P6-ARCH-REPAIR-CURRENT-20261106'
pref = json.loads((A / 'ARCH_REPAIR_SCOPE_PREFLIGHT.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == pref['head']
assert not (A / 'P6-ARCH-FAILED2-AND-AFFECTED-ARM.log').exists()
code = '''import fcntl,json,os
fd=os.open('/data/test-runs/.runner.lock',os.O_RDONLY|os.O_NOFOLLOW)
try:
    try:fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
    except BlockingIOError:
        print(json.dumps({'state':'BUSY','read_only':True}));raise SystemExit(3)
    print(json.dumps({'state':'FREE','read_only':True}))
finally:os.close(fd)
'''
for attempt in range(1, 121):
    done = subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes',
        '-o', 'ConnectTimeout=20', 'root@172.31.0.3', 'python3 -I -'],
        input=code.encode('utf-8'), capture_output=True, cwd=R)
    record = {'attempt': attempt, 'exit': done.returncode,
        'stdout': done.stdout.decode('utf-8'), 'stderr': done.stderr.decode('utf-8'),
        'purpose': 'READ_ONLY_SHARED_LOCK_READY_CHECK_NOT_TEST'}
    dest = A / f'COPY_QUEUE_READONLY_LOCK_{attempt:03d}.json'
    assert not dest.exists()
    dest.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    if done.returncode == 0 and json.loads(done.stdout)['state'] == 'FREE':
        break
    if done.returncode != 3:
        print(json.dumps(record), flush=True)
        raise SystemExit(done.returncode or 4)
    print(json.dumps({'state': 'WAITING_SHARED_ROUTER_LOCK', 'attempt': attempt,
        'tests_launched': False}), flush=True)
    time.sleep(30)
else:
    raise SystemExit(3)
subprocess.run([sys.executable, '-I', '-X', 'utf8',
    str(R / '.cache/continuation-20261024/run_existing_tree_router.py'), str(W), str(A),
    'P6-ARCH-FAILED2-AND-AFFECTED-ARM', *pref['selectors']], cwd=R, check=True)
