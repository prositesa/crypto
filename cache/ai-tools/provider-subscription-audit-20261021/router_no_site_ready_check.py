"""Execute reviewed stdlib-only self-check from stdin, without publishing any file."""
import hashlib
import json
import pathlib
import shlex
import subprocess

root=pathlib.Path(__file__).resolve().parent
source=(root/'install_verified_dsh.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='d8add3cab479bcab78a43162c4b506b1b6eb00199aeffe8ea52b7a16e8c0984d'
target=root/'router-no-site-ready-check.json'
assert not target.exists()
command=['/usr/bin/timeout','-k','1','12','/usr/local/bin/python3','-I','-S','-','--self-check']
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22',
      '-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
      '-o','ConnectTimeout=10','--','trader@172.31.0.2',shlex.join(command)]
receipt={'scope':'Exact reviewed installer --self-check via stdin only; -S disables global site startup',
         'source_sha256':hashlib.sha256(source).hexdigest(),'router_files_published':False,
         'model_calls':0,'login_attempts':0}
try:
    result=subprocess.run(argv,input=source,capture_output=True,timeout=25)
    receipt.update(exit=result.returncode,stdout=result.stdout.decode(errors='replace')[:2500],stderr=result.stderr.decode(errors='replace')[:1000])
except subprocess.TimeoutExpired as error:
    receipt.update(exit=None,status='SSH_EXEC_TIMEOUT25',stdout=(error.stdout or b'').decode(errors='replace')[:2500],stderr=(error.stderr or b'').decode(errors='replace')[:1000])
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
