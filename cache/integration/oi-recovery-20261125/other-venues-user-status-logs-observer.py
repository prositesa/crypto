"""Readonly three exact progress files and current shared-router load snapshot."""
import datetime as dt
import json
import os
from pathlib import Path

def emit(value):
    print(json.dumps(value), flush=True)

def read(path, limit, tail=False):
    emit({'reading_exact_path': str(path)})
    try:
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            if tail:
                stream.seek(max(0,before.st_size-limit))
            raw = stream.read(limit)
            after = os.fstat(stream.fileno())
        if tail and before.st_size>limit:
            raw=raw.partition(b'\n')[2]
        value={'path':str(path),'file_bytes':before.st_size,'read_bytes':len(raw),
               'mtime_utc':dt.datetime.fromtimestamp(after.st_mtime,dt.UTC).isoformat(),
               'stable_at_read':(before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns)}
        try:
            value['value']=json.loads(raw)
        except (ValueError,UnicodeError):
            value['value']=raw.decode('utf-8','replace').splitlines()
        return value
    except OSError as exc:
        return {'path':str(path),'error':type(exc).__name__,'detail':str(exc)}

emit({'observed_utc':dt.datetime.now(dt.UTC).isoformat(),'scope':'three exact known progress/status files, <=64KiB each; no process scan, directory scan, ledger, compressed file or provider request; no mutation'})
for path,limit,tail in (
    ('/data/archive/venues.log',65536,True),
    ('/data/archive/mirror.log',16384,True),
    ('/data/archive/manifests/public-history/status.json',65536,False),
):
    emit({'record':read(Path(path),limit,tail)})
emit({'router_loadavg':read(Path('/proc/loadavg'),4096)})
memory=read(Path('/proc/meminfo'),65536)
if isinstance(memory.get('value'),list):
    memory['value']=[line for line in memory['value'] if line.startswith(('MemTotal:','MemAvailable:','SwapTotal:','SwapFree:'))]
emit({'router_memory':memory,'qualification':'single current read, not peak native-load measurement'})
emit({'finished_utc':dt.datetime.now(dt.UTC).isoformat()})
