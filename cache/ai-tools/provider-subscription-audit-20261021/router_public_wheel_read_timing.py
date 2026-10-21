"""Read one MiB of only the staged public archive into /dev/null, hard five-second cap."""
import json
import pathlib
import shlex
import subprocess
import time
root=pathlib.Path(__file__).resolve().parent
target=root/'router-public-wheel-read-timing.json'
assert not target.exists()
command=['/usr/bin/timeout','-k','1','5','/usr/bin/dd',
         'if=/home/trader/ai-setup/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl',
         'of=/dev/null','bs=1048576','count=1']
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22',
      '-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
      '-o','ConnectTimeout=10','--','trader@172.31.0.2',shlex.join(command)]
started=time.monotonic()
receipt={'scope':'One public archive MiB read; /dev/null only; no account/provider/process kill except own timeout wrapper'}
try:
    result=subprocess.run(argv,capture_output=True,text=True,timeout=20)
    receipt.update(exit=result.returncode,stdout=result.stdout[:1000],stderr=result.stderr[:2000])
except subprocess.TimeoutExpired as error:
    receipt.update(exit=None,status='SSH_TIMEOUT20',stderr=(error.stderr or b'').decode(errors='replace')[:1000])
receipt['seconds']=round(time.monotonic()-started,3)
target.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
