"""Actual immutable ARM64 job test with live retained diagnostics, no account/network."""
import hashlib
import json
import pathlib
import subprocess
import time
import uuid
root=pathlib.Path(__file__).resolve().parent
pins=json.loads((root/'frozen-v4d-pins.json').read_text())
source=root/'candidates-v4d/install_verified_dsh.py'
assert hashlib.sha256(source.read_bytes()).hexdigest()==pins['install_verified_dsh.py']
prior=json.loads((root/'installer-v4-offline-job-receipt.json').read_text())
image='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
assert prior['image_id_invoked']==image
identity=prior['image_default_identity']
assert identity=={'uid':1000,'gid':1000,'home':'/home/tester'}
name='dsh-v4d-real-job-'+uuid.uuid4().hex[:12]
argv=['docker','run','--rm','--name',name,'--label','codex.task=dsh-verified-install-20261021',
      '--platform','linux/arm64','--network','none','--read-only','--memory','1536m',
      '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,exec,size=268435456',
      '--tmpfs','/home/tester:rw,exec,mode=0700,uid=1000,gid=1000,size=805306368','--workdir','/work',
      '--mount','type=bind,source='+str(root)+',target=/work,readonly',
      '--mount','type=bind,source='+str(root.parent/'dsh-account-router-20261021')+',target=/wheel,readonly',
      '--entrypoint','python3',image,'-I','-S','-B','/work/offline_v4d_real_job_cli.py']
stdout_path=root/'installer-v4d-offline-job.stdout.txt'
stderr_path=root/'installer-v4d-offline-job.stderr.txt'
assert not stdout_path.exists() and not stderr_path.exists()
started=time.monotonic()
with stdout_path.open('w') as output,stderr_path.open('w') as errors:
    try:result=subprocess.run(argv,stdout=output,stderr=errors,text=True,timeout=235);code=result.returncode
    except subprocess.TimeoutExpired:
        subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=15)
        code=None
assert hashlib.sha256(source.read_bytes()).hexdigest()==pins['install_verified_dsh.py']
receipt={'image_id_invoked':image,'image_default_identity':identity,'source_sha256':pins['install_verified_dsh.py'],
         'exit':code,'seconds':round(time.monotonic()-started,3),'network':'none','account_mounts':False,
         'no_HOME_override':True,'no_source_or_downloader_injection':True,
         'stdout':stdout_path.name,'stderr':stderr_path.name}
(root/'installer-v4d-offline-job-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2));print(stderr_path.read_text()[-4000:]);print(stdout_path.read_text()[-2000:])
raise SystemExit(code if code is not None else 2)
