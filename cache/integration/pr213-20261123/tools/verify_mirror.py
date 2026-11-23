from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
names = [
    'integration/pr213-20261123/qualification.json',
    'integration/run-logs/pr213-20261123/QUAL-PR213-CURRENT-20261123-B.zip',
    'integration/run-logs/pr213-20261123/NATIVE-PR213-CURRENT-20261123-B.zip',
    'integration/run-logs/pr213-20261123/MUT-PR213-NO-TB-20261123-B.zip',
]
def git(*args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True).stdout
ref = git('rev-parse', 'origin/sync-state').decode('utf-8').strip()
rows = []
for name in names:
    path = 'cache/' + name
    entry = git('ls-tree', ref, '--', path).decode('utf-8').strip()
    if not entry:
        rows.append({'path': name, 'state': 'PENDING_IN_FETCHED_MIRROR'})
        continue
    remote = git('show', ref + ':' + path)
    local = (repo / '.cache' / name).read_bytes()
    rows.append({'path': name, 'matches_local': hashlib.sha256(remote).digest() == hashlib.sha256(local).digest()})
result = {'utc': datetime.now(timezone.utc).isoformat(), 'mirror_ref': ref, 'files': rows}
(repo / '.cache/integration/pr213-20261123/mirror-verification.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2))
