"""Read only bounded ordinary synchronizer status, never credentials or lock nonce."""
import datetime
import json
from pathlib import Path

root = Path(__file__).resolve().parent
repo = root.parents[2]
directory = repo / '.git/sync-state'
lock = directory / 'lock'
result = {'utc': datetime.datetime.now(datetime.UTC).isoformat(), 'lock_present': lock.exists()}
if lock.exists():
    holder = json.loads(lock.read_text())
    result['holder'] = {key: holder.get(key) for key in ('pid', 'machine', 'image')}
    result['lock_mtime'] = datetime.datetime.fromtimestamp(lock.stat().st_mtime, datetime.UTC).isoformat()
path = directory / 'watch.log'
if path.exists():
    with path.open('rb') as stream:
        stream.seek(max(0, path.stat().st_size - 8000))
        lines = stream.read().decode(errors='replace').splitlines()
    result['watch_mtime'] = datetime.datetime.fromtimestamp(path.stat().st_mtime, datetime.UTC).isoformat()
    result['ordinary_status_tail'] = [line[:800] for line in lines if any(text in line for text in (
        'sync win-naji:', 'code: integrated', 'state: up', 'router:', 'deploy:', 'sync: the sync lock',
        'dsh_runtime_verified_rc2', 'install_verified_dsh.py'))][-22:]
print(json.dumps(result, indent=2))
(root / ('sync-progress-' + datetime.datetime.now(datetime.UTC).strftime('%H%M%S') + '.json')).write_text(json.dumps(result, indent=2) + '\n')
