"""Drive actual immutable ARM64 async job with no account/network or HOME override."""
import hashlib
import json
import pathlib
import subprocess
import time
import uuid

root=pathlib.Path(__file__).resolve().parent
pins=json.loads((root/'frozen-v4-pins.json').read_text())
source=root/'candidates-v4/install_verified_dsh.py'
assert hashlib.sha256(source.read_bytes()).hexdigest()==pins['install_verified_dsh.py']
image='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
identity=json.loads(subprocess.check_output(['docker','run','--rm','--network','none','--read-only',
    '--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python3',image,'-I','-S','-c',
    'import json,os,pathlib;print(json.dumps({"uid":os.getuid(),"gid":os.getgid(),"home":str(pathlib.Path.home())}))'],text=True,timeout=25))
assert identity['home']=='/home/tester'
name='dsh-v4-real-job-'+uuid.uuid4().hex[:12]
home_mount='/home/tester:rw,exec,mode=0700,uid='+str(identity['uid'])+',gid='+str(identity['gid'])+',size=805306368'
argv=['docker','run','--rm','--name',name,'--label','codex.task=dsh-verified-install-20261021',
      '--platform','linux/arm64','--network','none','--read-only','--memory','1536m',
      '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,exec,size=268435456',
      '--tmpfs',home_mount,'--workdir','/work',
      '--mount','type=bind,source='+str(root)+',target=/work,readonly',
      '--mount','type=bind,source='+str(root.parent/'dsh-account-router-20261021')+',target=/wheel,readonly',
      '--entrypoint','python3',image,'-I','-S','-B','/work/offline_v4_real_job_cli.py']
started=time.monotonic()
try:result=subprocess.run(argv,capture_output=True,text=True,timeout=235)
except subprocess.TimeoutExpired:
    subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=15)
    raise
assert hashlib.sha256(source.read_bytes()).hexdigest()==pins['install_verified_dsh.py']
(root/'installer-v4-offline-job.stdout.txt').write_text(result.stdout)
(root/'installer-v4-offline-job.stderr.txt').write_text(result.stderr)
receipt={'image_id_invoked':image,'image_default_identity':identity,'source_sha256':pins['install_verified_dsh.py'],
         'exit':result.returncode,'seconds':round(time.monotonic()-started,3),
         'network':'none','account_mounts':False,'no_HOME_override':True,'no_source_or_downloader_injection':True,
         'stdout':'installer-v4-offline-job.stdout.txt','stderr':'installer-v4-offline-job.stderr.txt'}
(root/'installer-v4-offline-job-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2));print(result.stderr[-4000:])
raise SystemExit(result.returncode)
