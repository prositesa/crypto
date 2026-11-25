import datetime,hashlib,json,os,pathlib
p=pathlib.Path('/data/archive/venues.py')
with p.open('rb') as f:
 before=os.fstat(f.fileno())
 if before.st_size>262144:raise ValueError('source exceeds bound')
 raw=f.read(262145);after=os.fstat(f.fileno())
 if len(raw)>262144:raise ValueError('source grew beyond bound')
lines=raw.decode().splitlines()
print(json.dumps({'observed_utc':datetime.datetime.now(datetime.UTC).isoformat(),'path':str(p),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'stable_at_read':(before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns),'mtime_utc':datetime.datetime.fromtimestamp(after.st_mtime,datetime.UTC).isoformat(),'excerpt_first_line':1558,'excerpt_lines':lines[1557:1588],'scope':'readonly ONE exact source hash and bounded excerpt; no provider calls, tests or mutation'}))
