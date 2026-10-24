from pathlib import Path
import json

base=Path('C:/Users/NSDAA/CRYPTO/.git/sync-state')
lock=base/'lock'
if lock.exists():
    row=json.loads(lock.read_text(encoding='utf-8'))
    print(json.dumps({'holder':{n:row.get(n) for n in ('pid','machine','start','image')},'mtime':lock.stat().st_mtime}),flush=True)
else: print('NO_LOCK',flush=True)
p=base/'watch.log'
if p.exists():
    with p.open('rb') as f:
        f.seek(max(0,p.stat().st_size-6000))
        tail=f.read().decode('utf-8',errors='replace')
    print(tail,flush=True)
