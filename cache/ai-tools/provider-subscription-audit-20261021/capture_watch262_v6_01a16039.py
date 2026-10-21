"""Preserve closed ordinary background deployment evidence, including later SSH failure."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[2]
raw = (repo / '.git/sync-state/watch.log').read_bytes()
selected = b'\n'.join(line for line in raw.splitlines() if line.startswith(b'[round 262]')) + b'\n'
assert b'dsh_runtime_verified_rc2_startup_diagnostic_v6: deployed to ' in selected
assert b'router not reachable: Connection to 172.31.0.2 port 22 timed out' in selected
path = here / 'router-v6-watch262-deploy-01a16039.txt'
with path.open('xb') as stream:
    stream.write(selected)
target = here / 'router-v6-watch262-deploy-01a16039.json'
with target.open('x') as stream:
    stream.write(json.dumps({
        'status': 'ORDINARY_WATCH_DEPLOY_REPORTED_THEN_POST_DEPLOY_SSH_TIMEOUT',
        'raw': path.name, 'sha256': hashlib.sha256(selected).hexdigest(),
        'source_sha256': '6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f',
        'manual_attempt': 'v6-startup-selected-deploy-attempt1.json',
        'manual_attempt_result': 'exit1/80.077sec/local sync lock held, no direct deploy by that invocation',
        'scope': 'Background normal test/copy/after pipeline reports deployed; source/readback and terminal result still need pure observation. Post-copy inventory SSH timeout retained as transport uncertainty. No vendor success, installed or root-cause claim.'
    }, indent=2) + '\n')
print(json.dumps({'receipt': str(target), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}))
