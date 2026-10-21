"""Run native-publication staged CLI proof against actual official wheel, no accounts."""
import hashlib
import json
import pathlib
import subprocess
import time
import uuid

root=pathlib.Path(__file__).resolve().parent
wheel_dir=root.parent/'dsh-account-router-20261021'
image='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
source=root/'candidates-v3/install_verified_dsh.py'
before=hashlib.sha256(source.read_bytes()).hexdigest()
name='dsh-v3-real-'+uuid.uuid4().hex[:12]
argv=['docker','run','--rm','--name',name,'--label','codex.task=dsh-verified-install-20261021',
      '--platform','linux/arm64','--network','none','--read-only','--memory','1536m',
      '--cap-drop','ALL','--security-opt','no-new-privileges',
      '--tmpfs','/tmp:rw,exec,size=268435456','--tmpfs','/home/tester:rw,exec,mode=1777,size=805306368',
      '--workdir','/work','--mount','type=bind,source='+str(root)+',target=/work,readonly',
      '--mount','type=bind,source='+str(wheel_dir)+',target=/wheel,readonly',
      '--entrypoint','python3',image,'-I','-S','-B','/work/offline_v3_real_staged_cli_run2.py']
started=time.monotonic()
try:result=subprocess.run(argv,capture_output=True,text=True,timeout=200)
except subprocess.TimeoutExpired:
    subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=15)
    raise
assert hashlib.sha256(source.read_bytes()).hexdigest()==before
(root/'installer-v3-offline-real-run2.stdout.txt').write_text(result.stdout)
(root/'installer-v3-offline-real-run2.stderr.txt').write_text(result.stderr)
receipt={'image_id_invoked':image,'source_sha256':before,'exit':result.returncode,
         'seconds':round(time.monotonic()-started,3),'network':'none','account_mounts':False,
         'no_HOME_override':True,'real_cli_no_downloader_injection':True,
         'stdout':'installer-v3-offline-real-run2.stdout.txt','stderr':'installer-v3-offline-real-run2.stderr.txt'}
(root/'installer-v3-offline-real-run2-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2));print(result.stderr[-3000:])
raise SystemExit(result.returncode)
