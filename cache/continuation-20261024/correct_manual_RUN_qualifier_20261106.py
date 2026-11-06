from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
p=R/'.cache/p6-full-closure/root_supplement_v3_20261106.py'
b=p.read_bytes();assert hashlib.sha256(b).hexdigest()=='9159c859c06c8a8d61c7d2a438d27c1bf1790385c4bc378ead6251a1b675fcb5'
old=b"native.get('complete') is True"
new=(b"set(native)=={'started_utc','machine','python','max_rss_kib','steps'} "
     b"and set(native.get('steps',{}))=={'snapshot','install','run'} "
     b"and all(type(step.get('exit')) is int and step['exit']==0 for step in native['steps'].values())")
assert b.count(old)==1
data=b.replace(old,new);target=p.with_name('root_supplement_v4_20261106.py')
assert not target.exists();target.write_bytes(data)
assert data.replace(new,old)==b;ast.parse(data.decode('utf-8'))
proof={'original':hashlib.sha256(b).hexdigest(),'corrected':hashlib.sha256(data).hexdigest(),
 'delta':'Only manual-case qualification replaces non-existent complete flag with exact official RUN schema and completed snapshot/install/run exits0. All oldpolicy7/source/image/snapshot/peer/scope/assertguards byteexact.',
 'earlier_inline_invocation':'PowerShell parser rejected quoting before Python/file mutation; preserved tool failure, corrected file-based script.',
 'native_replayed':False,'phase_closed':False}
out=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/DRIVER_RUN_SCHEMA_CORRECTION.json'
assert not out.exists();out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
