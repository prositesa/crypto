"""Focused ARM64 pytest on existing immutable dev image, no download or product edits."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here=Path(__file__).resolve().parent
folder=here/'arm64-run0001'
folder.mkdir()
snapshot=folder/'source'
shutil.copytree(here/'runs/run0004/source',snapshot)
pins={p.relative_to(snapshot).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
      for p in sorted(snapshot.rglob('*')) if p.is_file()}
assert pins['src/trader_safebox/vault/vaultkey.py']=='269d011a4969fbbf1a41a5c7375a2aa1ba71db00da7dca7404911570b2a272b5'
assert pins['tests/safebox/vault/test_vault_key.py']=='34845b7c2bb2c6b9ae74944c0c8ec4167d029708eadad298dd58fccbe80c9cf9'
(folder/'pins.json').write_text(json.dumps(pins,indent=2)+'\n')
inner=(here/'run_inner.py').read_text()
inner=inner.replace("assert platform.python_version() == '3.14.8'",
                    "assert platform.python_version() == '3.14.8'\nassert platform.machine() == 'aarch64'\nassert os.path.expanduser('~') == '/home/tester'")
inner=inner.replace("'python': sys.version, 'source_pins': expected}",
                    "'python': sys.version, 'machine': platform.machine(), 'home': os.path.expanduser('~'), 'source_pins': expected}")
(folder/'run_inner.py').write_text(inner)
shutil.copyfile(here/'pytest.ini',folder/'pytest.ini')
image='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
inspected=subprocess.run(['docker','image','inspect',image],capture_output=True,check=True,timeout=15)
metadata=json.loads(inspected.stdout)
assert len(metadata)==1 and metadata[0]['Id']==image and metadata[0]['Architecture']=='arm64'
(folder/'image-inspect.stdout.json').write_bytes(inspected.stdout)
(folder/'image-inspect.stderr.txt').write_bytes(inspected.stderr)
results=[]
for leg,utf8 in [('B','1'),('A','0')]:
    name='si3-key-arm64-'+uuid.uuid4().hex[:12]
    argv=['docker','run','--rm','--pull=never','--name',name,
          '--label','codex.task=si3-key-arm64-01a16039','--platform','linux/arm64',
          '--network','none','--read-only','--memory','512m','--user','1000:1000',
          '--cap-drop','ALL','--security-opt','no-new-privileges',
          '--tmpfs','/tmp:rw,exec,mode=1777,size=268435456',
          '--mount','type=bind,source='+str(snapshot)+',target=/prototype,readonly',
          '--mount','type=bind,source='+str(folder)+',target=/control,readonly',
          '--workdir','/prototype','--env','LC_ALL='+('C' if leg=='A' else 'C.UTF-8'),
          '--entrypoint','/opt/venv/bin/python',image,
          '-I','-B','-X','utf8='+utf8,'/control/run_inner.py','pytest',leg]
    started=time.monotonic()
    try:
        done=subprocess.run(argv,capture_output=True,timeout=120,check=False)
    except subprocess.TimeoutExpired as exc:
        (folder/('pytest-'+leg+'.stdout.txt')).write_bytes(exc.stdout or b'')
        (folder/('pytest-'+leg+'.stderr.txt')).write_bytes(exc.stderr or b'')
        owned=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
        assert owned['Image']==image and owned['Config']['Labels']['codex.task']=='si3-key-arm64-01a16039'
        subprocess.run(['docker','rm','-f',owned['Id']],capture_output=True,check=True,timeout=15)
        raise
    (folder/('pytest-'+leg+'.stdout.txt')).write_bytes(done.stdout)
    (folder/('pytest-'+leg+'.stderr.txt')).write_bytes(done.stderr)
    result={'leg':leg,'command':argv,'exit':done.returncode,
            'seconds':round(time.monotonic()-started,3),
            'stdout_sha256':hashlib.sha256(done.stdout).hexdigest(),
            'stderr_sha256':hashlib.sha256(done.stderr).hexdigest()}
    for line in done.stdout.decode('utf-8',errors='backslashreplace').splitlines():
        if line.startswith('SI3-KEY-PROTOTYPE-RESULT '):
            result['proof']=json.loads(line.split(' ',1)[1])
    results.append(result)
    print(leg,result['exit'],result.get('proof',{}).get('cases'),result['seconds'],flush=True)
after={p.relative_to(snapshot).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
       for p in sorted(snapshot.rglob('*')) if p.is_file()}
assert pins==after
receipt={'image':image,'image_architecture':'arm64','source_before':pins,'source_after':after,
         'network':'none','account_mounts':False,'root_repo_mount':False,
         'HOME':'image default untouched; child independently requires /home/tester',
         'raw_output_hash_mode':'actual subprocess byte streams; write_bytes; no newline normalization',
         'scope':'focused cache-only key-envelope ARM64 pytest, no full SI3/L6/mail/runtime acceptance',
         'results':results}
(folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
for result in results:
    proof=result['proof']
    assert result['exit']==0 and proof['cases']==385
    assert proof['errors']==proof['failures']==proof['skips']==0
    assert proof['machine']=='aarch64' and proof['home']=='/home/tester'
print('ARM64_FOCUSED_GREEN',str(folder/'receipt.json'),flush=True)
