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
inner=(here/'run_inner.py').read_text()
if sys.argv[1:]==['--guards-red']:
    inner=inner.replace("'tests/unit/brain/test_calibration_cohort.py'],plugins=","'tests/unit/brain/test_calibration_cohort.py','-k','known_cell_scope_flags_survive_ambiguous_prediction'],plugins=")
arm64=sys.argv[1:]==['--arm64']
if arm64:inner=inner.replace("platform.machine()=='x86_64'","platform.machine()=='aarch64'")
(folder/'run_inner.py').write_text(inner)
shutil.copyfile(here/'pytest.ini',folder/'pytest.ini')
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
platform='linux/amd64'
jobs=[('statics',['statics'],'1'),('pytest-B',['pytest','B'],'1'),('pytest-A',['pytest','A'],'0')]
if sys.argv[1:]==['--statics-only']:jobs=jobs[:1]
if sys.argv[1:]==['--pytest-only']:jobs=jobs[1:]
if sys.argv[1:]==['--guards-red']:jobs=jobs[1:2]
if arm64:
    image='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
    platform='linux/arm64'
    jobs=jobs[1:]
results=[]
for label,args,utf8 in jobs:
    name='original-record-cohort-'+uuid.uuid4().hex[:12]
    argv=['docker','run','--rm','--pull=never','--name',name,
          '--label','codex.task=original-record-cohort-01a16039','--platform',platform,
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
        if line.startswith('DISPATCH_RESULT '):row['proof']=json.loads(line.split(' ',1)[1])
    results.append(row);print(label,row['exit'],row.get('proof',{}).get('cases'),row['seconds'],flush=True)
after={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
       for p in sorted(source.rglob('*')) if p.is_file()}
assert pins==after
receipt={'image':image,'network':'none','root_repo_mount':False,'account_mounts':False,
         'platform_requested':platform,
         'source_before':pins,'source_after':after,'results':results,
         'raw_hash_semantics':'actual subprocess stdout/stderr bytes written via write_bytes',
         'scope':'CACHE ONLY fake transport contract; no old brain suite rerun, real adapter/status/model/account/READY/B2 authority'}
(folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(str(folder/'receipt.json'),flush=True)
raise SystemExit(int(any(r['exit']!=0 for r in results)))
