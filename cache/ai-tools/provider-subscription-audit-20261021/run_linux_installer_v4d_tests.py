"""Exercise frozen v4d on immutable isolated ARM64 Linux, without network/account."""
import hashlib
import json
import pathlib
import subprocess
import time
import uuid

root=pathlib.Path(__file__).resolve().parent
source=root/'candidates-v4d'
before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.glob('*.py')}
image='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
name='dsh-v4d-tests-'+uuid.uuid4().hex[:12]
argv=['docker','run','--rm','--name',name,'--label','codex.task=dsh-verified-install-20261021',
      '--platform','linux/arm64','--network','none','--read-only','--memory','512m',
      '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,exec,size=268435456',
      '--workdir','/work','--mount','type=bind,source='+str(source)+',target=/work,readonly',
      '--entrypoint','python3',image,'-I','-S','-B','/work/test_install_verified_dsh.py']
started=time.monotonic()
try:result=subprocess.run(argv,capture_output=True,text=True,timeout=120)
except subprocess.TimeoutExpired:
    subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=15)
    raise
after={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.glob('*.py')}
assert before==after
(root/'installer-v4d-linux-tests.stdout.txt').write_text(result.stdout)
(root/'installer-v4d-linux-tests.stderr.txt').write_text(result.stderr)
receipt={'image_id_invoked':image,'exit':result.returncode,'seconds':round(time.monotonic()-started,3),
         'network':'none','account_mounts':False,'source_before':before,'source_after':after,
         'stdout':'installer-v4d-linux-tests.stdout.txt','stderr':'installer-v4d-linux-tests.stderr.txt'}
(root/'installer-v4d-linux-tests-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2));print(result.stderr[-5700:])
raise SystemExit(result.returncode)
