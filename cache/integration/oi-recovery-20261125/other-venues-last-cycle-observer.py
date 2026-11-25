"""Readonly one exact venues.log tail, bounded to1MiB."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path

path=Path('/data/archive/venues.log')
limit=1024*1024
began=dt.datetime.now(dt.UTC).isoformat()
with path.open('rb') as stream:
    before=os.fstat(stream.fileno())
    stream.seek(max(0,before.st_size-limit))
    raw=stream.read(limit)
    after=os.fstat(stream.fileno())
if before.st_size>limit:
    raw=raw.partition(b'\n')[2]
lines=raw.decode('utf-8','replace').splitlines()
venues={}
for venue in ('bybit','okx','kraken'):
    finished=[]
    errors=[]
    for line in lines:
        lower=line.lower()
        if venue not in lower:
            continue
        if f'{venue} sync finished' in lower or f'{venue} fetch finished' in lower:
            finished.append(line)
        if any(token in lower for token in (' error ',' warning ','not complete',' failed','stopped until','budget_s')):
            errors.append(line)
    venues[venue]={'finished_lines_in_sample':len(finished),'latest_finished_lines':finished[-2:],
                   'warning_error_lines_in_sample':len(errors),'latest_warning_error_lines':errors[-5:]}
print(json.dumps({'observed_started_utc':began,'observed_finished_utc':dt.datetime.now(dt.UTC).isoformat(),
    'path':str(path),'file_bytes':before.st_size,'bounded_tail_bytes':len(raw),'limit':limit,
    'tail_sha256':hashlib.sha256(raw).hexdigest(),'mtime_utc':dt.datetime.fromtimestamp(after.st_mtime,dt.UTC).isoformat(),
    'stable_at_read':(before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns),
    'first_sample_line':lines[0] if lines else None,'last_sample_line':lines[-1] if lines else None,
    'venues':venues,'raw_tail_utf8':raw.decode('utf-8','replace'),
    'scope':'Readonly ONE exact known log tail<=1MiB; no provider request, process or directory census, product test or mutation. Completion means the recorded planned pass, not all source history.'}))
