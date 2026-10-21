"""Copy own cache candidate and record raw-byte isolated dev-image evidence."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

here=Path(__file__).resolve().parent
runs=here/'runs';runs.mkdir(exist_ok=True)
folder=runs/('run'+str(len(list(runs.iterdir()))+1).zfill(4));folder.mkdir()
source=folder/'source';shutil.copytree(here/'source',source)
pins={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
      for p in sorted(source.rglob('*')) if p.is_file()}
(folder/'pins.json').write_text(json.dumps(pins,indent=2)+'\n')
shutil.copyfile(here/'run_inner.py',folder/'run_inner.py')
shutil.copyfile(here/'pytest.ini',folder/'pytest.ini')
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
jobs=[('statics',['statics'],'1'),('pytest-B',['pytest','B'],'1'),('pytest-A',['pytest','A'],'0')]
if sys.argv[1:]==['--statics-only']:jobs=jobs[:1]
results=[]
for label,args,utf8 in jobs:
    name='si3-secret-masker-'+uuid.uuid4().hex[:12]
    argv=['docker','run','--rm','--pull=never','--name',name,
          '--label','codex.task=si3-secret-masker-01a16039','--platform','linux/amd64',
          '--network','none','--read-only','--user','1000:1000','--memory','512m',
          '--cap-drop','ALL','--security-opt','no-new-privileges',
          '--tmpfs','/tmp:rw,exec,mode=1777,size=268435456',
          '--mount','type=bind,source='+str(source)+',target=/prototype,readonly',
          '--mount','type=bind,source='+str(folder)+',target=/control,readonly',
          '--workdir','/prototype','--env','LC_ALL='+('C' if utf8=='0' else 'C.UTF-8'),
          '--entrypoint','/opt/venv/bin/python',image,
          '-I','-B','-X','utf8='+utf8,'/control/run_inner.py',*args]
    started=time.monotonic()
    done=subprocess.run(argv,capture_output=True,timeout=120,check=False)
    (folder/(label+'.stdout.txt')).write_bytes(done.stdout)
    (folder/(label+'.stderr.txt')).write_bytes(done.stderr)
    row={'label':label,'command':argv,'exit':done.returncode,
         'seconds':round(time.monotonic()-started,3),
         'stdout_sha256':hashlib.sha256(done.stdout).hexdigest(),
         'stderr_sha256':hashlib.sha256(done.stderr).hexdigest()}
    for line in done.stdout.decode('utf-8',errors='backslashreplace').splitlines():
        if line.startswith('SECRET_MASKER_RESULT '):row['proof']=json.loads(line.split(' ',1)[1])
    results.append(row);print(label,row['exit'],row.get('proof',{}).get('cases'),row['seconds'],flush=True)
after={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
       for p in sorted(source.rglob('*')) if p.is_file()}
assert pins==after
receipt={'image':image,'network':'none','root_repo_mount':False,'account_mounts':False,
         'source_before':pins,'source_after':after,'results':results,
         'raw_hash_semantics':'actual subprocess stdout/stderr bytes written via write_bytes',
         'scope':'CACHE ONLY own Secret/Masker/errors/scanner foundation; no FIFO/runtime/full SI3 acceptance'}
(folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(str(folder/'receipt.json'),flush=True)
raise SystemExit(int(any(r['exit']!=0 for r in results)))
