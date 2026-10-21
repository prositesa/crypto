"""Read at most 1 MiB of pinned public wheel into RAM, with a hard twelve-second cap."""
import datetime
import hashlib
import json
import pathlib
import subprocess

root=pathlib.Path(__file__).resolve().parent
target=root/'router-public-download-sample.json'
assert not target.exists()
remote=r'''
import hashlib,json,signal,time,urllib.request
def expired(_a,_b):raise TimeoutError()
signal.signal(signal.SIGALRM,expired)
signal.setitimer(signal.ITIMER_REAL,12)
started=time.monotonic()
print(json.dumps({'phase':'public-sample-started'}),flush=True)
out={'limit_bytes':1048576,'files_written':0,'phase':'https-open'}
try:
    url='https://files.pythonhosted.org/packages/2e/36/dd6d86ab8e4dd4ec2b3ed09ccb3bb28864d86c4e1c31189f7753bd0c07c6/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl'
    request=urllib.request.Request(url,headers={'Range':'bytes=0-1048575'})
    with urllib.request.urlopen(request,timeout=5) as response:
        out.update(status=response.status,content_length=response.headers.get('Content-Length'),content_range=response.headers.get('Content-Range'),phase='sample-read')
        h=hashlib.sha256();count=0
        while count<1048576:
            block=response.read(min(65536,1048576-count))
            if not block:break
            count+=len(block);h.update(block)
        out.update(bytes=count,sample_sha256=h.hexdigest(),phase='completed')
except (OSError,TimeoutError) as error:out.update(error=type(error).__name__)
finally:signal.setitimer(signal.ITIMER_REAL,0)
out['seconds']=round(time.monotonic()-started,3)
print(json.dumps(out),flush=True)
'''
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22',
      '-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
      '-o','ConnectTimeout=10','--','trader@172.31.0.2','/usr/local/bin/python3 -I -S -']
receipt={'started_utc':datetime.datetime.now(datetime.UTC).isoformat(),'scope':'Public wheel <=1MiB RAM sample, no file writes/account/provider calls'}
wheel=next((root.parent/'dsh-account-router-20261021').glob('*.whl'))
with wheel.open('rb') as stream:receipt['expected_first_mib_sha256']=hashlib.sha256(stream.read(1048576)).hexdigest()
try:
    result=subprocess.run(argv,input=remote,capture_output=True,text=True,timeout=25)
    receipt.update(exit=result.returncode,stderr=result.stderr[:1000],observations=[json.loads(line) for line in result.stdout.splitlines() if line.strip()])
except subprocess.TimeoutExpired as error:
    receipt.update(exit=None,status='SSH_EXEC_TIMEOUT25',stdout=(error.stdout or b'').decode(errors='replace')[:2500],stderr=(error.stderr or b'').decode(errors='replace')[:1000])
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
