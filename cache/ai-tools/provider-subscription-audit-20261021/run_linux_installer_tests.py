"""Exercise focused installer tests on isolated ARM64 Linux, no router/account."""
from __future__ import annotations
import hashlib
import json
import pathlib
import subprocess
import time
import uuid

ROOT=pathlib.Path(__file__).resolve().parent
SOURCE=ROOT/'candidates-v1'
paths=[SOURCE/'install_verified_dsh.py',SOURCE/'test_install_verified_dsh.py']
before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
name='dsh-install-test-'+uuid.uuid4().hex[:12]
image='trader-linux-test-arm64:844f8d0b8a3b'
image_id=json.loads(subprocess.check_output(['docker','image','inspect',image],text=True))[0]['Id']
argv=['docker','run','--rm','--name',name,'--label','codex.task=dsh-verified-install-20261021',
      '--platform','linux/arm64','--network','none','--read-only','--memory','512m',
      '--cap-drop','ALL','--security-opt','no-new-privileges',
      '--tmpfs','/tmp:rw,exec,size=268435456','--workdir','/work',
      '--mount','type=bind,source='+str(SOURCE)+',target=/work,readonly',
      '--entrypoint','python3',image,'-I','-B','/work/test_install_verified_dsh.py']
start=time.monotonic()
try:
    r=subprocess.run(argv,capture_output=True,text=True,timeout=180)
except subprocess.TimeoutExpired:
    subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=15)
    raise
(ROOT/'installer-linux-tests.stdout.txt').write_text(r.stdout)
(ROOT/'installer-linux-tests.stderr.txt').write_text(r.stderr)
after={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
assert before==after
receipt={'image':image,'image_id':image_id,'execution':'local Docker ARM64 Linux emulation',
         'exit':r.returncode,'seconds':round(time.monotonic()-start,3),
         'network':'none','account_mounts':False,'source_before':before,'source_after':after,
         'stdout':'installer-linux-tests.stdout.txt','stderr':'installer-linux-tests.stderr.txt'}
(ROOT/'installer-linux-tests-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
print(r.stdout[-2500:])
print(r.stderr[-4500:])
raise SystemExit(r.returncode)
