from pathlib import Path
from datetime import datetime, timezone
import json
root = Path('C:/Users/NSDAA/CRYPTO/.git/sync-state')
lock = root/'lock'
print('UTC', datetime.now(timezone.utc).isoformat())
if lock.is_file():
    print('LOCK_UTC', datetime.fromtimestamp(lock.stat().st_mtime, timezone.utc).isoformat())
    print('LOCK', lock.read_text(encoding='utf-8'))
p = root/'watch.log'
if p.exists():
    print('LOG_MTIME', datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat())
    for line in p.read_text(encoding='utf-8', errors='replace').splitlines()[-22:]:
        print(line[:800])
