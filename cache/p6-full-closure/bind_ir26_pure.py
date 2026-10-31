from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=ROOT/'.cache/p6-full-closure/r12-root-cancel-witness-20261031/files'
first=ROOT/'.cache/p6-ir26-root1';manifest=json.loads((first/'manifest.json').read_text(encoding='utf-8'))
extras=sorted(p.relative_to(first/'source').as_posix() for p in (first/'source').rglob('*') if p.is_file() and p.relative_to(first/'source').as_posix() not in manifest['files'])
assert extras and all(x.startswith('.cache/linux-gate/P6-P0-SOFTWARE-FIRST55/') for x in extras),extras
stop=dict(format='p6.IR26-pure-source-preflight-stop.v1',exit=1,native_executed=False,containers_created=False,reason='Parent had reused the frozen source for official P0 pytest, which added its own .cache/linux-gate logs. Strict pure-member guard correctly refused before native/resources. Original files/ZIP/content unchanged; logs/failure retained, guard not loosened.',extra_members=extras,recovery='Fresh separate pure Git freeze on SAME actual0e703/2183/ZIP4f52c71a; P0 first54PASS1FAIL remains separate and is not replayed.',phase_closed=False)
(HERE.parent/'FIRST-PREFLIGHT-STOP.json').write_text(json.dumps(stop,indent=2)+'\n',encoding='utf-8')
pure=ROOT/'.cache/p6-ir26-root-pure1';fresh=json.loads((pure/'manifest.json').read_text(encoding='utf-8'));assert fresh['head']==manifest['head'] and fresh['archive_sha256']==manifest['archive_sha256'] and fresh['files']==manifest['files']
assert hashlib.sha256((pure/'frozen.zip').read_bytes()).hexdigest()==fresh['archive_sha256']
command=[sys.executable,'-I','-B',str(HERE/'finalize_wrapper.py'),'--frozen',str(pure),'--output',str(HERE/'bound-pure')]
r=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE.parent/'pure-binding.log').write_text(r.stdout,encoding='utf-8');assert r.returncode==0,r.stdout
prepared=json.loads((HERE/'bound-pure/PREPARED.json').read_text(encoding='utf-8'));assert not prepared['native_executed']
print(json.dumps(dict(state=prepared['state'],head=fresh['head'],files=fresh['file_count'],ZIP=fresh['archive_sha256'],command=prepared['command'])),flush=True)
